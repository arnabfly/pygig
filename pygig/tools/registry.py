"""The tools offered to the model.

Each tool is a dict with:
    name            the name the model uses to call it
    description     what it does; the model relies on this to decide when to use it
    parameters      its inputs, as a JSON Schema
    function        the Python function that does the work
    needs_approval  True if the user must allow each call (anything that changes files or runs commands)

To add a tool, write its function and add one entry to TOOLS, or ship it in a
plugin (see pygig.tools.plugins).
"""

from pygig.tools import command, files

TOOLS = [
    {
        "name": "read_file",
        "description": "Read a file in the project folder: a text file, a PDF or a Word (.docx) file. "
                       "Use it before editing a file.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "File path, relative to the project folder"},
            },
            "required": ["path"],
        },
        "function": files.read_file,
        "needs_approval": False,
    },
    {
        "name": "write_file",
        "description": "Create a file, or replace all of its text. Folders are created if needed.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "File path, relative to the project folder"},
                "content": {"type": "string", "description": "The complete text of the file"},
            },
            "required": ["path", "content"],
        },
        "function": files.write_file,
        "needs_approval": True,
    },
    {
        "name": "edit_file",
        "description": "Replace one piece of text in a file. old_text must appear exactly once in the file.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "File path, relative to the project folder"},
                "old_text": {"type": "string", "description": "The exact text to replace"},
                "new_text": {"type": "string", "description": "The text to put in its place"},
            },
            "required": ["path", "old_text", "new_text"],
        },
        "function": files.edit_file,
        "needs_approval": True,
    },
    {
        "name": "list_files",
        "description": "List the files and folders in a folder of the project. Folder names end with /.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Folder path, relative to the project folder; "
                                                          "\".\" for the project folder itself"},
            },
            "required": [],
        },
        "function": files.list_files,
        "needs_approval": False,
    },
    {
        "name": "find_files",
        "description": "Find files by name in the project folder and all its subfolders. "
                       "Examples of patterns: \"*.pdf\" (all PDF files), \"report*\" (names starting "
                       "with report), \"reports/*.docx\" (Word files under reports).",
        "parameters": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string", "description": "The file name pattern; * means any characters"},
                "path": {"type": "string", "description": "Folder to search in, relative to the project "
                                                          "folder; \".\" (the default) for all of it"},
            },
            "required": ["pattern"],
        },
        "function": files.find_files,
        "needs_approval": False,
    },
    {
        "name": "search_files",
        "description": "Find the lines that contain a piece of text, in all text files of the project folder "
                       "and its subfolders (capital letters do not matter). Use it to find where something "
                       "is mentioned. PDF and Word files are not searched.",
        "parameters": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "The text to look for"},
                "path": {"type": "string", "description": "Folder to search in, relative to the project "
                                                          "folder; \".\" (the default) for all of it"},
            },
            "required": ["text"],
        },
        "function": files.search_files,
        "needs_approval": False,
    },
    {
        "name": "run_command",
        "description": "Run one command in the project folder, e.g. \"python analyse.py\", "
                       "\"pip install pandas\" or \"pytest\". On Windows it runs in PowerShell, "
                       "elsewhere in bash. The user is asked first. Stops after 60 seconds. "
                       "Returns the output; \"[exit N]\" at the start means the command failed.",
        "parameters": {
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": "The command to run"},
            },
            "required": ["command"],
        },
        "function": command.run_command,
        "needs_approval": True,
    },
    {
        "name": "move_to_trash",
        "description": "Delete a file or folder in the project folder by moving it to the Recycle Bin "
                       "(Trash on macOS and Linux), where the user can restore it. The user is asked "
                       "first. Use this tool for every deletion: delete commands in run_command are refused.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "File or folder path, relative to the project folder"},
            },
            "required": ["path"],
        },
        "function": files.move_to_trash,
        "needs_approval": True,
    },
]
