# Writing a Pygig plugin

A plugin adds tools (and, optionally, skills) to Pygig. It is an ordinary Python package: once installed
with pip, Pygig finds it at its next start. Nothing in Pygig itself has to change.

This page is complete on its own: it is all a plugin author needs.

## 1. Requirements

- Python 3.11 or newer
- Pygig installed in the same Python environment: `pip install pygig-harness` (version 0.2.0 or newer)

## 2. Folder layout

```
pygig-example\                     the plugin's own folder, anywhere on the computer
├── pyproject.toml                 package definition and the entry point
├── README.md
└── pygig_example\                 the Python module
    ├── __init__.py                the tools and the TOOLS list
    └── skills\                    optional
        └── example-report\
            └── SKILL.md
```

## 3. `pyproject.toml`

```toml
[build-system]
requires = ["setuptools>=77"]
build-backend = "setuptools.build_meta"

[project]
name = "pygig-example"
version = "0.1.0"
description = "Example Pygig plugin."
requires-python = ">=3.11"
dependencies = ["pygig-harness>=0.2.0"]       # plus any libraries the tools need

# This section makes the package a Pygig plugin:
# "example" is the plugin's name, "pygig_example" the module Pygig loads.
[project.entry-points."pygig.plugins"]
example = "pygig_example"

[tool.setuptools]
packages = ["pygig_example"]

[tool.setuptools.package-data]
pygig_example = ["skills/*/SKILL.md"]          # only needed if the plugin has skills
```

## 4. `__init__.py`: tools

A tool is a Python function plus a dict that describes it to the model.

```python
"""Example Pygig plugin: counts the words in a file of the project folder."""

from pygig.tools.files import read_file


def count_words(path):
    """Number of words in a file of the project folder."""
    text = read_file(path)          # Pygig's own reader: project folder only; text, PDF and Word
    return f"{path}: {len(text.split())} words."


TOOLS = [
    {
        "name": "count_words",
        "description": "Count the words in a file in the project folder (text, PDF or Word).",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "File path, relative to the project folder"},
            },
            "required": ["path"],
        },
        "function": count_words,
        "needs_approval": False,    # it only reads
    },
]
```

## 5. The rules

| # | Rule | If broken |
|---|---|---|
| 1 | `pyproject.toml` declares an entry point in the group `pygig.plugins` | Pygig does not see the plugin |
| 2 | The module has a list named `TOOLS` | the plugin loads with no tools |
| 3 | Every tool has `name`, `description`, `parameters` and `function` | that tool is left out, with a warning |
| 4 | Tool names are unique: no clash with built-in tools or other plugins | that tool is left out, with a warning |
| 5 | `parameters` is JSON Schema of type `object`; its property names match the function's parameter names | the model's call fails with `Error: ...` |
| 6 | The function returns text | other values are converted with `str()`, which may be unreadable for the model |
| 7 | On failure, the function raises an exception with a clear message | (this is correct behaviour) the model receives `Error: <message>` and can try again |

A plugin that fails to load (for example, a missing library) is reported by `/plugins`; Pygig and the
other plugins keep working.

## 6. Good practice

| Topic | Advice |
|---|---|
| Approval | `needs_approval` defaults to `True`. Set `False` only for tools that change nothing. |
| Paths | Use `pygig.tools.files.safe_path(path)` for any path the model gives; it refuses paths outside the project folder. |
| Reading files | `pygig.tools.files.read_file(path)` reads text, PDF and Word files with the same rules as Pygig. |
| Result size | Everything returned is sent to the model. Keep results short; cut long text and say so, e.g. `[... 340 more lines]`. |
| Descriptions | The model chooses tools from their descriptions. Say what the tool does and when to use it, in one or two sentences. |
| Slow work | Plugin tools have no time limit. Long work (e.g. indexing many documents) should report progress in its result, and can be stopped with Ctrl+C. |
| Stored data | Keep the plugin's own data in the user's home folder, e.g. `pygig.auth.credentials.pygig_folder() / "example"` (`~/.pygig/example/`), or in the project folder if the user asked for it there. |
| Secrets | Never write keys into the project folder or into tool results. |
| Dependencies | List them in `dependencies`; pip installs them with the plugin. |

## 7. Skills in a plugin (optional)

A skill is a folder with a `SKILL.md`: a header with a name and description, then plain instructions.
Skills placed in the module's `skills` folder are found automatically.

```
---
name: example-report
description: Report how many words each document in the project folder has.
---
1. Use find_files to find the documents: *.md, *.txt, *.pdf and *.docx.
2. Use count_words on each document.
3. Answer with a table of file and words, sorted by words, largest first.
```

The model sees only the name and description until a task matches; then it reads the whole file. The
user can also start the skill directly: `/example-report`.

## 8. Develop and test

Install the plugin in editable mode, so code changes take effect without reinstalling:

```powershell
cd "C:\path\to\pygig-example"
pip install -e .
pygig
```

In the chat:

| Command | Shows |
|---|---|
| `/plugins` | the plugin and its tools, or why it did not load |
| `/tools` | every tool and where it comes from |
| `/skills` | the plugin's skills |

Restart Pygig after each code change. If the plugin does not appear, it was installed into a different
Python environment: `pip show pygig-harness` and `pip show pygig-example` should report the same
location.

Tool functions are plain Python functions, so they can be tested with pytest directly:

```python
from pygig.tools import files
from pygig_example import count_words


def test_count_words(tmp_path):
    files.project_folder = tmp_path
    (tmp_path / "notes.md").write_text("Buy milk")
    assert count_words("notes.md") == "notes.md: 2 words."
```

## 9. Publish

**PyPI** (the name must be free; a version number can be uploaded only once):

```powershell
pip install build twine
python -m build
twine upload dist/*
```

Users then install it with `pip install pygig-example`.

**GitHub**: users install it with `pip install git+https://github.com/<owner>/pygig-example`.

Names starting with `pygig-` make plugins easy to find. Users should install only plugins they trust: a
plugin runs with the same rights as Pygig.
