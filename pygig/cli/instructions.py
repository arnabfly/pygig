"""The system prompt.

It consists of Pygig's own instructions (identity, date, folder, tools), the list
of skills (see pygig.cli.skills), and the user's notes files, if present:
    personal notes, for every project:  ~/.pygig/AGENTS.md
    project notes:                      AGENTS.md in the project folder
In each place AGENTS.md is used, or CLAUDE.md if there is no AGENTS.md, so projects
set up for Claude Code work unchanged. Pygig only reads these files; it never creates them.
"""

import platform
from datetime import date
from pathlib import Path

from pygig.auth.credentials import pygig_folder
from pygig.cli.skills import describe_skills
from pygig.tools.command import shell_name

NOTES_NAMES = ["AGENTS.md", "CLAUDE.md"]   # in each place, the first that exists is used
MAX_CHARACTERS = 20000                     # per notes file


def build_instructions(folder, skills=None):
    """The complete system prompt for a chat in this folder.

    skills: the skills found (see pygig.cli.skills.find_skills), or None.
    """
    lines = [
        "You are Pygig, an assistant running in the user's terminal.",
        f"Today's date: {date.today()}. Operating system: {platform.system()}. Project folder: {folder}.",
        "You have tools to read, write, edit, list, find and search files in the project folder,",
        "to move files and folders to the Recycle Bin (the only way to delete),",
        f"and to run commands there ({shell_name()}). read_file also reads PDF and Word (.docx) files.",
        "File paths are relative to the project folder; files outside it cannot be reached.",
        "Read a file before editing it. Pygig itself asks the user before a file is written or edited,",
        "and before every command, so do not ask for confirmation in the chat: when the task is clear,",
        "call the tool directly. Ask only if the task itself is unclear.",
        "When a specific tool exists for a task, for example one added by a plugin, use it instead of",
        "run_command. Use run_command only when no other tool can do the task.",
        "You cannot browse the web. If a task needs that, say so plainly.",
        "Your answers are shown as plain text in a terminal: keep formatting simple and answers concise.",
    ]
    text = "\n".join(lines)
    if skills:
        text = text + "\n\n" + describe_skills(skills)

    # Personal notes come first, so project notes have the last word.
    for path in notes_files(folder):
        notes = path.read_text(encoding="utf-8", errors="replace")
        if len(notes) > MAX_CHARACTERS:
            notes = notes[:MAX_CHARACTERS] + "\n[... cut: the file is longer]"
        text = text + f"\n\n# Notes from {path}\nFollow these notes.\n\n{notes}"
    return text


def notes_files(folder):
    """Paths of the notes files that exist, personal first, then the project's."""
    found = []
    for place in [pygig_folder(), Path(folder)]:
        for name in NOTES_NAMES:
            path = place / name
            if path.is_file():
                found.append(path)
                break                      # AGENTS.md takes precedence over CLAUDE.md
    return found
