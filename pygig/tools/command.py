"""The run_command tool: runs one shell command in the project folder.

Commands run in PowerShell on Windows and in bash elsewhere. Every command needs the
user's approval (see registry.py). A short deny-list refuses some destructive commands
before the user is asked; it is a safety net, not a sandbox: the approval prompt is
the real safeguard.
"""

import platform
import shutil
import subprocess

from pygig.tools import files

TIMEOUT = 60           # seconds before a command is stopped
MAX_OUTPUT = 20000     # characters of output returned to the model

# Commands refused outright: deleting, formatting, shutting down, gaining admin rights.
# Deleting is done with the move_to_trash tool instead, which keeps files restorable.
DELETE = ["rm", "rmdir", "del", "erase", "rd", "remove-item", "ri"]
DENY = DELETE + [
        "format", "diskpart", "mkfs", "dd",
        "shutdown", "restart-computer", "stop-computer", "reboot",
        "sudo", "runas", "reg", "takeown"]


def shell_name():
    """Name of the shell used on this system."""
    if platform.system() == "Windows":
        return "PowerShell"
    return "bash"


def denied_word(command):
    """The first denied word found, or "" if none.

    The command is split at &&, ||, ;, |, & and line breaks, and the first word of each
    part is checked: in "pip install x && rm -rf y" the second part starts with "rm".
    """
    for separator in ["&&", "||", ";", "|", "&", "\n"]:
        command = command.replace(separator, ";")
    for part in command.split(";"):
        words = part.split()
        if len(words) > 0 and words[0].lower() in DENY:
            return words[0]
    return ""


def run_command(command):
    """Run one command in the project folder and return its output and errors as text.

    A failed command (non-zero exit code) is prefixed with "[exit N]".
    """
    word = denied_word(command)
    if word.lower() in DELETE:
        raise ValueError(f'"{word}" is not allowed in Pygig. Use the move_to_trash tool to delete '
                         f'files or folders; they go to the Recycle Bin and can be restored.')
    if word:
        raise ValueError(f'"{word}" is not allowed in Pygig. Ask the user to do this themselves.')

    if platform.system() == "Windows":
        program = ["powershell", "-NoProfile", "-NonInteractive", "-Command", command]
    elif shutil.which("bash"):
        program = ["bash", "-c", command]
    else:
        program = ["sh", "-c", command]

    try:
        result = subprocess.run(program, cwd=files.project_folder, capture_output=True,
                                text=True, encoding="utf-8", errors="replace", timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        return f"[stopped after {TIMEOUT} s] The command took too long. Try a smaller step."

    output = result.stdout.strip()
    errors = result.stderr.strip()
    if output and errors:
        text = output + "\n--- errors ---\n" + errors
    else:
        text = output or errors or "(no output)"
    if len(text) > MAX_OUTPUT:
        text = text[:MAX_OUTPUT] + f"\n[... cut: only the first {MAX_OUTPUT} characters are shown]"

    if result.returncode != 0:
        return f"[exit {result.returncode}] {text}"
    return text
