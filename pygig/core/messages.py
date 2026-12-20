"""Message shapes used throughout Pygig.

Each provider has its own message format. Pygig keeps a single internal format;
the translators in pygig.ai convert it to and from each provider's format, so the
loop, the session log and the chat never depend on a provider.
"""

from dataclasses import dataclass


@dataclass
class ToolCall:
    """A request from the model to run one tool."""
    id: str          # provider-assigned id; the matching result must carry the same id
    name: str        # tool name, e.g. "read_file"
    arguments: str   # tool inputs as JSON text, exactly as the model produced them


@dataclass
class UserMessage:
    """A message typed by the user."""
    text: str
    role: str = "user"


@dataclass
class AssistantMessage:
    """A reply from the model: text, tool requests, or both."""
    text: str                 # "" when the model only requests tools
    tool_calls: list          # list of ToolCall; [] when the model only answers
    role: str = "assistant"


@dataclass
class ToolResultMessage:
    """The result of one tool call, sent back to the model."""
    tool_call_id: str         # id of the ToolCall this result answers
    text: str
    role: str = "tool"


@dataclass
class Usage:
    """Token counts for one model call, as reported by the provider."""
    input_tokens: int
    output_tokens: int
