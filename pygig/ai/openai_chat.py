"""Translator for the OpenAI chat completions format.

Used by OpenAI, OpenRouter, Groq, Gemini, DeepSeek, Mistral, Kimi, Ollama,
LM Studio and most other providers.
"""

import json

import httpx

from pygig.ai import http
from pygig.ai.errors import ProviderError, status_error, unreachable_error
from pygig.core.messages import AssistantMessage, ToolCall, Usage


class OpenAIChat:
    """A connection to one provider that speaks the chat completions format."""

    def __init__(self, label, base_url, api_key):
        self.label = label                     # provider name used in error messages
        self.base_url = base_url.rstrip("/")   # e.g. "https://api.openai.com/v1"
        self.api_key = api_key                 # "" for local servers, which need no key

    def headers(self):
        """Request headers; the key is sent as a bearer token."""
        headers = {}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def send(self, model, instructions, messages, tools=None, on_text=None):
        """Send the conversation and return (AssistantMessage, Usage).

        tools: tool descriptions the model may call (see pygig.tools.registry), or None.
        on_text(piece): called with each piece of the answer as it arrives, e.g. to print it.
        """
        body = {
            "model": model,
            "messages": to_chat_messages(instructions, messages),
            "stream": True,
            "stream_options": {"include_usage": True},   # token counts in the last piece
        }
        if tools:                       # some providers reject an empty tools list
            body["tools"] = to_chat_tools(tools)

        # Each piece holds a little text, or part of a tool request. A tool request
        # arrives in parts too: its id and name first, then its arguments bit by bit,
        # all marked with the same "index" (0 for the first request, 1 for the second).
        text = ""
        requests = {}                   # index -> {"id": ..., "name": ..., "arguments": ...}
        usage = Usage(input_tokens=0, output_tokens=0)
        finish_reason = ""
        received = False
        for data in http.stream(self.label, self.base_url, f"{self.base_url}/chat/completions",
                                body, self.headers(), 300):
            received = True
            try:
                piece = json.loads(data)
            except ValueError:
                raise ProviderError(f"{self.label}: the answer was not JSON.",
                                    "Check the address. It usually ends in /v1.")
            if piece.get("error"):      # some providers report errors inside the stream
                raise ProviderError(f"{self.label}: {piece['error'].get('message', piece['error'])}",
                                    "Try again in a moment.")

            counts = piece.get("usage")
            if counts:                  # usually only in the last piece
                usage = Usage(input_tokens=counts.get("prompt_tokens") or 0,
                              output_tokens=counts.get("completion_tokens") or 0)

            for choice in piece.get("choices") or []:
                delta = choice.get("delta") or {}
                new_text = delta.get("content") or ""
                if new_text:
                    text = text + new_text
                    if on_text:
                        on_text(new_text)
                for part in delta.get("tool_calls") or []:
                    index = part.get("index", len(requests))
                    if index not in requests:
                        requests[index] = {"id": "", "name": "", "arguments": ""}
                    request = requests[index]
                    function = part.get("function") or {}
                    if part.get("id"):
                        request["id"] = part["id"]
                    if function.get("name"):
                        request["name"] = function["name"]
                    request["arguments"] = request["arguments"] + (function.get("arguments") or "")
                if choice.get("finish_reason"):
                    finish_reason = choice["finish_reason"]

        if not received:
            raise ProviderError(f"{self.label}: no answer was received.",
                                "Check the address. It usually ends in /v1.")
        if finish_reason == "length":
            raise ProviderError(f"{self.label}: the answer was cut short (too long).",
                                "Ask for a shorter answer.")

        tool_calls = []
        for index in sorted(requests):
            request = requests[index]
            tool_calls.append(ToolCall(id=request["id"] or f"call_{index}",   # a few servers send no id
                                       name=request["name"],
                                       arguments=request["arguments"] or "{}"))
        return AssistantMessage(text=text, tool_calls=tool_calls), usage

    def list_models(self):
        """Names of the provider's chat models, sorted alphabetically."""
        try:
            response = httpx.get(f"{self.base_url}/models", headers=self.headers(), timeout=20)
        except httpx.HTTPError as err:
            raise unreachable_error(self.label, self.base_url, err)
        if response.status_code != 200:
            raise status_error(self.label, response)

        data = response.json()
        if isinstance(data, list):            # Together AI returns a bare list
            items = data
        else:
            items = data.get("data", [])      # usual shape: {"data": [{"id": ...}, ...]}

        names = []
        for item in items:
            name = str(item["id"])
            if not is_other_kind(name):
                names.append(name)
        names.sort()
        return names


# Name fragments of models that cannot chat (embeddings, speech, images, ...).
NOT_CHAT = ["embedding", "tts", "whisper", "dall-e", "image", "audio", "realtime",
            "transcribe", "moderation", "search", "davinci", "babbage"]


def is_other_kind(name):
    """True if the name marks a model that cannot chat, e.g. "text-embedding-3-small"."""
    for word in NOT_CHAT:
        if word in name.lower():
            return True
    return False


def to_chat_tools(tools):
    """Convert Pygig tool descriptions to the chat format's "tools" list."""
    out = []
    for tool in tools:
        out.append({"type": "function",
                    "function": {"name": tool["name"],
                                 "description": tool["description"],
                                 "parameters": tool["parameters"]}})
    return out


def to_chat_messages(instructions, messages):
    """Convert Pygig messages to chat format messages, system prompt first."""
    out = [{"role": "system", "content": instructions}]
    for m in messages:
        if m.role == "user":
            out.append({"role": "user", "content": m.text})

        elif m.role == "assistant":
            if m.text == "" and len(m.tool_calls) == 0:
                continue                      # an interrupted, empty reply carries nothing
            item = {"role": "assistant", "content": m.text}
            if len(m.tool_calls) > 0:
                item["tool_calls"] = []
                for call in m.tool_calls:
                    item["tool_calls"].append({"id": call.id, "type": "function",
                                               "function": {"name": call.name,
                                                            "arguments": call.arguments}})
            out.append(item)

        elif m.role == "tool":
            out.append({"role": "tool", "tool_call_id": m.tool_call_id, "content": m.text})
    return out
