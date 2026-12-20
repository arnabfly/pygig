# test_loop.py - checks agent/loop.py without a real model, a key or the internet.
#
# Run all tests with:  pytest   (in the project folder)

from pygig.agent.loop import Agent, close_open_tool_calls, recent, transcript
from pygig.core.messages import AssistantMessage, ToolCall, ToolResultMessage, UserMessage, Usage


class FakeModel:
    """Stands in for OpenAIChat: always answers "Hi", and keeps what it was sent."""

    def __init__(self):
        self.received = []   # one entry per call: the list of messages sent in that call

    def send(self, model, instructions, messages, tools=None, on_text=None):
        self.received.append(messages)
        return AssistantMessage(text="Hi", tool_calls=[]), Usage(input_tokens=20, output_tokens=3)


def test_one_turn():
    """ "Hello" in, "Hi" out, and both are kept in the conversation."""
    fake = FakeModel()
    agent = Agent(fake, "fake-model", "Be brief.")

    answer, usage = agent.run("Hello")

    assert answer.text == "Hi"
    assert usage.output_tokens == 3
    assert agent.history == [UserMessage(text="Hello"), AssistantMessage(text="Hi", tool_calls=[])]


def test_second_turn_sends_the_whole_conversation():
    """The second call carries "Hello", "Hi" and "Again", so the model remembers."""
    fake = FakeModel()
    agent = Agent(fake, "fake-model", "Be brief.")

    agent.run("Hello")
    agent.run("Again")

    second_call = fake.received[1]
    assert len(second_call) == 3
    assert second_call[0].text == "Hello"
    assert second_call[1].text == "Hi"
    assert second_call[2].text == "Again"
    assert len(agent.history) == 4


def test_only_the_last_60_messages_are_sent():
    """61 messages: the last 60 start with an answer, so it is dropped and 59 are sent."""
    history = []
    for n in range(1, 31):                                    # 30 turns = 60 messages
        history.append(UserMessage(text=f"question {n}"))
        history.append(AssistantMessage(text="Hi", tool_calls=[]))
    history.append(UserMessage(text="question 31"))           # message 61

    sent = recent(history)

    assert len(sent) == 59
    assert sent[0].text == "question 2"                       # message 3, the user's 2nd message
    assert sent[-1].text == "question 31"                     # the newest message is always sent


# --- Tools -----------------------------------------------------------------
# The example: "What is in notes.md?" -> the model asks for read_file -> "Buy milk".

class ScriptedModel:
    """Stands in for a real model: gives prepared answers one by one, and keeps what it was sent."""

    def __init__(self, answers):
        self.answers = answers   # the answers to give, in order
        self.received = []       # one entry per call: the list of messages sent in that call

    def send(self, model, instructions, messages, tools=None, on_text=None):
        self.received.append(messages)
        answer = self.answers[len(self.received) - 1]
        return answer, Usage(input_tokens=20, output_tokens=3)


def fake_read_file(path):
    """A pretend read_file: only notes.md exists."""
    if path == "notes.md":
        return "Buy milk"
    raise FileNotFoundError(f"{path} does not exist")


READ_FILE = {
    "name": "read_file",
    "description": "Read a text file in the project folder.",
    "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]},
    "function": fake_read_file,
}


def asks_for(name, arguments):
    """A model answer that asks for one tool."""
    return AssistantMessage(text="", tool_calls=[ToolCall(id="call_1", name=name, arguments=arguments)])


def test_one_tool_round():
    """The model asks for read_file, the loop runs it, and the model then answers."""
    model = ScriptedModel([
        asks_for("read_file", '{"path": "notes.md"}'),
        AssistantMessage(text="notes.md says: Buy milk", tool_calls=[]),
    ])
    agent = Agent(model, "fake-model", "Be brief.", [READ_FILE])
    shown = []                                         # what on_tool was called with

    def show(call, result):
        shown.append(result)

    answer, usage = agent.run("What is in notes.md?", on_tool=show)

    assert answer.text == "notes.md says: Buy milk"
    assert len(model.received) == 2                    # two model calls in one turn
    assert agent.history[2] == ToolResultMessage(tool_call_id="call_1", text="Buy milk")
    assert len(model.received[1]) == 3                 # question, tool request, tool result
    assert usage.input_tokens == 40                    # 20 + 20: both calls are counted
    assert shown == ["Buy milk"]


def test_tool_problems_go_back_to_the_model_as_text():
    """A missing file or an unknown tool does not crash the loop: the model reads the error."""
    model = ScriptedModel([
        asks_for("read_file", '{"path": "missing.md"}'),
        asks_for("delete_everything", "{}"),
        AssistantMessage(text="Neither worked.", tool_calls=[]),
    ])
    agent = Agent(model, "fake-model", "Be brief.", [READ_FILE])

    agent.run("Try")

    assert agent.history[2].text == "Error: missing.md does not exist"
    assert agent.history[4].text == 'Error: there is no tool named "delete_everything".'


def test_the_loop_stops_after_20_steps():
    """A model that never stops asking for tools is stopped after 20 calls."""
    model = ScriptedModel([asks_for("read_file", '{"path": "notes.md"}')] * 20)
    agent = Agent(model, "fake-model", "Be brief.", [READ_FILE])

    answer, usage = agent.run("Loop forever")

    assert len(model.received) == 20
    assert answer.text.startswith("Stopped: still working after 20 steps.")


def test_a_long_tool_run_still_sends_the_task():
    """1 question + 35 rounds of (request, result) = 71 messages, none of the last 60 from the user.
    The question must still be sent first, followed by messages that start at a request."""
    history = [UserMessage(text="What is in notes.md?")]
    for n in range(35):
        history.append(asks_for("read_file", '{"path": "notes.md"}'))
        history.append(ToolResultMessage(tool_call_id="call_1", text="Buy milk"))

    sent = recent(history)

    assert sent[0].text == "What is in notes.md?"
    assert sent[1].role == "assistant"
    assert len(sent) <= 60


# --- Approval ----------------------------------------------------------------
# A tool with needs_approval runs only when approve() says yes.

written = []   # what the pretend write_file was asked to write


def fake_write_file(path, content):
    written.append(path)
    return f"Wrote {len(content)} characters to {path}."


WRITE_FILE = {
    "name": "write_file",
    "description": "Create a file.",
    "parameters": {"type": "object", "properties": {"path": {"type": "string"},
                                                    "content": {"type": "string"}}},
    "function": fake_write_file,
    "needs_approval": True,
}


def write_round():
    """The model asks to write notes.md once, then answers."""
    return ScriptedModel([
        asks_for("write_file", '{"path": "notes.md", "content": "Buy milk"}'),
        AssistantMessage(text="Done.", tool_calls=[]),
    ])


def say_yes(call):
    return True


def say_no(call):
    return False


def test_a_tool_that_needs_approval_runs_after_yes():
    written.clear()
    agent = Agent(write_round(), "fake-model", "Be brief.", [WRITE_FILE])

    agent.run("Write notes.md", approve=say_yes)

    assert written == ["notes.md"]
    assert agent.history[2].text == "Wrote 8 characters to notes.md."


def test_a_tool_that_needs_approval_does_not_run_after_no():
    written.clear()
    agent = Agent(write_round(), "fake-model", "Be brief.", [WRITE_FILE])

    agent.run("Write notes.md", approve=say_no)

    assert written == []
    assert agent.history[2].text.startswith("Not done: the user did not allow this.")


def test_without_an_approve_function_nothing_is_changed():
    written.clear()
    agent = Agent(write_round(), "fake-model", "Be brief.", [WRITE_FILE])

    agent.run("Write notes.md")

    assert written == []


# --- Ctrl+C in the middle of a tool round ---------------------------------------

def test_open_tool_requests_get_a_result_after_ctrl_c():
    """The model asked for 2 tools; Ctrl+C came after the first had run.
    The second request must get a result, or the provider would refuse the next turn."""
    two_calls = AssistantMessage(text="", tool_calls=[
        ToolCall(id="call_1", name="read_file", arguments='{"path": "notes.md"}'),
        ToolCall(id="call_2", name="read_file", arguments='{"path": "plan.md"}'),
    ])
    history = [UserMessage(text="Read both"), two_calls,
               ToolResultMessage(tool_call_id="call_1", text="Buy milk")]

    close_open_tool_calls(history)

    assert history[-1] == ToolResultMessage(tool_call_id="call_2", text="Not done: stopped by the user.")
    assert len(history) == 4


# --- Streaming and /compact ----------------------------------------------------------

class StreamingModel:
    """Sends "Hi" in two pieces through on_text, as a real streamed answer would arrive."""

    def __init__(self):
        self.received = []

    def send(self, model, instructions, messages, tools=None, on_text=None):
        self.received.append(messages)
        if on_text:
            on_text("H")
            on_text("i")
        return AssistantMessage(text="Hi", tool_calls=[]), Usage(input_tokens=20, output_tokens=3)


def test_pieces_of_the_answer_reach_on_text():
    pieces = []
    agent = Agent(StreamingModel(), "fake-model", "Be brief.")

    agent.run("Hello", on_text=pieces.append)

    assert pieces == ["H", "i"]


def test_compact_replaces_the_conversation_with_a_summary():
    """The model is asked for a summary of the conversation as text; the summary then
    becomes the whole conversation."""
    model = ScriptedModel([AssistantMessage(text="notes.md says Buy milk.", tool_calls=[])])
    agent = Agent(model, "fake-model", "Be brief.", [READ_FILE])
    agent.history = [UserMessage(text="What is in notes.md?"),
                     asks_for("read_file", '{"path": "notes.md"}'),
                     ToolResultMessage(tool_call_id="call_1", text="Buy milk"),
                     AssistantMessage(text="It says Buy milk.", tool_calls=[])]

    agent.compact()

    request = model.received[0][0].text                     # one message: the request and the transcript
    assert "User: What is in notes.md?" in request
    assert "Tool result: Buy milk" in request
    assert len(agent.history) == 1
    assert agent.history[0].text.endswith("notes.md says Buy milk.")


def test_transcript_cuts_long_tool_results():
    history = [UserMessage(text="Read it"), ToolResultMessage(tool_call_id="call_1", text="x" * 5000)]

    text = transcript(history)

    assert len(text) < 2100
    assert text.endswith("[... cut]")
