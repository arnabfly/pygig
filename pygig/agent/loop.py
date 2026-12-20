"""The agent loop.

One turn starts with a user message. The model either answers in text, which ends
the turn, or requests tools; the loop then runs them, adds their results to the
conversation and calls the model again, up to STEP_LIMIT times.

The loop keeps the whole conversation and sends its recent part on every call;
compact() replaces a long conversation with a summary. The loop never prints:
the caller (pygig.cli.main) handles all input and output.
"""

import json

from pygig.ai.errors import ProviderError
from pygig.core.messages import AssistantMessage, ToolResultMessage, Usage, UserMessage

MAX_HISTORY = 60   # most messages sent to the model in one call
STEP_LIMIT = 20    # most model calls in one turn


class Agent:
    """One conversation with one model."""

    def __init__(self, provider, model, instructions, tools=None):
        self.provider = provider           # a translator object, e.g. OpenAIChat
        self.model = model
        self.instructions = instructions   # the system prompt
        self.tools = tools or []           # see pygig.tools.registry
        self.history = []                  # every message of the conversation, in order

    def run(self, text, on_tool=None, approve=None, on_text=None):
        """Run one turn and return (final AssistantMessage, total Usage).

        on_text(piece): called with each piece of the model's text as it arrives.
        on_tool(call, result): called after each tool has run, e.g. to display it.
        approve(call): called before a tool marked needs_approval; returns True to allow.
            Without approve, such tools are never run.
        A failed model call raises ProviderError to the caller.
        """
        self.history.append(UserMessage(text=text))
        total = Usage(input_tokens=0, output_tokens=0)

        for step in range(STEP_LIMIT):
            answer, usage = self.provider.send(self.model, self.instructions,
                                               recent(self.history), self.tools, on_text)
            total.input_tokens = total.input_tokens + usage.input_tokens
            total.output_tokens = total.output_tokens + usage.output_tokens
            self.history.append(answer)

            if len(answer.tool_calls) == 0:
                return answer, total

            for call in answer.tool_calls:
                if needs_approval(self.tools, call) and (approve is None or not approve(call)):
                    result = "Not done: the user did not allow this. Ask the user what to do instead."
                else:
                    result = run_tool(self.tools, call)
                self.history.append(ToolResultMessage(tool_call_id=call.id, text=result))
                if on_tool:
                    on_tool(call, result)

        stopped = AssistantMessage(text=f"Stopped: still working after {STEP_LIMIT} steps. "
                                        "Send another message to let it continue.", tool_calls=[])
        if on_text:
            on_text("\n" + stopped.text)
        return stopped, total

    def compact(self):
        """Replace the conversation with a summary written by the model.

        The model receives the conversation as plain text and summarises it; the
        conversation then continues from that summary alone, so every later call is
        smaller. Returns the Usage of the summary call. If the call fails, ProviderError
        is raised and the conversation is unchanged.
        """
        request = UserMessage(text=COMPACT_REQUEST + "\n\n" + transcript(self.history))
        summary, usage = self.provider.send(self.model, "You summarise conversations.", [request])
        if summary.text.strip() == "":
            raise ProviderError(f"{self.provider.label}: the summary came back empty.",
                                "Try again, or start a new conversation with /new.")
        self.history = [UserMessage(text="Summary of the conversation so far:\n\n" + summary.text)]
        return usage


COMPACT_REQUEST = ("Summarise the conversation below so that it can continue from your summary alone. "
                   "Keep the user's goals and requests, decisions made, important facts and numbers, "
                   "the files involved and what was done to them, and what is still to do. "
                   "Write neutral notes in the third person, for example \"The user asked ...\" and "
                   "\"The assistant changed ...\". Do not address anyone: no greeting, no questions, "
                   "no offers of further help. Report only what the conversation shows. "
                   "Write plain text, at most about 300 words.")
MAX_TOOL_TEXT = 2000           # characters of each tool result kept in the transcript
MAX_TRANSCRIPT = 100000        # characters of the whole transcript (about 25,000 tokens)


def transcript(history):
    """The conversation as plain text, for the summary request.

    Long tool results are cut, and if the whole text is still too long, its
    beginning is dropped, so the request fits most models.
    """
    lines = []
    for message in history:
        if message.role == "user":
            lines.append(f"User: {message.text}")
        elif message.role == "assistant":
            if message.text:
                lines.append(f"Assistant: {message.text}")
            for call in message.tool_calls:
                lines.append(f"Assistant used the tool {call.name} with {call.arguments}")
        elif message.role == "tool":
            result = message.text
            if len(result) > MAX_TOOL_TEXT:
                result = result[:MAX_TOOL_TEXT] + " [... cut]"
            lines.append(f"Tool result: {result}")
    text = "\n\n".join(lines)
    if len(text) > MAX_TRANSCRIPT:
        text = "[... the beginning is cut]\n" + text[-MAX_TRANSCRIPT:]
    return text


def needs_approval(tools, call):
    """True if the requested tool must be allowed by the user before it runs."""
    for tool in tools:
        if tool["name"] == call.name:
            return tool.get("needs_approval", False)
    return False


def run_tool(tools, call):
    """Run a requested tool and return its result as text.

    Errors are returned as "Error: ..." text rather than raised, so the model can
    read them and try something else.
    """
    for tool in tools:
        if tool["name"] == call.name:
            try:
                arguments = json.loads(call.arguments or "{}")
                return str(tool["function"](**arguments))
            except Exception as err:
                return f"Error: {err}"
    return f'Error: there is no tool named "{call.name}".'


def recent(history):
    """The last MAX_HISTORY messages, starting with a user message."""
    window = history[-MAX_HISTORY:]
    while window and window[0].role != "user":
        window = window[1:]
    if window:
        return window

    # A long tool run left no user message in the window. Send the task (the last
    # user message) first, then the newest messages starting at a model message,
    # so that no tool result is sent without the request it answers.
    task = None
    for message in history:
        if message.role == "user":
            task = message
    window = history[-(MAX_HISTORY - 1):]
    while window and window[0].role != "assistant":
        window = window[1:]
    return [task] + window


def close_open_tool_calls(history):
    """Give every unanswered tool request of the last model message a "Not done" result.

    Needed after a turn is interrupted (Ctrl+C) while tools are running: providers
    reject a conversation in which a tool request has no result.
    """
    last = None
    for position in range(len(history)):
        if history[position].role == "assistant":
            last = position
    if last is None:
        return
    answered = []
    for message in history[last + 1:]:
        if message.role == "tool":
            answered.append(message.tool_call_id)
    for call in history[last].tool_calls:
        if call.id not in answered:
            history.append(ToolResultMessage(tool_call_id=call.id, text="Not done: stopped by the user."))
