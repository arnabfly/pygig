"""Example Pygig plugin: counts the words in a file of the project folder.

Pygig finds this module through the entry point in pyproject.toml and reads TOOLS.
The skills folder next to this file is found the same way.
"""

from pygig.tools.files import read_file


def count_words(path):
    """Number of words, lines and characters in a file of the project folder.

    The file is read with Pygig's own read_file, so the same rules apply: only
    files inside the project folder, and PDF and Word files work too (for a PDF,
    the "--- page N ---" markers are counted as well).
    """
    text = read_file(path)
    return f"{path}: {len(text.split())} words, {len(text.splitlines())} lines, {len(text)} characters."


TOOLS = [
    {
        "name": "count_words",
        "description": "Count the words, lines and characters of a file in the project folder "
                       "(text, PDF or Word).",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "File path, relative to the project folder"},
            },
            "required": ["path"],
        },
        "function": count_words,
        "needs_approval": False,      # it only reads, so no need to ask
    },
]
