"""Translator for Anthropic's Messages API (Claude models).

Differences from the chat completions format:
  - the key goes in the "x-api-key" header, together with "anthropic-version";
  - the system prompt is a top-level field, not a message;
  - "max_tokens" is required;
  - consecutive messages from the same side must be merged into one;
  - tool calls are "tool_use" blocks and tool results are "tool_result" blocks
    on the user side.
"""

import json

import httpx

from pygig.ai import http
from pygig.ai.errors import ProviderError, status_error, unreachable_error
from pygig.core.messages import AssistantMessage, ToolCall, Usage

API_VERSION = "2023-06-01"
MAX_TOKENS = 8192            # upper limit for the length of one answer


class Anthropic:
    """A connection to Anthropic's API."""

    def __init__(self, label, base_url, api_key):
        self.label = label                     # provider name used in error messages
        self.base_url = base_url.rstrip("/")   # "https://api.anthropic.com/v1"
        self.api_key = api_key

    def headers(self):
        """Request headers for Anthropic's API."""
        return {"x-api-key": self.api_key, "anthropic-version": API_VERSION}

    def send(self, model, instructions, messages, tools=None, on_text=None):
        """Send the conversation and return (AssistantMessage, Usage).

        tools: tool descriptions the model may call (see pygig.tools.registry), or None.
        on_text(piece): called with each piece of the answer as it arrives, e.g. to print it.
        """
        body = {
            "model": model,
            "max_tokens": MAX_TOKENS,
            "system": instructions,
            "messages": to_anthropic_messages(messages),
            "stream": True,
        }
        if tools:
            body["tools"] = to_anthropic_tools(tools)

        # The answer arrives as events. The reply is a list of content blocks: "text"
        # blocks hold the answer and "tool_use" blocks hold tool requests. Each block
        # is announced (content_block_start), then filled piece by piece
        # (content_block_delta): text_delta for text, input_json_delta for a tool's
        # arguments. message_start and message_delta carry the token counts.
        text = ""
        requests = {}             # block index -> {"id": ..., "name": ..., "arguments": ...}
        usage = Usage(input_tokens=0, output_tokens=0)
        stop_reason = ""
        for data in http.stream(self.label, self.base_url, f"{self.base_url}/messages",
                                body, self.headers(), 300):
            event = json.loads(data)
            kind = event.get("type")

            if kind == "message_start":
                counts = event.get("message", {}).get("usage") or {}
                usage.input_tokens = counts.get("input_tokens") or 0

            elif kind == "content_block_start":
                block = event.get("content_block", {})
                if block.get("type") == "tool_use":
                    requests[event["index"]] = {"id": block["id"], "name": block["name"], "arguments": ""}

            elif kind == "content_block_delta":
                delta = event.get("delta", {})
                if delta.get("type") == "text_delta":
                    text = text + delta["text"]
                    if on_text:
                        on_text(delta["text"])
                elif delta.get("type") == "input_json_delta" and event["index"] in requests:
                    request = requests[event["index"]]
                    request["arguments"] = request["arguments"] + delta.get("partial_json", "")

            elif kind == "message_delta":
                stop_reason = event.get("delta", {}).get("stop_reason") or ""
                counts = event.get("usage") or {}
                usage.output_tokens = counts.get("output_tokens") or 0

            elif kind == "error":          # e.g. overloaded part-way through the answer
                message = event.get("error", {}).get("message", "unknown error")
                raise ProviderError(f"{self.label}: {message}", "Try again in a moment.")

        if stop_reason == "max_tokens":
            raise ProviderError(f"{self.label}: the answer was cut short (max_tokens).",
                                "Ask for a shorter answer.")

        tool_calls = []
        for index in sorted(requests):
            request = requests[index]
            tool_calls.append(ToolCall(id=request["id"], name=request["name"],
                                       arguments=request["arguments"] or "{}"))
        return AssistantMessage(text=text, tool_calls=tool_calls), usage

    def list_models(self):
        """Names of the Claude models available to this key, sorted alphabetically."""
        try:
            response = httpx.get(f"{self.base_url}/models?limit=100", headers=self.headers(), timeout=20)
        except httpx.HTTPError as err:
            raise unreachable_error(self.label, self.base_url, err)
        if response.status_code != 200:
            raise status_error(self.label, response)

        names = []
        for item in response.json().get("data", []):
            names.append(str(item["id"]))
        names.sort()
        return names


def to_anthropic_messages(messages):
    """Convert Pygig messages to Anthropic messages.

    Anthropic requires the two sides to alternate, so consecutive messages from the
    same side (e.g. two user messages after a failed call) are merged into one.
    """
    out = []
    for m in messages:
        if m.role == "user":
            add_block(out, "user", {"type": "text", "text": m.text})

        elif m.role == "assistant":
            if m.text != "":                    # an interrupted, empty reply carries nothing
                add_block(out, "assistant", {"type": "text", "text": m.text})
            for call in m.tool_calls:
                add_block(out, "assistant", {"type": "tool_use", "id": call.id, "name": call.name,
                                             "input": read_arguments(call.arguments)})

        elif m.role == "tool":                  # Anthropic expects tool results on the user side
            add_block(out, "user", {"type": "tool_result", "tool_use_id": m.tool_call_id,
                                    "content": m.text})
    return out


def to_anthropic_tools(tools):
    """Convert Pygig tool descriptions to Anthropic's "tools" list."""
    out = []
    for tool in tools:
        out.append({"name": tool["name"],
                    "description": tool["description"],
                    "input_schema": tool["parameters"]})
    return out


def read_arguments(arguments):
    """Parse a tool call's JSON arguments into the dict Anthropic expects.

    Invalid JSON (possible after switching provider mid-conversation) becomes {}.
    """
    try:
        value = json.loads(arguments)
    except ValueError:
        return {}
    if isinstance(value, dict):
        return value
    return {}


def add_block(out, role, block):
    """Append a content block, merging it into the last message if that is from the same side."""
    if len(out) > 0 and out[-1]["role"] == role:
        out[-1]["content"].append(block)
    else:
        out.append({"role": role, "content": [block]})
