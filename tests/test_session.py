# test_session.py - checks saving and loading conversations (agent/session.py).
# PYGIG_HOME points to an empty test folder, so the real saved conversations are never touched.

from pygig.agent import session
from pygig.core.messages import AssistantMessage, ToolCall, ToolResultMessage, UserMessage

CONVERSATION = [
    UserMessage(text="What is in notes.md?"),
    AssistantMessage(text="", tool_calls=[ToolCall(id="call_1", name="read_file",
                                                   arguments='{"path": "notes.md"}')]),
    ToolResultMessage(tool_call_id="call_1", text="Buy milk"),
    AssistantMessage(text="notes.md says: Buy milk", tool_calls=[]),
]


def test_save_and_load_give_back_the_same_messages(tmp_path, monkeypatch):
    monkeypatch.setenv("PYGIG_HOME", str(tmp_path))
    saved = session.Session("C:/Projects/demo")

    saved.save(CONVERSATION)
    start, messages = session.load(saved.path)

    assert start["folder"] == "C:/Projects/demo"
    assert messages == CONVERSATION


def test_only_new_messages_are_added(tmp_path, monkeypatch):
    monkeypatch.setenv("PYGIG_HOME", str(tmp_path))
    saved = session.Session("C:/Projects/demo")

    saved.save(CONVERSATION[:2])
    saved.save(CONVERSATION)                 # the first 2 are already in the file
    start, messages = session.load(saved.path)

    assert len(messages) == 4
    assert len(saved.path.read_text().splitlines()) == 5   # the start line + 4 messages


def test_nothing_is_saved_for_an_empty_conversation(tmp_path, monkeypatch):
    monkeypatch.setenv("PYGIG_HOME", str(tmp_path))
    saved = session.Session("C:/Projects/demo")

    saved.save([])

    assert saved.path is None


def test_resume_lists_only_this_folders_conversations(tmp_path, monkeypatch):
    monkeypatch.setenv("PYGIG_HOME", str(tmp_path))
    session.Session("C:/Projects/demo").save(CONVERSATION)
    session.Session("C:/Projects/other").save([UserMessage(text="Hello")])

    found = session.list_sessions("C:/Projects/demo")

    assert len(found) == 1
    assert found[0][1].endswith("What is in notes.md?")
