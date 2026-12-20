<p align="center">
  <img src="https://raw.githubusercontent.com/arnabfly/pygig/main/docs/images/logo.svg" alt="Pygig logo" width="168">
</p>

<h1 align="center">Pygig</h1>

<p align="center">
  <a href="https://pygig.dev">Website</a> ·
  <a href="https://pygig.dev/docs/">Documentation</a> ·
  <a href="https://pypi.org/project/pygig-harness/">PyPI</a>
</p>

A small, readable agent harness for the terminal, written in plain Python.

Pygig connects a language model to the project folder it is started in. The model can read, write,
edit, find and search files there (PDF and Word included) and run commands, and Pygig asks before any
file is changed or any command is run.

**Status:** early version (0.2.0). Works today: chat with streamed, formatted answers and coloured
approval boxes, 12 providers, 8 tools
with approval, plugins that add tools, skills, `/compact` for long conversations, print mode for
scripts, retries when a provider is busy, saved conversations (`/resume`), `AGENTS.md`.

## Install

```
pip install pygig-harness
```

Python 3.11 or newer. The command is `pygig`.

From GitHub (needs Git):

```
pip install git+https://github.com/arnabfly/pygig.git           # newest code
pip install git+https://github.com/arnabfly/pygig.git@v0.2.0    # a fixed version
```

To work on the code:

```
git clone https://github.com/arnabfly/pygig.git
cd pygig
pip install -e ".[dev]"
pytest
```

## Use

```
cd path/to/a/project
pygig
```

Inside the chat:

| Command | What it does |
|---|---|
| `/model` | choose the provider and model; the API key is asked for only the first time |
| `/new` | start a new conversation |
| `/resume` | continue an earlier conversation in this folder |
| `/compact` | replace a long conversation with a short summary |
| `/tools`, `/plugins`, `/skills` | list the tools, plugins and skills |
| `/<skill name> task` | start a skill |
| `/help` | show the commands |
| `/quit` | leave |

Then ask in plain words, for example "What is in notes.md?" or "Make a file plan.md with three steps".

### Print mode

```
pygig -p "Summarise the leave rules in policy.pdf"
pygig -p "Summarise the leave rules in policy.pdf" > summary.txt
```

Answers one question with the model chosen last, then exits; for scripts and scheduled jobs. Only the
answer goes to standard output. No one is there to approve, so tools that change files or run commands
are not run.

## Providers

- Anthropic (its own format)
- OpenAI, OpenRouter, Google Gemini, DeepSeek, Mistral, Groq, xAI, Together AI, Kimi (OpenAI chat format)
- Models on the same computer: Ollama and LM Studio (no key needed)

## Tools

| Tool | What it does | Asks first? |
|---|---|---|
| `read_file` | reads a text, PDF or Word (.docx) file | no |
| `write_file` | creates a file, or replaces its text | yes |
| `edit_file` | replaces one piece of text in a file | yes |
| `list_files` | lists a folder | no |
| `find_files` | finds files by name in all subfolders, e.g. `*.pdf` | no |
| `search_files` | finds the lines that contain a text | no |
| `run_command` | runs a command (PowerShell on Windows, bash elsewhere) | yes |
| `move_to_trash` | deletes a file or folder by moving it to the Recycle Bin, so it can be restored | yes |

The file tools work only inside the folder Pygig was started in. Commands start there; a short
deny-list refuses delete, format and shutdown commands; deleting is done only with `move_to_trash`,
never permanently.

## Plugins

A plugin is a Python package that adds tools and skills. It is installed with pip into the same
environment as Pygig, and found at the next start:

```
pip install <plugin>
```

A plugin names itself in its `pyproject.toml`:

```toml
[project.entry-points."pygig.plugins"]
word-count = "pygig_word_count"
```

and its module has a `TOOLS` list (same format as Pygig's own tools) and, optionally, a `skills`
folder. Plugin tools ask for approval unless the plugin marks them as safe. A plugin runs with the same
rights as Pygig: install only plugins from trusted sources. Plugin authors: see `docs/plugin-guide.md`
and the example in `examples/pygig-word-count` in the source repository.

## Skills

A skill is a folder with a `SKILL.md` file: a short header with a name and description, then plain
instructions.

```
---
name: word-report
description: Report how long the documents in the project folder are.
---
1. Use find_files to find the documents.
2. Use count_words on each one and answer with a table.
```

Skills are found in `.pygig/skills/` in the project folder, in `~/.pygig/skills/`, and in plugins.
Only the names and descriptions are sent to the model; it reads a skill in full when a task matches.

## Safety

- API keys are kept in `~/.pygig/credentials.json` (owner-only access), never in a project folder.
- No telemetry: Pygig sends nothing anywhere except the requests to the chosen model provider.
- Pygig never changes a file or runs a command without asking.
- Conversations are saved in `~/.pygig/sessions/`, never in a project folder.

## Notes for the model

An `AGENTS.md` file in the project folder (or `CLAUDE.md`, if there is no `AGENTS.md`) is read at
start and added to the system prompt. A personal one can be kept in `~/.pygig/AGENTS.md`.

## Licence

Apache-2.0.
