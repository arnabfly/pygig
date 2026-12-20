"""Command-line entry point, the interactive chat and print mode.

    pygig                   chat in the current folder
    pygig -p "question"     answer one question and exit (print mode, for scripts)
    pygig help              show the commands

Inside the chat, /model chooses the provider, the key (asked for once) and the model.
"""

import getpass
import os
from pathlib import Path
import sys
import time

import questionary

from pygig.agent import session
from pygig.agent.loop import MAX_HISTORY, Agent, close_open_tool_calls
from pygig.ai.anthropic import Anthropic
from pygig.ai.errors import ProviderError
from pygig.ai.openai_chat import OpenAIChat
from pygig.ai.presets import PRESETS, get_preset
from pygig.auth.credentials import get_key, pygig_folder, save_key
from pygig.cli import skills
from pygig.cli.config import read_config, write_config
from pygig.cli.instructions import build_instructions, notes_files
from pygig.tools import files, plugins
from pygig.tools.registry import TOOLS
from pygig.ui import screen

HELP = """pygig: a Python agent harness

Usage:
  pygig                  chat in the current folder
  pygig -p "question"    answer one question and exit (print mode, for scripts)
  pygig help             show this help

Inside a chat, type /model to choose a provider and model, /help for commands.
Print mode uses the model chosen last in the chat. It cannot ask for approval,
so tools that change files or run commands are refused."""

CHAT_HELP = """/model      choose the provider and model (the conversation is kept)
/new        start a new conversation
/resume     continue an earlier conversation in this folder
/compact    replace the conversation with a short summary, to keep long conversations working
/tools      list the tools the model can use
/plugins    list the installed plugins
/skills     list the skills; start one with /<skill name> followed by the task
/help       show this list
/quit       leave Pygig (Ctrl+C works too)
"""


def main():
    """Entry point of the "pygig" command."""
    # Characters the terminal cannot show become "?" instead of stopping Pygig
    # (possible on Windows when the output goes to a file).
    sys.stdout.reconfigure(errors="replace")
    sys.stderr.reconfigure(errors="replace")

    args = sys.argv[1:]                  # [] for plain "pygig"
    try:
        if len(args) == 0:
            chat()
        elif args[0] in ("-p", "--print"):
            question = " ".join(args[1:]).strip()
            if question == "":
                print('Usage: pygig -p "question"', file=sys.stderr)
                sys.exit(1)
            run_once(question)
        elif args[0] in ("help", "--help", "-h"):
            print(HELP)
        else:
            print(f"Unknown command: {args[0]}\n")
            print(HELP)
            sys.exit(1)
    except RuntimeError as err:          # unreadable settings or key file
        print(f"Error: {err}", file=sys.stderr)
        sys.exit(1)


def setup(folder):
    """Prepare a run in this folder: load plugins and skills, and build the agent.

    Returns (agent, plugins found, warnings). The agent has no model yet: see
    connect_saved_model and choose_model.
    """
    files.project_folder = Path(folder)  # confines the file tools to this folder
    found_plugins = plugins.find_plugins()
    tools, warnings = plugins.combine_tools(TOOLS, found_plugins)
    found_skills, skill_warnings = skills.find_skills(skills.skill_places(folder, found_plugins))
    skills.loaded = found_skills
    if found_skills:
        tools.append(skills.READ_SKILL_TOOL)
    agent = Agent(None, "", build_instructions(folder, found_skills), tools)
    return agent, found_plugins, warnings + skill_warnings


def connect_saved_model(agent):
    """Connect the agent to the provider and model chosen last time (config.json).

    Returns "" on success, else a sentence saying what is missing.
    """
    config = read_config()
    if config is None:
        return "No model chosen yet."
    try:
        preset = get_preset(config["provider"])
    except RuntimeError as err:          # unknown provider id in config.json
        return str(err)
    key = find_key(preset)
    if preset["needs_key"] and key == "":
        return f"No API key for {preset['label']} yet."
    agent.provider = make_connection(preset, key)
    agent.model = config["model"]
    return ""


def chat():
    """Run the interactive chat in the current folder until /quit."""
    folder = os.getcwd()
    agent, found_plugins, warnings = setup(folder)
    conversation = session.Session(folder)
    problem = connect_saved_model(agent)

    if agent.provider is not None:
        model_line = f"{agent.provider.label} · {agent.model}"
    else:
        model_line = "no model chosen"
    details = []
    for path in notes_files(folder):
        details.append(f"Notes read from {path}")
    if found_plugins:
        names = []
        for plugin in found_plugins:
            names.append(plugin["name"])
        details.append(f"Plugins: {', '.join(names)}")
    if skills.loaded:
        details.append(f"Skills: {len(skills.loaded)} (type /skills to list them)")
    details.append("/help for commands · /model to change model · /quit to leave")
    screen.welcome(model_line, folder, details)
    for warning in warnings:
        screen.warning(warning)
    if problem:
        screen.hint(f"{problem} Type /model to choose a provider and model.\n")

    long_hint_shown = False              # the /compact hint is shown once per conversation
    while True:
        try:
            text = screen.ask().strip()
        except (EOFError, KeyboardInterrupt):        # Ctrl+C, or Ctrl+Z then Enter on Windows
            print()
            break
        if text == "":
            continue
        if text in ("/quit", "/exit"):
            break
        if text == "/help":
            print(CHAT_HELP)
            print(f"Every conversation is saved in {session.sessions_folder()}\n")
            continue
        if text == "/model":
            choose_model(agent)
            continue
        if text == "/new":
            agent.history = []
            conversation = session.Session(folder)
            long_hint_shown = False
            screen.done("New conversation.\n")
            continue
        if text == "/resume":
            resumed = choose_session(folder)
            if resumed is not None:
                conversation, agent.history = resumed
                long_hint_shown = False
            continue
        if text == "/tools":
            show_tools(agent, found_plugins)
            continue
        if text == "/plugins":
            show_plugins(found_plugins)
            continue
        if text == "/skills":
            show_skills(folder)
            continue
        if agent.provider is None:
            screen.hint("No model chosen yet. Type /model to choose a provider and model.\n")
            continue
        if text == "/compact":
            if compact_conversation(agent):
                conversation = session.Session(folder)   # a new file; the full one stays for /resume
                conversation.save(agent.history)
                long_hint_shown = False
            continue
        if text.startswith("/"):
            text = start_skill(text)
            if text is None:
                continue

        started = time.time()
        screen.start_waiting()
        try:
            answer, usage = agent.run(text, on_tool=show_tool, approve=approve, on_text=screen.show_text)
        except ProviderError as err:
            conversation.save(agent.history)
            screen.error(str(err), err.hint)
            if err.status == 401:
                screen.hint("  Type /model to enter a new key.")
            print()
            continue
        except KeyboardInterrupt:                    # Ctrl+C during a model call or a tool
            screen.end_answer()
            close_open_tool_calls(agent.history)     # providers reject unanswered tool requests
            conversation.save(agent.history)
            screen.hint("Interrupted.\n")
            continue
        conversation.save(agent.history)
        seconds = time.time() - started

        screen.end_answer()                          # the answer itself was shown as it arrived
        screen.stats(seconds, usage.input_tokens, usage.output_tokens)
        if len(agent.history) > MAX_HISTORY and not long_hint_shown:
            screen.hint(f"Tip: this conversation is long, so the model now sees only its last "
                        f"{MAX_HISTORY} messages. Type /compact to keep its main points.\n")
            long_hint_shown = True


def run_once(question):
    """Print mode: answer one question with the model chosen last, then exit.

    Only the answer goes to standard output, so it can be saved with "> answer.txt";
    tool lines, warnings and errors go to standard error. Tools that need approval
    are refused, since no one is there to approve them.
    """
    folder = os.getcwd()
    agent, found_plugins, warnings = setup(folder)
    for warning in warnings:
        print(f"Warning: {warning}", file=sys.stderr)
    problem = connect_saved_model(agent)
    if problem:
        print(f"Error: {problem} Run pygig and type /model first.", file=sys.stderr)
        sys.exit(1)
    if question.startswith("/"):
        question = start_skill(question)
        if question is None:
            sys.exit(1)

    conversation = session.Session(folder)
    try:
        agent.run(question, on_tool=show_tool_quietly, approve=refuse, on_text=print_piece)
    except ProviderError as err:
        finish_line()
        conversation.save(agent.history)
        print(f"Error: {err}\n  {err.hint}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        finish_line()
        close_open_tool_calls(agent.history)
        conversation.save(agent.history)
        sys.exit(130)                    # the usual exit code after Ctrl+C
    conversation.save(agent.history)
    finish_line()
    if refused:
        print(f"Note: print mode cannot ask for approval, so these tools were not run: "
              f"{', '.join(refused)}.", file=sys.stderr)


# Tools refused in print mode, reported once at the end.
refused = []


def refuse(call):
    """approve() for print mode: tools that need approval are not run."""
    if call.name not in refused:
        refused.append(call.name)
    return False


# --- Showing tool lines; plain output for print mode ---------------------------------

def show_tool(call, result):
    """Chat: one grey line per tool that ran, with the first line of its result."""
    first_line = result.split("\n")[0]
    screen.show_tool(call.name, shorten(first_line, 100))


line_open = False      # print mode: True while the last printed text did not end with a new line


def print_piece(piece):
    """Print mode: print a piece of the answer as plain text as soon as it arrives."""
    global line_open
    print(piece, end="", flush=True)
    line_open = not piece.endswith("\n")


def finish_line():
    """Print mode: finish the current line of the answer, if it is unfinished."""
    global line_open
    if line_open:
        print(flush=True)
        line_open = False


def show_tool_quietly(call, result):
    """Print mode: the tool line goes to standard error, so the answer stays clean."""
    finish_line()
    first_line = result.split("\n")[0]
    print(f"  [{call.name}] {shorten(first_line, 100)}", file=sys.stderr)


# --- Commands ---------------------------------------------------------------------

def compact_conversation(agent):
    """The /compact command. Returns True if the conversation was replaced by a summary."""
    if len(agent.history) == 0:
        print("Nothing to compact yet.\n")
        return False
    screen.start_waiting()
    try:
        usage = agent.compact()
    except ProviderError as err:
        screen.error(str(err), err.hint)
        screen.hint("The conversation is unchanged.\n")
        return False
    except KeyboardInterrupt:
        screen.stop_waiting()
        screen.hint("Cancelled. The conversation is unchanged.\n")
        return False
    screen.stop_waiting()
    print(f"{agent.history[0].text}\n")
    screen.done(f"[Compacted | {usage.input_tokens} tokens in, {usage.output_tokens} out | "
                f"the full conversation is still in /resume]\n")
    return True


def start_skill(text):
    """Turn "/<skill name> task" into the message that starts the skill.

    Returns None, after saying so, if no skill has that name.
    """
    name = text[1:].split(" ", 1)[0]
    task = text[1 + len(name):].strip()
    skill = skills.find(skills.loaded, name)
    if skill is None:
        print(f'Unknown command "/{name}". Type /help for commands, /skills for skills.\n',
              file=sys.stderr)
        return None
    return skills.skill_request(skill, task)


def show_tools(agent, found_plugins):
    """The /tools command: every tool the model can use, and where it comes from."""
    print("Tools the model can use:")
    for tool in agent.tools:
        source = "built-in"
        if tool is skills.READ_SKILL_TOOL:
            source = "skills"
        for plugin in found_plugins:
            if tool in plugin["tools"]:
                source = f"plugin {plugin['name']}"
        asks = ", asks first" if tool.get("needs_approval") else ""
        print(f"  {tool['name']:15} ({source}{asks})")
    print()


def show_plugins(found_plugins):
    """The /plugins command: the installed plugins and their tools."""
    if len(found_plugins) == 0:
        print("No plugins installed. A plugin is a Python package, installed with pip.\n")
        return
    for plugin in found_plugins:
        if plugin["error"]:
            print(f"  {plugin['name']}: did not load ({plugin['error']})")
            continue
        names = plugins.tool_names(plugin["tools"])
        line = f"  {plugin['name']}: tools {', '.join(names) or '(none)'}"
        if plugin["skills_folder"] is not None:
            line = line + ", with skills"
        print(line)
    print()


def show_skills(folder):
    """The /skills command: the skills found when Pygig started."""
    if len(skills.loaded) == 0:
        print("No skills found. A skill is a folder with a SKILL.md file, placed in")
        print(f"  {Path(folder) / '.pygig' / 'skills'}  (this project), or")
        print(f"  {pygig_folder() / 'skills'}  (every project).")
        print("Skills are found when Pygig starts.\n")
        return
    for skill in skills.loaded:
        print(f"  /{skill['name']}: {skill['description']}")
        print(f"      {skill['folder']}")
    print("The model uses a skill when a task matches it; /<name> followed by a task starts one.\n")


# Tools allowed with "Yes, and don't ask again", for the rest of this run.
always_allowed = set()


def approve(call):
    """Ask the user whether a tool that needs approval may run. Returns True to allow."""
    if call.name in always_allowed:
        return True
    screen.show_request(call.name, call.arguments)
    choice = pick("Allow this?", ["Yes", f"Yes, and don't ask again for {call.name}", "No"])
    if choice is None or choice == "No":            # None: cancelled with Ctrl+C
        return False
    if choice != "Yes":
        always_allowed.add(call.name)
    return True


def choose_session(folder):
    """The /resume command: choose an earlier conversation of this folder.

    Returns (Session, messages), or None if there is none or nothing was chosen.
    """
    found = session.list_sessions(folder)
    if len(found) == 0:
        print("No saved conversations in this folder yet.\n")
        return None
    labels = []
    for path, label in found[:20]:                 # the 20 newest
        labels.append(label)
    label = pick("Continue which conversation?", labels)
    if label is None:
        print("Nothing changed.\n")
        return None
    for path, saved_label in found:
        if saved_label == label:
            break
    start, messages = session.load(path)
    count = f"{len(messages)} message" if len(messages) == 1 else f"{len(messages)} messages"
    print(f"Continuing the conversation from {start.get('time', '')} ({count}).\n")
    return session.Session(folder, path, len(messages)), messages


def shorten(text, limit):
    """text, cut to at most limit characters."""
    if len(text) > limit:
        return text[:limit] + "..."
    return text


def choose_model(agent):
    """The /model command: choose a provider, enter its key if needed, choose a model.

    On success the agent switches to the new model, keeping the conversation, and the
    choice is saved in config.json.
    """

    # 1. Provider (the current one is preselected).
    labels = []
    current = None
    for preset in PRESETS:
        labels.append(preset["label"])
        if agent.provider is not None and preset["label"] == agent.provider.label:
            current = preset["label"]
    label = pick("Choose a provider:", labels, current)
    if label is None:
        print("Model unchanged.\n")
        return
    for preset in PRESETS:
        if preset["label"] == label:
            break

    # 2. Key: the saved one, else the environment variable, else ask.
    key = find_key(preset)
    typed = False                        # a newly typed key is saved only once it has worked
    if preset["needs_key"] and key == "":
        key = ask_key(preset)
        if key == "":
            print("No key given. Model unchanged.\n")
            return
        typed = True

    # 3. Model list. Loading it also validates the key; a rejected key is asked for again.
    connection = make_connection(preset, key)
    print("Loading the list of models...")
    names = []
    while True:
        try:
            names = connection.list_models()
            break
        except ProviderError as err:
            print(f"Could not load the list. {err}")
            print(f"  {err.hint}")
            if err.status == 401 and preset["needs_key"]:
                key = ask_key(preset)
                if key == "":
                    print("No key given. Model unchanged.\n")
                    return
                typed = True
                connection = make_connection(preset, key)
                continue
            break                        # other errors: fall back to typing the name

    # 4. Model, from the list or typed.
    if len(names) > 0:
        model = pick("Choose a model:", names, agent.model)
    else:
        model = input("Model name (as written on the provider's website): ").strip()
    if not model:                        # None (cancelled) or ""
        print("Model unchanged.\n")
        return

    # 5. Save the key (credentials.json) and the choice (config.json), then switch.
    if typed:
        save_key(preset["id"], key)
    write_config({"provider": preset["id"], "model": model})
    agent.provider = connection
    agent.model = model
    print(f"Model: {preset['label']} | {model}\n")


def make_connection(preset, key):
    """A connection to the provider, using the translator for its format."""
    if preset["format"] == "anthropic":
        return Anthropic(preset["label"], preset["base_url"], key)
    return OpenAIChat(preset["label"], preset["base_url"], key)


def find_key(preset):
    """The provider's key: the saved one, else its environment variable, else ""."""
    key = get_key(preset["id"])
    if key == "" and preset["key_env"]:
        key = os.environ.get(preset["key_env"], "")
    return key


def ask_key(preset):
    """Ask for the key without echoing it."""
    if preset["key_url"]:
        print(f"A key for {preset['label']} can be created at {preset['key_url']}")
    return getpass.getpass("API key (hidden): ").strip()


# Lists drawn in the logo's teal.
PICK_STYLE = questionary.Style([("qmark", "fg:#00A99D bold"), ("pointer", "fg:#00A99D bold"),
                                ("highlighted", "fg:#00A99D bold"), ("answer", "fg:#00A99D")])


def pick(title, options, default=None):
    """Arrow-key selection list with type-to-filter. Returns the chosen option, or None if cancelled."""
    if default not in options:
        default = None                   # questionary requires the default to be an option
    return questionary.select(
        title,
        choices=options,
        default=default,
        use_search_filter=True,          # typing narrows the list, e.g. "4.1"
        use_jk_keys=False,               # required by the search filter (j and k must be typeable)
        instruction="(arrow keys to move, type to filter, Enter to choose)",
        style=PICK_STYLE,
    ).ask()


if __name__ == "__main__":
    main()
