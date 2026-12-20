# Pygig developer guide

Version 0.2.0. This guide explains how Pygig is organised, how data moves through it, and why the code
is written the way it is. It is meant for anyone who wants to read, review or extend the code.

## Contents

1. What Pygig is
2. Design principles
3. Project layout
4. Architecture: why these folders
5. Data flow
6. Module reference
7. Why the code is written this way
8. Safety model
9. Files Pygig stores
10. Extending Pygig
11. Testing
12. Packaging and release
13. Known limits and planned work
14. References

Appendix: Python features used in the code

---

## 1. What Pygig is

Pygig is an **agent harness**: a program that connects a language model to a computer. The model on its
own can only produce text. The harness gives it tools (read a file, write a file, run a command), runs
the tools the model asks for, returns the results, and repeats until the task is done.

```
  user ──▶ Pygig ──▶ model ──▶ "run read_file on notes.md"
             │                          │
             ◀──── result "Buy milk" ◀──┘ (Pygig runs the tool)
             │
             ──▶ model ──▶ "notes.md says: Buy milk" ──▶ user
```

Pygig runs in a terminal, in the folder where it is started (the **project folder**). It works with
12 providers, including models running on the same computer, and can be extended with plugins and
skills.

**Example used throughout this guide.** The project folder contains `notes.md` with the text
`Buy milk`. The user asks: *What is in notes.md?*

## 2. Design principles

| Principle | What it means in the code |
|---|---|
| Readable | Plain Python: functions, dicts and simple classes; one job per file; comments explain why, not what |
| The user decides | Every change to a file and every command needs the user's approval; reading does not |
| Contained | File tools cannot reach outside the project folder. Commands are not limited in this way; a sandbox is planned |
| Any model | One internal message format; a translator per provider format; local models supported |
| Private | Keys stay in the user's home folder; no telemetry; nothing is sent except requests to the chosen provider |
| Small core | Extra capabilities arrive as plugins (code) or skills (instructions), not as built-in features |
| Testable | The core runs without a network or a screen, so every part can be tested with fake models |

## 3. Project layout

```
pygig\                          the repository
├── pyproject.toml              package definition: name, dependencies, the pygig command
├── README.md                   short description, shown on PyPI
├── LICENSE                     Apache-2.0
├── docs\
│   └── pygig-guide.md          this guide
├── examples\
│   └── pygig-word-count\       an example plugin (section 10.3)
├── tests\                      automated tests, run with pytest
└── pygig\                      the program (the Python package)
    ├── core\
    │   └── messages.py         the internal message format
    ├── ai\
    │   ├── presets.py          the list of providers
    │   ├── openai_chat.py      translator: OpenAI chat completions format
    │   ├── anthropic.py        translator: Anthropic Messages format
    │   ├── http.py             streaming requests and retries
    │   └── errors.py           provider errors in plain language
    ├── auth\
    │   └── credentials.py      API key storage
    ├── agent\
    │   ├── loop.py             the agent loop and /compact
    │   └── session.py          saved conversations
    ├── tools\
    │   ├── files.py            read, write, edit, list, find, search files; move to the Recycle Bin
    │   ├── command.py          run a command
    │   ├── registry.py         the list of built-in tools
    │   └── plugins.py          loading plugins
    ├── cli\
    │   ├── main.py             the pygig command, the chat, print mode
    │   ├── config.py           the chosen provider and model
    │   ├── instructions.py     the system prompt
    │   └── skills.py           loading and reading skills
    └── ui\
        └── screen.py           the chat's screen: welcome box, colours, spinner, approval boxes
```

Every folder inside `pygig\pygig\` contains an empty `__init__.py`, which makes it a Python package, so
one file can import another, for example `from pygig.core.messages import UserMessage`.

## 4. Architecture: why these folders

### 4.1 One responsibility per folder

Each folder answers one question:

| Folder | Question it answers | Represents |
|---|---|---|
| `core` | What does a message look like? | the shared vocabulary of the program |
| `ai` | How is a message sent to a provider and the answer read back? | the connection to the outside model |
| `auth` | Where is the key kept? | secrets |
| `agent` | How does a conversation proceed, step by step? | the behaviour of the agent |
| `tools` | What can the model do on the computer? | the agent's abilities |
| `cli` | What does the user type, and which command runs? | commands and the chat's flow |
| `ui` | How does the chat look? | the screen: colours, boxes, formatted answers |

Keeping these apart means that a change in one place does not spread. Adding a provider touches only
`ai`; adding a tool touches only `tools` (or arrives as a plugin); changing how the chat looks touches only `ui`.

### 4.2 Dependencies point one way

The imports between the folders, as they are in the code:

```
                      ┌──────────▶ agent ──────────┐
                      │              │             ▼
   user ──▶  cli  ────┼──────────▶  ai  ────────▶ core
                      │              
                      ├──────────▶ tools
                      ├──────────▶ ui
                      │
                      └──────────▶ auth  ◀──── (agent, cli: location of ~/.pygig only)
```

An arrow means "imports from". Three rules follow from it:

- **`core` imports nothing** from Pygig, so every other part can rely on it.
- **`agent` imports neither `cli` nor `tools`.** It receives a provider object and a list of tools when
  it is created, and calls them. From `ai` it uses only the error type, `ProviderError`.
- **Only `cli` and `ui` talk to the user.** `cli` decides what happens; `ui` decides how the chat looks.
  No other part prints or reads the keyboard; `agent` reports through callback functions that `cli` provides.

`cli` is the outermost layer: it assembles the parts (chooses the translator, collects the tools, builds
the system prompt) and hands them to the agent. This is the dependency rule of Clean Architecture [1]:
the core does not know about the details around it. The translators in `ai` follow the "ports and
adapters" pattern [2]: the agent expects any object with a `send` method (the port), and each translator
adapts one provider format to it (an adapter).

### 4.3 What this makes possible

| Benefit | Because |
|---|---|
| A new provider is one entry in `presets.py`, or one new translator file | the loop only calls `provider.send(...)` |
| The loop is tested without a network | tests pass a fake object with a `send` method |
| The loop is tested without a screen | the loop never prints; it reports through callbacks |
| Print mode reuses everything | it differs from the chat only in `cli/main.py` |
| Other programs could use the agent as a library later | `agent` does not depend on `cli` |

### 4.4 Why `tests`, `docs` and `examples` sit outside the package

Only `pygig\pygig\` is installed for users (`pyproject.toml` includes `pygig*` packages only). Tests,
documentation and the example plugin are for developers, so they stay in the repository and are not
copied into every installation.

---
## 5. Data flow

### 5.1 Start-up

What happens when the user types `pygig` in a project folder:

```
pygig
  │
  ▼
cli/main.py  main()
  │   reads the command line: no arguments → chat(); "-p question" → run_once()
  ▼
setup(folder)
  ├─ tools/files.py      project_folder = the current folder (fences the file tools)
  ├─ tools/plugins.py    find_plugins(): installed plugins and their tools
  ├─ tools/plugins.py    combine_tools(): built-in tools + plugin tools (faulty ones left out)
  ├─ cli/skills.py       find_skills(): SKILL.md folders (project, personal, plugins)
  │                      + the read_skill tool if any skill was found
  ├─ cli/instructions.py build_instructions(): system prompt = Pygig's rules
  │                      + list of skills + AGENTS.md / CLAUDE.md notes
  └─ agent/loop.py       Agent(provider=None, model="", instructions, tools)
  ▼
connect_saved_model(agent)
  ├─ cli/config.py       read_config(): {"provider": "openai", "model": "gpt-4.1-mini"}
  ├─ ai/presets.py       get_preset("openai"): address, format, key variable
  ├─ main.find_key()     auth/credentials.py, else the environment variable
  └─ make_connection()   OpenAIChat(...) or Anthropic(...) → agent.provider
  ▼
ui/screen.py     welcome(): the box with the logo, provider, model, folder,
                 notes, plugins and skills
  ▼
input loop: "> "
```

If no model has been chosen yet, the agent starts without a provider, and the user is asked to type
`/model`.

### 5.2 One turn, overview

```
 user text
    │
    ▼
 cli/main.py ─────── a command (/model, /new, ...)? ──▶ handled in main.py, no model call
    │ otherwise
    ▼
 agent.run(text, on_tool, approve, on_text)            agent/loop.py
    │  history.append(UserMessage)
    │
    │  ┌───────────────── repeat, at most 20 model calls ─────────────────┐
    │  │ recent(history): the last 60 messages, starting with a user one │
    │  │        │                                                        │
    │  │        ▼                                                        │
    │  │ provider.send(model, instructions, messages, tools, on_text)    │  ai/openai_chat.py
    │  │        │   translate to the provider format                     │  or ai/anthropic.py
    │  │        │   http.stream(): POST, read the answer piece by piece  │  ai/http.py
    │  │        │   each piece of text ──▶ on_text ──▶ printed at once   │
    │  │        ▼                                                        │
    │  │ AssistantMessage(text, tool_calls) + Usage                      │
    │  │        │                                                        │
    │  │        ├── no tool calls ──▶ turn ends ─────────────────────────┼──▶ return
    │  │        │                                                        │
    │  │        ▼ for each tool call                                     │
    │  │ needs approval? ──▶ approve(call) ──▶ the user chooses          │  cli/main.py
    │  │        │                                                        │
    │  │ run_tool(): function(**arguments) ──▶ text, or "Error: ..."     │  tools/...
    │  │ history.append(ToolResultMessage); on_tool(call, result)       │
    │  └─────────────────────────────────────────────────────────────────┘
    ▼
 session.save(history)                                  agent/session.py
 stats line: [1.6 s | 1508 tokens in, 50 out]
```

### 5.3 Worked example: "What is in notes.md?"

The data at every stage, for the OpenAI chat format.

**Step 1. The user types the question.** `main.py` calls `agent.run("What is in notes.md?", ...)`.
The loop appends one internal message:

```python
history = [UserMessage(text="What is in notes.md?")]
```

**Step 2. First model call.** `OpenAIChat.send` translates the history (`to_chat_messages`) and the
tools (`to_chat_tools`) and posts this body to `https://api.openai.com/v1/chat/completions`:

```json
{
  "model": "gpt-4.1-mini",
  "messages": [
    {"role": "system", "content": "(the system prompt)"},
    {"role": "user", "content": "What is in notes.md?"}
  ],
  "stream": true,
  "stream_options": {"include_usage": true},
  "tools": [
    {"type": "function", "function": {
      "name": "read_file",
      "description": "Read a file in the project folder: a text file, a PDF or a Word (.docx) file. ...",
      "parameters": {"type": "object",
                     "properties": {"path": {"type": "string", "description": "File path, ..."}},
                     "required": ["path"]}}},
    "... the other tools ..."
  ]
}
```

**Step 3. The streamed answer.** The provider answers in pieces; `http.stream` yields the text after
each `data:`. Here the model requests a tool, and the arguments arrive in two parts:

```
data: {"choices":[{"delta":{"tool_calls":[{"index":0,"id":"call_1","function":{"name":"read_file","arguments":"{\"path\": "}}]}}]}
data: {"choices":[{"delta":{"tool_calls":[{"index":0,"function":{"arguments":"\"notes.md\"}"}}]}}]}
data: {"choices":[{"delta":{},"finish_reason":"tool_calls"}]}
data: {"choices":[],"usage":{"prompt_tokens":700,"completion_tokens":18}}
data: [DONE]
```

The translator joins the parts with the same `index` and returns:

```python
AssistantMessage(text="", tool_calls=[ToolCall(id="call_1", name="read_file",
                                               arguments='{"path": "notes.md"}')])
Usage(input_tokens=700, output_tokens=18)
```

**Step 4. The tool runs.** `read_file` does not need approval. `run_tool` parses the arguments and calls
`files.read_file(path="notes.md")`, which checks the path with `safe_path` and returns `"Buy milk"`.
The loop appends the request and the result, and `on_tool` prints one line:

```python
history = [UserMessage(text="What is in notes.md?"),
           AssistantMessage(text="", tool_calls=[ToolCall(id="call_1", ...)]),
           ToolResultMessage(tool_call_id="call_1", text="Buy milk")]
```
```
  [read_file] Buy milk
```

**Step 5. Second model call.** The same request, now with three messages after the system prompt:

```json
[
  {"role": "system", "content": "(the system prompt)"},
  {"role": "user", "content": "What is in notes.md?"},
  {"role": "assistant", "content": "",
   "tool_calls": [{"id": "call_1", "type": "function",
                   "function": {"name": "read_file", "arguments": "{\"path\": \"notes.md\"}"}}]},
  {"role": "tool", "tool_call_id": "call_1", "content": "Buy milk"}
]
```

For Anthropic, `to_anthropic_messages` produces the same conversation in its format: the system prompt
moves to a top-level `system` field, the request becomes a `tool_use` block, and the result becomes a
`tool_result` block on the user side:

```json
[
  {"role": "user", "content": [{"type": "text", "text": "What is in notes.md?"}]},
  {"role": "assistant", "content": [{"type": "tool_use", "id": "call_1", "name": "read_file",
                                     "input": {"path": "notes.md"}}]},
  {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "call_1", "content": "Buy milk"}]}
]
```

**Step 6. The answer.** The model now answers in text. Each piece goes to `on_text` and is printed at
once, so the user sees the sentence appear word by word. No tool is requested, so the turn ends.

```
> What is in notes.md?
  [read_file] Buy milk
notes.md says: Buy milk

[1.6 s | 1430 tokens in, 27 out]
```

The token counts are the sums over both model calls. (All numbers in this example are illustrative.)

**Step 7. Saved.** `session.save` appends the four messages to the conversation's file in
`~/.pygig/sessions/` (section 9.3).

### 5.4 A change that needs approval

The user asks: *Add the line Buy eggs to notes.md.* The model requests `edit_file`. Because `edit_file`
has `needs_approval: True`, the loop calls `approve(call)` before running it:

```
╭─ Pygig wants to run edit_file ─╮
│ notes.md                       │
│   Buy milk                     │
│ + Buy eggs                     │
╰────────────────────────────────╯
? Allow this?
  » Yes
    Yes, and don't ask again for edit_file
    No
```

The box (`ui/screen.request_view`) shows exactly what will change: for an edit, unchanged lines plain,
removed lines in red with `-`, added lines in green with `+`; for a new file, its content with syntax
colours; for a command, the command as it will run.

| Choice | Result |
|---|---|
| Yes | the tool runs |
| Yes, and don't ask again | the tool runs; `edit_file` is added to `always_allowed` until Pygig closes |
| No, or Ctrl+C | the tool does not run; the model receives `Not done: the user did not allow this. Ask the user what to do instead.` |

The model always receives a result for every request, so it knows what happened and can continue.

### 5.5 When something goes wrong

| Situation | Where it is handled | What the user sees |
|---|---|---|
| Provider busy (429, 5xx, 529) | `http.stream` retries: 3 attempts, waits 2 s and 4 s, or Retry-After up to 30 s | a short delay |
| Wrong key, unknown model, no credit | `errors.status_error` | `Error: OpenAI: 401 ...` and a hint, e.g. `Type /model to enter a new key.` |
| Provider not reachable | `errors.unreachable_error` | the address, and a hint (internet, or is Ollama running?) |
| A tool fails (missing file, bad path) | `loop.run_tool` | nothing special; the model receives `Error: notes.md does not exist.` and can try something else |
| The model never stops calling tools | the step limit in `loop.run` | `Stopped: still working after 20 steps. ...` |
| Ctrl+C during a turn | `main.chat` | `Interrupted.`; unanswered tool requests get `Not done: stopped by the user.` (`close_open_tool_calls`) so the next turn is valid |

The conversation is saved in every one of these cases.

### 5.6 Choosing a model: `/model`

```
/model
  ├─ 1. provider list (questionary, filter by typing)      ai/presets.py
  ├─ 2. key: saved → environment variable → ask (hidden)   auth/credentials.py
  ├─ 3. model list from the provider (GET /models)         translator.list_models()
  │      401: ask for the key again; other errors: type the model name instead
  ├─ 4. model list (filter by typing, e.g. "4.1")
  └─ 5. save: a newly typed key → credentials.json
            choice → config.json; agent.provider and agent.model switch
```

The conversation is kept, so a question can be asked of one model and continued with another.

### 5.7 Long conversations: the window and `/compact`

Every call sends at most the last 60 messages (`recent`). The window always starts with a user message,
because providers reject a conversation that starts with a tool result. If a long tool run leaves no
user message in the window, the task (the last user message) is sent first.

`/compact` summarises instead of forgetting:

```
history (e.g. 80 messages)
  │ transcript(): plain text, tool results cut to 2,000 characters, total to 100,000
  ▼
provider.send(summary instructions, [one message: request + transcript])
  │
  ▼
history = [UserMessage("Summary of the conversation so far:\n\n...")]
  │
  ▼
saved as a new conversation file; the full one remains available in /resume
```

The conversation is sent as plain text, not as messages, so the request contains no tool calls and
works the same with every provider.

The summary is requested as neutral notes in the third person ("The user asked ...", "The assistant
changed ..."), with no greeting, questions or offers, and only what the conversation shows. A summary
written as if speaking to the user ("you asked", "let me know") would later be read by the model as part
of the conversation and could mislead it about who said what.

### 5.8 Print mode: `pygig -p "question"`

```
run_once(question)
  ├─ setup(folder), connect_saved_model(agent)      same as the chat
  ├─ "/name task"? → the skill's message            same as the chat
  ├─ agent.run(question,
  │            on_text  = print to standard output,
  │            on_tool  = print to standard error,
  │            approve  = refuse)                   no one is present to approve
  ├─ session.save(history)
  └─ exit code: 0 done, 1 error, 130 Ctrl+C
```

Only the answer goes to standard output, so `pygig -p "..." > answer.txt` stores the answer alone.
Tools that need approval are not run; a note on standard error lists them.

### 5.9 Plugins and skills in use

```
start-up                                         during a turn
────────                                         ─────────────
entry points "pygig.plugins"                     the model sees every tool, built-in or
  └─ module.TOOLS ──▶ agent.tools                plugin, in the same list, and calls
  └─ module/skills/ ──▶ skill places             them the same way

skill places ──▶ name + description              a task matches a description
  └─ system prompt "# Skills" (one line each)      └─ model calls read_skill(name)
                                                      └─ full SKILL.md returned
                                                         └─ model follows it

user types "/word-report only PDFs"
  └─ start_skill(): message = the skill's instructions + "Task: only PDFs"
```

Only one line per skill is sent at the start. A skill's full instructions cost tokens only when used.

---
## 6. Module reference

Each file is described by its purpose, its main contents, and the reasons behind its form.

### 6.1 `core/messages.py`

**Purpose.** The internal message format, used by every other part.

| Class | Fields |
|---|---|
| `UserMessage` | `text`, `role="user"` |
| `AssistantMessage` | `text` (`""` if the model only calls tools), `tool_calls` (list of `ToolCall`), `role="assistant"` |
| `ToolResultMessage` | `tool_call_id` (the request it answers), `text`, `role="tool"` |
| `ToolCall` | `id`, `name`, `arguments` (JSON text, exactly as the model produced it) |
| `Usage` | `input_tokens`, `output_tokens` |

**Why.** Every provider has its own format. With one internal format, the loop, the saved conversations
and the screen never depend on a provider; only the translators know the outside formats. The classes are
`@dataclass`es: plain containers that can be compared in tests (`==`) and turned into JSON for saving
(`dataclasses.asdict`). `arguments` stays as text because the model may produce invalid JSON; it is
parsed only when the tool runs, where an error can be reported back to the model.

### 6.2 `ai/presets.py`

**Purpose.** The list of providers. Each entry is a dict:

```python
{"id": "openai", "label": "OpenAI", "format": "openai-chat",
 "base_url": "https://api.openai.com/v1", "needs_key": True,
 "key_env": "OPENAI_API_KEY", "key_url": "https://platform.openai.com/api-keys"}
```

`format` selects the translator. Included: OpenAI, Anthropic, OpenRouter, Google Gemini, DeepSeek,
Mistral, Groq, xAI, Together AI, Kimi (Moonshot), and on the same computer Ollama and LM Studio.
Local addresses use `127.0.0.1` rather than `localhost`, because on some systems `localhost` resolves to
the IPv6 address, where these servers do not listen.

**Why.** Most providers accept the same format, so a new provider is usually one entry, with no code.

### 6.3 `ai/openai_chat.py`

**Purpose.** The translator for the OpenAI chat completions format, which most providers accept.

| Function | What it does |
|---|---|
| `OpenAIChat.send(model, instructions, messages, tools, on_text)` | builds the request, streams the answer, returns `(AssistantMessage, Usage)` |
| `OpenAIChat.list_models()` | the provider's chat models, for `/model`; filters out embedding, speech and image models (`NOT_CHAT`) |
| `to_chat_messages` | internal messages to the chat format, system prompt first |
| `to_chat_tools` | tool dicts to the chat format's `tools` list |

Details handled: tool requests arriving in parts (joined by `index`); servers that send no tool id
(`call_0` is used); an empty answer stream (usually a wrong address); `finish_reason == "length"` (the
answer was cut); an empty assistant message left by an interruption (skipped, as providers reject it).

### 6.4 `ai/anthropic.py`

**Purpose.** The translator for Anthropic's Messages API. Same interface as `OpenAIChat`.

Differences it handles: the key goes in `x-api-key` with `anthropic-version`; the system prompt is a
top-level field; `max_tokens` is required (8192); consecutive messages from the same side must be merged
(`add_block`); tool requests are `tool_use` blocks and results are `tool_result` blocks on the user side;
the stream uses named events (`message_start`, `content_block_start`, `content_block_delta`,
`message_delta`, `error`).

**Why two translators and not one general one.** The two formats differ in structure, not only in names.
One file per format keeps each one readable and testable on its own, and a third format would be a third
file without touching the others.

### 6.5 `ai/http.py`

**Purpose.** Sending a request and reading the streamed answer, with retries.

| Function | What it does |
|---|---|
| `stream(label, base_url, url, body, headers, timeout)` | a generator: yields the text after each `data:` line until `[DONE]` |
| `waiting_time(response, attempt)` | 2 s, 4 s, or the provider's `Retry-After` (at most 30 s) |

Retried statuses: 429, 500, 502, 503, 504 and 529, with 3 attempts in total. Other errors are reported at
once, because a retry would not help (for example a wrong key).

**Why a generator.** `yield` hands each piece to the translator as soon as it arrives, so the first words
can be shown while the rest is still being written. **Why here.** Both translators share it, so retries
and error handling exist in one place.

### 6.6 `ai/errors.py`

**Purpose.** `ProviderError(message, hint, status)`: a failed model call in plain language, with a hint.

`HINTS` maps common statuses to advice (401: the key was rejected; 404: model or address not found; 429:
rate limit or no credit). `status_error` keeps the provider's own message; `unreachable_error` names the
address and suggests checking the connection or the local server.

**Why.** The user sees the same kind of message whichever provider failed, and always with a next step.

### 6.7 `auth/credentials.py`

**Purpose.** API key storage in `~/.pygig/credentials.json` (section 9.1).

| Function | What it does |
|---|---|
| `pygig_folder()` | `~/.pygig`, or the folder in the `PYGIG_HOME` environment variable (used by tests) |
| `read_keys`, `get_key`, `save_key`, `remove_key` | read and change the keys |
| `write_keys` | writes to a temporary file, sets owner-only permissions (0600), then renames it over the old file |

**Why.** Keys never live in a project folder, so they cannot be committed to Git or shared by accident.
The write-then-rename step means a crash can never leave a half-written file. A damaged file stops Pygig
with a clear message instead of silently losing keys.

### 6.8 `agent/loop.py`

**Purpose.** The agent loop: the core behaviour.

| Part | What it does |
|---|---|
| `Agent(provider, model, instructions, tools)` | one conversation; `history` holds every message |
| `run(text, on_tool, approve, on_text)` | one turn (section 5.2); at most `STEP_LIMIT = 20` model calls |
| `compact()` | replaces the history with a summary (section 5.7) |
| `needs_approval`, `run_tool` | look up and run a requested tool; errors become `Error: ...` text |
| `recent(history)` | the last `MAX_HISTORY = 60` messages, starting with a user message |
| `transcript(history)` | the conversation as plain text, for `compact` |
| `close_open_tool_calls(history)` | after Ctrl+C, gives unanswered tool requests a `Not done` result |

**Why it never prints.** It reports through three callbacks: `on_text` (a piece of the answer), `on_tool`
(a tool has run) and `approve` (may this tool run?). The chat prints them, print mode routes them
differently, and tests record them. The same loop serves all three without change.

**Why tool errors are returned, not raised.** A missing file is normal during work. Returned as text, it
lets the model read the error and try something else, instead of ending the turn.

**Why a step limit.** A model that keeps calling tools would otherwise run, and cost, without end.

### 6.9 `agent/session.py`

**Purpose.** Saved conversations (section 9.3).

| Part | What it does |
|---|---|
| `Session(folder, path, saved)` | one conversation file; `saved` counts the messages already written |
| `save(history)` | appends only the new messages; creates the file on the first save |
| `load(path)` | reads a file back into message objects (`to_message`) |
| `list_sessions(folder)` | this folder's conversations, newest first, labelled with time and first question |

**Why JSON Lines and appending.** One message per line can be appended without rewriting the file, so
saving after every turn is cheap and nothing is lost if Pygig closes. The files are plain text that any
tool can read. A random 6-character code in each file name keeps two conversations started in the same
second apart.

### 6.10 `tools/files.py`

**Purpose.** The file tools: `read_file`, `write_file`, `edit_file`, `list_files`, `find_files`,
`search_files`, `move_to_trash`.

| Element | Role |
|---|---|
| `project_folder` | the folder Pygig was started in; set by `main.setup` |
| `safe_path(path)` | resolves `..` and links, then refuses any path outside the project folder |
| `read_pdf`, `read_word` | PDF text page by page (`--- page N ---`); Word paragraphs then tables (cells joined by ` \| `) |
| `all_files` | every file below a folder, skipping `.git`, `.venv`, `node_modules` and similar, and symbolic links |
| `MAX_CHARACTERS = 50000`, `MAX_RESULTS = 100` | limits on what is returned to the model |
| `move_to_trash(path)` | moves a file or folder to the Recycle Bin (Trash on macOS and Linux) with the `send2trash` library; refuses the project folder itself, paths outside it, and links |
| `trash_summary(path)`, `trash_name()` | what would be moved (`file, 2 KB`, `folder with 12 files`); the system's name for its bin |

**Why `edit_file` needs a unique match.** Replacing text that occurs twice could change the wrong place.
Requiring exactly one occurrence makes every edit unambiguous; the error tells the model to include more
surrounding text.

**Why deleting means moving to the Recycle Bin.** A model can misunderstand which file or folder is
meant. With `move_to_trash`, every deletion needs approval, the approval box shows what goes (a folder
with its number of files), and a mistake can be undone from the Recycle Bin. Nothing in Pygig deletes
permanently.

**Why the limits.** Everything a tool returns is sent to the model. A 5 MB log would fill the model's
context and cost money, so long results are cut, with a note saying so.

### 6.11 `tools/command.py`

**Purpose.** `run_command(command)`: runs one command in the project folder; PowerShell on Windows, bash
(or sh) elsewhere. Stops after 60 s; output cut to 20,000 characters; a failed command starts with
`[exit N]`.

`DENY` refuses some destructive commands (deleting, formatting, shutting down, gaining admin rights)
before the user is asked. `denied_word` checks the first word of every part of a chained command, so
`pip install x && rm -rf y` is caught. For a delete command (`DELETE`: `rm`, `del`, `Remove-Item` and
similar), the error tells the model to use `move_to_trash` instead, so deleting still works, but
restorably and with approval.

**Why the deny-list is not the safeguard.** A list of words cannot cover every harmful command. The
approval prompt is the real safeguard; the deny-list only catches obvious mistakes early (section 8).

### 6.12 `tools/registry.py`

**Purpose.** `TOOLS`: the list of built-in tools. Each tool is a dict:

| Key | Meaning |
|---|---|
| `name` | the name the model calls |
| `description` | what it does; the model decides when to use a tool from this text |
| `parameters` | its inputs, as JSON Schema |
| `function` | the Python function that does the work |
| `needs_approval` | `True` if the user must allow each call |

**Why plain dicts.** A tool is data plus one function. A dict says that directly, can be read at a glance,
and is the same format plugins use, so a plugin author has nothing new to learn.

### 6.13 `tools/plugins.py`

**Purpose.** Finding and loading plugins (section 10.3).

| Function | What it does |
|---|---|
| `find_plugins()` | loads every entry point in the group `pygig.plugins`; returns name, tools, skills folder and error for each |
| `combine_tools(built_in, plugins)` | built-in tools followed by plugin tools; leaves out tools with missing keys or a name already in use, with a warning |
| `tool_names(tools)` | the names of a list of tools |

**Why entry points.** They are Python's standard way for packages to announce add-ons to each other.
`pip install` is therefore the whole installation, with no separate plugin manager to build or learn.
**Why errors are collected, not raised.** One faulty plugin must not stop Pygig or the other plugins.

### 6.14 `cli/main.py`

**Purpose.** The `pygig` command: the chat, print mode, and every slash command. The only module that
reads the keyboard and prints.

| Group | Functions |
|---|---|
| Entry and set-up | `main`, `setup`, `connect_saved_model`, `make_connection`, `find_key`, `ask_key` |
| Chat and print mode | `chat`, `run_once`, `refuse` |
| Tool lines and print mode | `show_tool` (chat, through `ui/screen.py`), `print_piece`, `finish_line`, `show_tool_quietly`, `shorten` |
| Approval | `approve` (shows the box from `ui/screen.py`, then asks), `always_allowed` |
| Commands | `choose_model`, `choose_session`, `compact_conversation`, `start_skill`, `show_tools`, `show_plugins`, `show_skills` |
| Lists | `pick`: an arrow-key list with type-to-filter (questionary) |

| Command | Action |
|---|---|
| `/model` | choose provider, key and model (section 5.6) |
| `/new` | start a new conversation |
| `/resume` | continue an earlier conversation of this folder |
| `/compact` | replace the conversation with a summary |
| `/tools`, `/plugins`, `/skills` | list them |
| `/<skill name> task` | start a skill |
| `/help`, `/quit` | help; leave |

**Why `setup` and `connect_saved_model` are separate functions.** The chat and print mode share them, so
both run with exactly the same tools, skills and model.

### 6.15 `cli/config.py`

**Purpose.** The chosen provider and model in `~/.pygig/config.json`: `read_config`, `write_config`.
A damaged or incomplete file counts as missing, so `/model` simply sets it again. No secrets are stored.

### 6.16 `cli/instructions.py`

**Purpose.** The system prompt: `build_instructions(folder, skills)`.

It contains, in this order: Pygig's rules (identity, date, operating system, project folder, the tools,
that approval is handled by Pygig so the model should not ask for confirmation in the chat, that a
specific tool (for example from a plugin) is preferred to `run_command`, no web
access, plain-text answers); the list of skills; the notes files.

`notes_files(folder)` finds the notes: first `~/.pygig/`, then the project folder; in each place
`AGENTS.md`, or `CLAUDE.md` if there is no `AGENTS.md`. Each file is cut at 20,000 characters.

**Why both names.** `AGENTS.md` is the open convention used by several agents [3]; reading `CLAUDE.md`
as a fallback means projects set up for Claude Code work unchanged. Pygig only reads these files; it never
creates them. **Why project notes come last.** Personal notes set general habits; project notes, read
after them, can refine those habits for one project.

### 6.17 `cli/skills.py`

**Purpose.** Skills (section 10.4).

| Part | What it does |
|---|---|
| `skill_places(folder, plugins)` | `<project>/.pygig/skills`, `~/.pygig/skills`, then each plugin's `skills` folder |
| `find_skills(places)` | every folder with a `SKILL.md` that has a description; the first skill found with a name wins |
| `read_header`, `instructions_of` | the `name:` and `description:` lines; the text after the header |
| `describe_skills` | the `# Skills` part of the system prompt |
| `skill_request` | the message sent for `/<skill name> task` |
| `read_skill`, `READ_SKILL_TOOL` | the tool the model uses to read a skill, or another file in its folder |
| `loaded` | the skills of this run, set by `main.setup` |

**Why a separate `read_skill` tool.** Skill folders lie outside the project folder (in the home folder or
inside a plugin), where `read_file` may not go. `read_skill` reads only inside skill folders and changes
nothing, so the project fence stays intact.

---
### 6.18 `ui/screen.py`

**Purpose.** How the chat looks. Only the chat uses it; print mode writes plain text.

| Part | What it does |
|---|---|
| `LOGO`, `logo()`, `block()` | the logo as pixels (`T` teal, `O` orange, `.` empty); each character shows two pixels with `▀`, `▄` or `█` |
| `welcome(model_line, folder, details)` | the teal box at start: logo, provider and model, folder, notes, plugins, skills |
| `ask()` | reads a line after a teal `>` |
| `start_waiting`, `stop_waiting` | the spinner (`Thinking...`) until the first words or the next tool arrive |
| `show_text(piece)`, `end_answer()` | the answer, redrawn as Markdown while it streams in; printed once in full at the end |
| `Lines` | draws an answer without the spaces that pad each line to full width, so copied text has no trailing spaces; while streaming, shows only the last lines that fit on the screen |
| `show_tool`, `error`, `warning`, `hint`, `done`, `stats` | one line each, in the colour of its meaning |
| `show_request`, `request_view` | the yellow approval box: a coloured change for `edit_file` (`-` red, `+` green), the new content with syntax colours for `write_file`, the exact command for `run_command`, the inputs for other tools |

**Colours.** Each colour has one meaning: teal (the logo's `#00A99D`) for Pygig itself (box, prompt,
spinner); grey for tool lines and statistics; yellow for approval boxes, hints and warnings; red for
errors and removed lines; green for added lines and finished actions. The answer keeps the terminal's
normal colour, so it is readable on dark and light backgrounds. Exact colours appear in modern terminals;
older ones use the nearest standard colour.

**Why a separate folder.** `cli` decides what happens; `ui` decides how it looks. The screen can change
without touching the chat's logic, and the chat's logic can be read without drawing code in between.

**Why `rich`.** It draws colours, boxes, Markdown and syntax colours, works in PowerShell, macOS and Linux
terminals, and turns colours off when the output is not a terminal.

## 7. Why the code is written this way

The code follows a small set of conventions. Each serves the first principle: anyone should be able to
read the code and check what it does.

| Convention | Example | Reason |
|---|---|---|
| Plain functions; classes only where they hold state | `Agent`, `Session` and the translators are classes; tools are functions | a function is the simplest unit to read and test; a class appears only where data must persist between calls |
| Dataclasses for messages | `UserMessage(text="Hello")` | clear fields, comparison with `==` in tests, conversion to JSON with `asdict` |
| Dicts for tools and providers | `{"name": "read_file", ...}` | data stays data; a plugin author or a new provider needs no new class |
| Explicit loops instead of compressed expressions | `for tool in tools: if tool["name"] == ...` | each step is visible, so a mistake is easy to spot |
| No type hints in signatures | types are given in docstrings, in words | shorter, more familiar code; the docstring states what goes in and comes out |
| A docstring at the top of every file and every function | `"""The agent loop. ..."""` | `help()` and editors show it; a reader knows a file's job before reading its code |
| Comments explain why, not what | `# 127.0.0.1, not "localhost": ...` | the code already says what it does; the reason is what is hard to recover later |
| Named limits in capitals at the top | `MAX_HISTORY = 60`, `TIMEOUT = 60` | every limit is easy to find, explain and change |
| Errors the model can fix are returned as text | `Error: notes.md does not exist.` | the model reads it and tries again; the turn continues |
| Errors the user must fix are raised | `ProviderError` with a hint | the user sees what happened and what to do next |
| The core never prints | callbacks `on_text`, `on_tool`, `approve` | the same loop serves the chat, print mode and the tests |
| Files are written atomically | temporary file, then `os.replace` | a crash cannot leave a half-written key or settings file |
| Few dependencies | `httpx`, `questionary`, `pypdf`, `python-docx`, `rich`, `send2trash` | each dependency is code to trust and maintain; every one here has a single clear job |
| Plain-language messages | `Type /model to enter a new key.` | every message tells the user the next step |

**The six dependencies.** `httpx`: HTTP requests with streaming and timeouts. `questionary`: the
arrow-key lists with type-to-filter. `pypdf`: text from PDF files. `python-docx`: text from Word files.
`rich`: colours, boxes and formatted answers in the chat. `send2trash`: moving files to the Recycle Bin.
Everything else uses Python's standard library.

**Module-level settings.** `files.project_folder`, `skills.loaded` and `main.always_allowed` are set once
per run at module level. This keeps function signatures short. The trade-off is that one process serves
one project folder at a time, which matches how a terminal program is used.

---

## 8. Safety model

| Risk | Protection | Where |
|---|---|---|
| The model changes or deletes files without consent | every write, edit and command needs approval; the model is told so | `registry.py` (`needs_approval`), `loop.run`, `main.approve` |
| The model reads private files elsewhere on the computer | file tools are fenced to the project folder; `..` and links are resolved before the check; symbolic links are skipped when finding and searching | `files.safe_path`, `files.all_files` |
| An obviously destructive command | refused before the user is even asked | `command.DENY`, `denied_word` |
| A file or folder deleted by mistake | deleting only moves to the Recycle Bin, after approval showing what goes | `files.move_to_trash`, `screen.trash_view` |
| A command that never ends | stopped after 60 s | `command.TIMEOUT` |
| Keys leaking into a project or Git | keys only in `~/.pygig/credentials.json`, owner-only permissions; entered hidden | `credentials.py`, `main.ask_key` |
| Data sent to third parties | no telemetry; requests go only to the chosen provider; local models keep everything on the computer | the whole program |
| Unattended runs changing files | print mode refuses every tool that needs approval | `main.refuse` |
| A plugin tool with unknown effects | plugin tools ask for approval unless the plugin marks them as read-only | `plugins.find_plugins` |
| A skill reading outside its folder | `read_skill` reads only inside the skill's folder | `skills.read_skill` |

**Limits.** Approved commands run with the user's own rights; there is no sandbox yet. Plugins run inside
Pygig's process with full access, so only trusted plugins should be installed. Saved conversations contain
everything the tools read; they stay in the user's home folder.

---

## 9. Files Pygig stores

Everything lives in `~/.pygig/` (on Windows `C:\Users\<name>\.pygig\`), never in a project folder. The
environment variable `PYGIG_HOME` moves this folder; the tests use it.

### 9.1 `credentials.json`

```json
{"api_keys": {"openai": "sk-...", "anthropic": "sk-ant-..."}}
```

A newly typed key is saved when `/model` completes; a key the provider rejects (401) is asked for again
and never saved. If no key is saved, the provider's environment variable is used, e.g. `OPENAI_API_KEY`.

### 9.2 `config.json`

```json
{"provider": "openai", "model": "gpt-4.1-mini"}
```

### 9.3 `sessions/`

One file per conversation, named by its start time and a random code, e.g.
`2026-12-11_03-39-12_58039e.jsonl`. One JSON object per line; the worked example of section 5.3 is saved as:

```
{"type": "start", "folder": "C:\\Projects\\demo", "time": "2026-12-11 03:39"}
{"text": "What is in notes.md?", "role": "user"}
{"text": "", "tool_calls": [{"id": "call_1", "name": "read_file", "arguments": "{\"path\": \"notes.md\"}"}], "role": "assistant"}
{"tool_call_id": "call_1", "text": "Buy milk", "role": "tool"}
{"text": "notes.md says: Buy milk", "tool_calls": [], "role": "assistant"}
```

### 9.4 Optional files written by the user

| File | Purpose |
|---|---|
| `~/.pygig/AGENTS.md` (or `CLAUDE.md`) | personal notes for every project |
| `~/.pygig/skills/<name>/SKILL.md` | personal skills |
| `<project>/AGENTS.md` (or `CLAUDE.md`) | notes for one project |
| `<project>/.pygig/skills/<name>/SKILL.md` | skills for one project |

---
## 10. Extending Pygig

### 10.1 Adding a provider

If the provider accepts the OpenAI chat completions format (most do), add one entry to `PRESETS` in
`ai/presets.py`:

```python
{"id": "example", "label": "Example AI", "format": "openai-chat",
 "base_url": "https://api.example.ai/v1", "needs_key": True,
 "key_env": "EXAMPLE_API_KEY", "key_url": "https://example.ai/keys"},
```

A provider with a different format needs a new translator in `ai/`: a class with `label`,
`send(model, instructions, messages, tools=None, on_text=None)` returning `(AssistantMessage, Usage)`,
and `list_models()`; then one more branch in `main.make_connection`. The loop needs no change.

### 10.2 Adding a built-in tool

1. Write the function in `tools/` (an existing file, or a new one). It returns text; it raises an
   exception when it cannot do the job; it uses `files.safe_path` for any path.
2. Add one dict to `TOOLS` in `tools/registry.py`, with `needs_approval: True` if it changes anything.
3. Add a test in `tests/`.

The test `test_every_tool_in_the_registry_is_complete` checks that every tool has all its fields.

Tools that need extra libraries belong in a plugin instead, so the core installation stays small.

### 10.3 Writing a plugin

A standalone version of this section, for plugin authors who do not need the rest of this guide, is in
`docs/plugin-guide.md`.

A plugin is a separate Python package. Installing it with pip is the whole installation; Pygig finds it
at its next start.

**The contract.** A plugin works if it follows these rules:

1. Its `pyproject.toml` declares an entry point in the group `pygig.plugins`.
2. The module named there has a list `TOOLS`.
3. Each tool has `name`, `description`, `parameters` (JSON Schema) and `function`.
4. `needs_approval` is optional and defaults to `True`; set `False` only for tools that change nothing.
5. Tool names must not clash with built-in tools or other plugins' tools.
6. A function returns text; it raises an exception on failure (the model receives `Error: ...`).
7. Optionally, a `skills` folder next to the module's `__init__.py` holds skills.

A plugin that breaks a rule is reported with a warning (`/plugins` shows why); the rest of Pygig works.

**The example.** `examples/pygig-word-count` is a complete plugin:

```
pygig-word-count\
├── pyproject.toml
├── README.md
└── pygig_word_count\
    ├── __init__.py                  count_words and TOOLS
    └── skills\word-report\SKILL.md  a skill that uses count_words
```

Its `pyproject.toml`:

```toml
[project]
name = "pygig-word-count"
version = "0.1.0"
dependencies = ["pygig-harness>=0.2.0"]

[project.entry-points."pygig.plugins"]
word-count = "pygig_word_count"

[tool.setuptools]
packages = ["pygig_word_count"]

[tool.setuptools.package-data]
pygig_word_count = ["skills/*/SKILL.md"]
```

Its tool reuses Pygig's own `read_file`, so the same folder fence applies and PDF and Word files work:

```python
from pygig.tools.files import read_file

def count_words(path):
    text = read_file(path)
    return f"{path}: {len(text.split())} words, {len(text.splitlines())} lines, {len(text)} characters."

TOOLS = [{"name": "count_words",
          "description": "Count the words, lines and characters of a file in the project folder ...",
          "parameters": {"type": "object",
                         "properties": {"path": {"type": "string", "description": "..."}},
                         "required": ["path"]},
          "function": count_words,
          "needs_approval": False}]     # it only reads
```

**Development.** Keep the plugin in its own folder and install it in editable mode, into the same Python
environment as Pygig:

```powershell
cd "C:\path\to\pygig-word-count"
pip install -e .
pygig
```

`/plugins` and `/tools` confirm it loaded. Code changes take effect at the next start of Pygig. If the
plugin does not appear, it was almost always installed into a different Python environment:
`pip show pygig-harness` and `pip show pygig-word-count` should report the same location.

**Publishing.** A plugin is published as its own project on PyPI (`python -m build`, then
`twine upload dist/*`), or shared on GitHub. Others then install it with `pip install pygig-word-count`,
or `pip install git+https://github.com/<owner>/<repository>`. A plugin runs with the same rights as
Pygig, so users should install only plugins they trust.

### 10.4 Writing a skill

A skill is a folder with a `SKILL.md`, in the open Agent Skills format [4]:

```
---
name: word-report
description: Report how long the documents in the project folder are.
---
1. Use find_files to find the documents: *.md, *.txt, *.pdf and *.docx.
2. Use count_words on each document.
3. Answer with a table of file, words and lines, sorted by words, largest first.
4. End with the total number of words.
```

- `description` is required: the model decides from it when the skill applies.
- `name` defaults to the folder name; it is also the command, `/word-report`.
- Further files (templates, scripts) may sit in the folder; `read_skill` lists them and can read them.

Installing a skill means copying its folder into `<project>/.pygig/skills/` or `~/.pygig/skills/`, or
shipping it inside a plugin. Skills are found when Pygig starts; `/skills` lists them. Skills written for
other agents that use the same format work unchanged.

---

## 11. Testing

```powershell
pip install -e ".[dev]"
pytest
```

All tests run without a key, a network connection to a provider, or a terminal. They replace the outside
world with fakes:

| Technique | Used for |
|---|---|
| A fake model: any object with a `send` method | the loop, `/compact`, print mode |
| A fake HTTP server on `127.0.0.1` | streaming and retries |
| Replacing `http.stream` with prepared events | both translators |
| Replacing `entry_points` with pretend plugins | plugin loading |
| `tmp_path`: an empty folder per test | files, sessions, skills, notes |
| `monkeypatch.setenv("PYGIG_HOME", ...)` | keeping tests away from the real `~/.pygig` |
| `monkeypatch.setattr(http.time, "sleep", ...)` | retries without real waiting |

| File | Tests | Checks |
|---|---|---|
| `test_loop.py` | 14 | one turn; history sent; the 60-message window; a tool round; tool errors returned as text; the step limit; long tool runs keep the task; approval yes, no and absent; Ctrl+C closes open requests; streamed pieces; `/compact`; transcript limits |
| `test_translators.py` | 7 | both formats: messages, tools, merging, streamed text and tool requests, an error inside the stream |
| `test_http.py` | 5 | events in order; retries after 429 and 503; giving up after three 500s; no retry after 401; unreachable server |
| `test_files.py` | 17 | write, read, edit (unique match), list, find, search; the folder fence; PDF and Word; registry completeness; moving a file and a folder to the trash; what the trash refuses |
| `test_command.py` | 4 | a command runs in the project folder; exit codes; denied commands; the time limit |
| `test_session.py` | 4 | save and load; only new messages appended; nothing saved for an empty conversation; `/resume` lists only this folder |
| `test_instructions.py` | 5 | notes files: none, `AGENTS.md`, `CLAUDE.md` fallback, precedence, personal before project |
| `test_plugins.py` | 5 | tools added; approval by default; a broken plugin reported; faulty tools left out; skills folder found |
| `test_skills.py` | 8 | discovery and precedence; missing description; default name; `read_skill` and its fence; `/name` message; skills in the system prompt |
| `test_print_mode.py` | 3 | only the answer on standard output and nothing changed; no model chosen; no question |
| `test_screen.py` | 9 | the logo's size; two pixels to one character; the edit, command, new-file and trash views in approval boxes; inputs that are not JSON; no trailing spaces in answers; showing only the last lines |

Total: 81 tests. The command tests use only `echo`, `exit` and `sleep`, which behave the same in
PowerShell and bash.

---

## 12. Packaging and release

`pyproject.toml` defines the package:

| Part | Value |
|---|---|
| Name on PyPI | `pygig-harness` (the command is `pygig`) |
| Version | `0.2.0` |
| Python | 3.11 or newer |
| Dependencies | `httpx`, `questionary`, `pypdf`, `python-docx`, `rich`, `send2trash` |
| Command | `pygig = "pygig.cli.main:main"` |
| Developer extras | `dev`: `pytest` |
| Licence | Apache-2.0 |

**Development install.** `pip install -e ".[dev]"`: editable, so code changes take effect without
reinstalling.

**Release to PyPI.**

```powershell
python -m build
twine check dist/*
twine upload dist/*
```

A version number can be uploaded only once. A mistake is fixed with a new version (0.2.1), never by
replacing files. A faulty release can be "yanked" (hidden from new installs) but its number stays used.

**Version numbers.** New features raise the middle number (0.2.0 to 0.3.0); fixes raise the last
(0.2.0 to 0.2.1).

---

## 13. Known limits and planned work

| Item | State |
|---|---|
| Sandbox for commands | planned; approved commands run with the user's rights |
| Plugins in a separate, restricted process | planned with the sandbox |
| Keeping the part of an answer already shown after Ctrl+C | planned |
| Automatic compaction | planned; `/compact` is manual, and a tip appears after 60 messages |
| Installing skills with a command (`pygig skill add`) | planned; skills are copied by hand |
| Use as a library by other programs | possible later; `agent` already has no dependency on `cli` |
| MCP servers, sub-agents | not planned yet |

---

## 14. References

1. Robert C. Martin, "The Clean Architecture", 2012.
   https://blog.cleancoder.com/uncle-bob/2012/08/13/the-clean-architecture.html
2. Alistair Cockburn, "Hexagonal Architecture" (ports and adapters), 2005.
   https://alistair.cockburn.us/hexagonal-architecture/
3. AGENTS.md, an open format for guiding coding agents. https://agents.md
4. Agent Skills, an open format for skills. https://agentskills.io
5. Python Packaging User Guide: entry points.
   https://packaging.python.org/en/latest/specifications/entry-points/
6. Server-sent events, WHATWG HTML Living Standard.
   https://html.spec.whatwg.org/multipage/server-sent-events.html

---

## Appendix: Python features used in the code

A short reference for readers who are new to some of these features.

| Feature | Example in Pygig | Meaning |
|---|---|---|
| `@dataclass` | `core/messages.py` | a class whose fields are declared once; `==`, printing and `__init__` are generated |
| `dataclasses.asdict` | `session.save` | a dataclass object as a dict, ready for `json.dumps` |
| Generator (`yield`) | `http.stream` | a function that hands out values one at a time, each as soon as it is ready |
| `with ... as ...:` | `with httpx.stream(...) as response:` | opens a resource and closes it at the end of the block, also after an error |
| `**arguments` | `tool["function"](**arguments)` | calls a function with a dict as named inputs: `{"path": "notes.md"}` becomes `path="notes.md"` |
| `pathlib.Path` | `files.safe_path` | file paths that work on every system; `/` joins parts; `.resolve()` gives the full real path |
| `os.replace` | `credentials.write_keys` | renames a file over another in one step (atomic) |
| Entry points | `plugins.find_plugins` | `importlib.metadata.entry_points(group=...)`: add-ons announced by installed packages |
| `global` | `main.show_text` | lets a function change a variable defined at module level |
| `print(..., file=sys.stderr)` | `main.run_once` | prints to standard error instead of standard output |
| `subprocess.run` | `command.run_command` | runs another program and collects its output, with a time limit |
| `pytest` fixtures | `tmp_path`, `monkeypatch`, `capsys` | an empty folder per test; temporary replacement of functions and settings; captured printed output |

