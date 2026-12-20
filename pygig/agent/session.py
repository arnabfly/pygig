"""Saved conversations (the session log), used by /new and /resume.

Each conversation is one JSON Lines file in ~/.pygig/sessions/, never in the
project folder. The first line records the project folder and start time; every
other line is one message:
    {"type": "start", "folder": "C:\\Projects\\demo", "time": "2026-12-10 05:30"}
    {"text": "Hello", "role": "user"}
New messages are appended after every turn, so nothing is lost if Pygig closes.
"""

import json
import uuid
from dataclasses import asdict
from datetime import datetime

from pygig.auth.credentials import pygig_folder
from pygig.core.messages import AssistantMessage, ToolCall, ToolResultMessage, UserMessage


def sessions_folder():
    """The folder holding all saved conversations."""
    return pygig_folder() / "sessions"


class Session:
    """One saved conversation."""

    def __init__(self, folder, path=None, saved=0):
        self.folder = str(folder)   # project folder the conversation belongs to
        self.path = path            # file path; None until the first save
        self.saved = saved          # number of history messages already in the file

    def save(self, history):
        """Append the messages not yet saved. The file is created on the first save."""
        if len(history) <= self.saved:
            return
        if self.path is None:
            folder = sessions_folder()
            folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            now = datetime.now()
            code = uuid.uuid4().hex[:6]   # keeps names unique when two sessions start in the same second
            self.path = folder / (now.strftime("%Y-%m-%d_%H-%M-%S") + "_" + code + ".jsonl")
            start = {"type": "start", "folder": self.folder, "time": now.strftime("%Y-%m-%d %H:%M")}
            with open(self.path, "w", encoding="utf-8") as f:
                f.write(json.dumps(start) + "\n")
        with open(self.path, "a", encoding="utf-8") as f:
            for message in history[self.saved:]:
                f.write(json.dumps(asdict(message)) + "\n")
        self.saved = len(history)


def load(path):
    """Read a saved conversation. Returns (start line as a dict, list of messages)."""
    start = {}
    messages = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            data = json.loads(line)
            if data.get("type") == "start":
                start = data
            else:
                messages.append(to_message(data))
    return start, messages


def to_message(data):
    """Rebuild a message object from its saved dict."""
    if data["role"] == "user":
        return UserMessage(text=data["text"])
    if data["role"] == "assistant":
        calls = []
        for call in data["tool_calls"]:
            calls.append(ToolCall(id=call["id"], name=call["name"], arguments=call["arguments"]))
        return AssistantMessage(text=data["text"], tool_calls=calls)
    return ToolResultMessage(tool_call_id=data["tool_call_id"], text=data["text"])


def list_sessions(folder):
    """Saved conversations of this project folder, newest first.

    Returns (path, label) pairs; a label is the start time and the first question,
    e.g. "2026-12-10 05:30  What is in notes.md?". Damaged files are skipped.
    """
    found = []
    if not sessions_folder().exists():
        return found
    paths = sorted(sessions_folder().glob("*.jsonl"), reverse=True)   # file names start with the time
    for path in paths:
        try:
            start, messages = load(path)
        except (ValueError, KeyError):
            continue
        if start.get("folder") != str(folder):
            continue
        first = ""
        for message in messages:
            if message.role == "user":
                first = message.text.replace("\n", " ")[:60]
                break
        found.append((path, f"{start.get('time', '')}  {first}"))
    return found
