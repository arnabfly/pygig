# test_translators.py - checks how Pygig's messages are translated for each format.
# No server is needed: only the translation functions are called.

from pygig.ai.anthropic import to_anthropic_messages
from pygig.ai.openai_chat import to_chat_messages
from pygig.core.messages import AssistantMessage, UserMessage


def test_chat_format_puts_the_system_prompt_first():
    out = to_chat_messages("Be brief.", [UserMessage(text="Hello")])

    assert out == [
        {"role": "system", "content": "Be brief."},
        {"role": "user", "content": "Hello"},
    ]


def test_anthropic_merges_two_user_messages_in_a_row():
    """After a failed call, two user messages follow each other. Anthropic needs them merged."""
    messages = [
        UserMessage(text="Hello"),
        AssistantMessage(text="", tool_calls=[]),   # an empty answer is skipped
        UserMessage(text="Again"),
    ]

    out = to_anthropic_messages(messages)

    assert len(out) == 1
    assert out[0]["role"] == "user"
    assert out[0]["content"] == [{"type": "text", "text": "Hello"}, {"type": "text", "text": "Again"}]


# --- Tools -----------------------------------------------------------------
# One tool description, in Pygig's shape, and one round of using it.

from pygig.ai.anthropic import to_anthropic_tools
from pygig.ai.openai_chat import to_chat_tools
from pygig.core.messages import ToolCall, ToolResultMessage

READ_FILE = {
    "name": "read_file",
    "description": "Read a text file in the project folder.",
    "parameters": {"type": "object",
                   "properties": {"path": {"type": "string"}},
                   "required": ["path"]},
}

ONE_ROUND = [
    UserMessage(text="What is in notes.md?"),
    AssistantMessage(text="", tool_calls=[ToolCall(id="call_1", name="read_file",
                                                   arguments='{"path": "notes.md"}')]),
    ToolResultMessage(tool_call_id="call_1", text="Buy milk"),
]


def test_chat_format_tools():
    assert to_chat_tools([READ_FILE]) == [{
        "type": "function",
        "function": {"name": "read_file",
                     "description": "Read a text file in the project folder.",
                     "parameters": READ_FILE["parameters"]},
    }]

    out = to_chat_messages("Be brief.", ONE_ROUND)

    assert out[2] == {"role": "assistant", "content": "",
                      "tool_calls": [{"id": "call_1", "type": "function",
                                      "function": {"name": "read_file",
                                                   "arguments": '{"path": "notes.md"}'}}]}
    assert out[3] == {"role": "tool", "tool_call_id": "call_1", "content": "Buy milk"}


def test_anthropic_tools():
    assert to_anthropic_tools([READ_FILE]) == [{
        "name": "read_file",
        "description": "Read a text file in the project folder.",
        "input_schema": READ_FILE["parameters"],
    }]

    out = to_anthropic_messages(ONE_ROUND)

    assert out[1] == {"role": "assistant",
                      "content": [{"type": "tool_use", "id": "call_1", "name": "read_file",
                                   "input": {"path": "notes.md"}}]}
    assert out[2] == {"role": "user",
                      "content": [{"type": "tool_result", "tool_use_id": "call_1",
                                   "content": "Buy milk"}]}


# --- Streamed answers --------------------------------------------------------------
# http.stream is replaced by a function that gives prepared events, as a provider
# would send them, so the translators can be checked without a server.
# The example: the model says "Let me read it." and asks for read_file on notes.md,
# with the arguments arriving in two pieces.

import json

import pytest

from pygig.ai import http
from pygig.ai.anthropic import Anthropic
from pygig.ai.errors import ProviderError
from pygig.ai.openai_chat import OpenAIChat


def fake_stream(monkeypatch, events):
    """Make http.stream give these events (dicts), and record the request body."""
    sent = {}

    def stream(label, base_url, url, body, headers, timeout):
        sent["body"] = body
        for event in events:
            yield json.dumps(event)

    monkeypatch.setattr(http, "stream", stream)
    return sent


def test_chat_format_streamed_text_and_tool_request(monkeypatch):
    sent = fake_stream(monkeypatch, [
        {"choices": [{"delta": {"content": "Let me "}}]},
        {"choices": [{"delta": {"content": "read it."}}]},
        {"choices": [{"delta": {"tool_calls": [{"index": 0, "id": "call_1",
                                                "function": {"name": "read_file", "arguments": '{"path": '}}]}}]},
        {"choices": [{"delta": {"tool_calls": [{"index": 0, "function": {"arguments": '"notes.md"}'}}]}}]},
        {"choices": [{"delta": {}, "finish_reason": "tool_calls"}]},
        {"choices": [], "usage": {"prompt_tokens": 50, "completion_tokens": 12}},
    ])
    pieces = []

    answer, usage = OpenAIChat("Fake", "http://x/v1", "key").send(
        "m", "Be brief.", [UserMessage(text="What is in notes.md?")], [READ_FILE], pieces.append)

    assert pieces == ["Let me ", "read it."]               # shown as they arrived
    assert answer.text == "Let me read it."
    assert answer.tool_calls == [ToolCall(id="call_1", name="read_file", arguments='{"path": "notes.md"}')]
    assert (usage.input_tokens, usage.output_tokens) == (50, 12)
    assert sent["body"]["stream"] is True


def test_anthropic_streamed_text_and_tool_request(monkeypatch):
    fake_stream(monkeypatch, [
        {"type": "message_start", "message": {"usage": {"input_tokens": 50}}},
        {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
        {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "Let me "}},
        {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "read it."}},
        {"type": "content_block_stop", "index": 0},
        {"type": "content_block_start", "index": 1,
         "content_block": {"type": "tool_use", "id": "toolu_1", "name": "read_file", "input": {}}},
        {"type": "content_block_delta", "index": 1, "delta": {"type": "input_json_delta", "partial_json": '{"path": '}},
        {"type": "content_block_delta", "index": 1, "delta": {"type": "input_json_delta", "partial_json": '"notes.md"}'}},
        {"type": "content_block_stop", "index": 1},
        {"type": "message_delta", "delta": {"stop_reason": "tool_use"}, "usage": {"output_tokens": 12}},
        {"type": "message_stop"},
    ])
    pieces = []

    answer, usage = Anthropic("Fake", "http://x/v1", "key").send(
        "m", "Be brief.", [UserMessage(text="What is in notes.md?")], [READ_FILE], pieces.append)

    assert pieces == ["Let me ", "read it."]
    assert answer.text == "Let me read it."
    assert answer.tool_calls == [ToolCall(id="toolu_1", name="read_file", arguments='{"path": "notes.md"}')]
    assert (usage.input_tokens, usage.output_tokens) == (50, 12)


def test_an_error_inside_the_stream_is_reported(monkeypatch):
    fake_stream(monkeypatch, [{"type": "error", "error": {"type": "overloaded_error", "message": "Overloaded"}}])

    with pytest.raises(ProviderError) as error:
        Anthropic("Fake", "http://x/v1", "key").send("m", "Be brief.", [UserMessage(text="Hi")])

    assert "Overloaded" in str(error.value)
