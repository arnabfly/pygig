"""The chat's terminal screen: the welcome box with the logo, colours, the spinner,
answers formatted as Markdown, and the boxes that show what a tool will change.

Only the interactive chat uses this module. Print mode writes plain text, so its
output can be saved to a file or read by a script. Drawing is done with the rich
library, which also leaves colours and boxes out when the output is not a terminal.

Colours have one meaning each:
    teal (the logo's)   Pygig itself: welcome box, prompt, spinner
    grey (dim)          tool lines and the stats line
    yellow              approval boxes, hints and warnings
    red / green         errors; removed and added lines in a change
    green               finished actions, e.g. "New conversation."
The answer itself keeps the terminal's normal colour, so it is readable on any background.
"""

import difflib
import json
import platform
from importlib.metadata import PackageNotFoundError, version

from rich.console import Console, Group
from rich.live import Live
from rich.markdown import Markdown
from rich.panel import Panel
from rich.segment import Segment
from rich.syntax import Syntax
from rich.table import Table
from rich.text import Text

from pygig.tools import files

TEAL = "#00A99D"         # the logo's colours
ORANGE = "#F6931E"
COLOURS = {"T": TEAL, "O": ORANGE}

MAX_LINES = 40           # most lines of a file or change shown in an approval box

# The logo as pixels: T teal, O orange, . empty. Each character on screen shows two
# pixels, one above the other, using the half-block characters ▀ and ▄.
LOGO = [
    ".....................",
    "..TTTTTTT...TTTTTTT..",
    ".TTTTTTTT...TTTTTTTT.",
    "TTT...............TTT",
    "TT.................TT",
    "TT..OO.........OO..TT",
    "TT..OOOOOOOOOOOOO..TT",
    "TT..OO..TT.TT..OO..TT",
    "TTT....TT...TT....TTT",
    ".TTTTTTTT...TTTTTTTT.",
    "..TTTTT.......TTTTT..",
]

console = Console(highlight=False)   # highlight=False: no automatic colouring of numbers and paths

waiting = None           # the spinner while the model is working, or None
live = None              # the live view of an answer being written, or None
answer = ""              # the text of that answer so far


# --- Welcome box and prompt -------------------------------------------------------------

def pygig_version():
    """The installed version of Pygig, e.g. "0.2.0", or "" if it is not installed as a package."""
    try:
        return version("pygig-harness")
    except PackageNotFoundError:
        return ""


def logo():
    """The logo in block characters, as coloured text."""
    text = Text()
    for y in range(0, len(LOGO), 2):
        top_row = LOGO[y]
        bottom_row = LOGO[y + 1] if y + 1 < len(LOGO) else "." * len(top_row)
        for top, bottom in zip(top_row, bottom_row):
            character, style = block(top, bottom)
            text.append(character, style=style)
        if y + 2 < len(LOGO):
            text.append("\n")
    return text


def block(top, bottom):
    """The character and style showing two pixels: top and bottom are "T", "O" or "."."""
    if top == "." and bottom == ".":
        return " ", None
    if bottom == ".":
        return "▀", COLOURS[top]
    if top == ".":
        return "▄", COLOURS[bottom]
    if top == bottom:
        return "█", COLOURS[top]
    return "▀", f"{COLOURS[top]} on {COLOURS[bottom]}"


def welcome(model_line, folder, details):
    """The box shown when the chat starts.

    model_line: e.g. "OpenAI · gpt-4.1-mini"; details: short lines shown below, dimmed.
    """
    info = Text()
    info.append("Welcome to Pygig\n", style="bold")
    info.append(model_line + "\n", style="dim")
    info.append(folder, style="dim")

    top = Table.grid(padding=(0, 3))
    if console.width >= 70:              # the logo needs room; narrow terminals show the text only
        top.add_column()
        top.add_column(vertical="middle")
        top.add_row(logo(), info)
    else:
        top.add_column()
        top.add_row(info)

    parts = [top, Text("")]
    for line in details:
        parts.append(Text(line, style="dim"))
    title = f"pygig {pygig_version()}".strip()
    console.print(Panel(Group(*parts), title=title, title_align="left",
                        border_style=TEAL, padding=(1, 2), expand=False))
    console.print()


def ask():
    """Read one line from the user after a teal "> " prompt."""
    return console.input(f"[bold {TEAL}]>[/] ")


# --- While the model works: spinner and answer ------------------------------------------

def start_waiting():
    """Show the spinner until the first words of the answer, or the next tool, arrive."""
    global waiting
    if waiting is None and console.is_terminal:
        waiting = console.status(Text("Thinking...", style=TEAL), spinner="dots", spinner_style=TEAL)
        waiting.start()


def stop_waiting():
    """Remove the spinner, if it is shown."""
    global waiting
    if waiting is not None:
        waiting.stop()
        waiting = None


class Lines:
    """Draws a text without the spaces that would pad each line to the full width,
    so copied answers have no trailing spaces. Coloured padding, such as the background
    of a code block, is kept.

    last: show only this many lines from the end, or None for all. While an answer
    is being written, this keeps its newest words on the screen even when it is
    taller than the screen.
    """

    def __init__(self, renderable, last=None):
        self.renderable = renderable
        self.last = last

    def __rich_console__(self, console, options):
        lines = console.render_lines(self.renderable, options, pad=False)
        if self.last is not None:
            lines = lines[-self.last:]
        for line in lines:
            yield from without_trailing_spaces(line)
            yield Segment.line()


def without_trailing_spaces(line):
    """A line of segments with its trailing plain spaces removed."""
    line = list(line)
    while line and line[-1].text.strip() == "" and not has_background(line[-1]):
        line.pop()
    if line and not has_background(line[-1]):
        last = line[-1]
        line[-1] = Segment(last.text.rstrip(" "), last.style, last.control)
    return line


def has_background(segment):
    """True if the segment has a background colour, which must stay visible."""
    return segment.style is not None and segment.style.bgcolor is not None


def show_text(piece):
    """Show a new piece of the answer: the answer so far is redrawn as Markdown."""
    global live, answer
    stop_waiting()
    answer = answer + piece
    if not console.is_terminal:          # e.g. output to a file: plain text, as it arrives
        console.file.write(piece)
        console.file.flush()
        return
    if live is None:
        live = Live(console=console, transient=True, refresh_per_second=12)
        live.start()
    live.update(Lines(Markdown(answer), last=max(console.size.height - 3, 5)))


def end_answer():
    """Finish the answer being shown: remove the live view and print the whole answer once."""
    global live, answer
    stop_waiting()
    if live is not None:
        live.stop()                      # transient: the live view disappears ...
        live = None
        console.print(Lines(Markdown(answer)))   # ... and the full answer is printed in its place
    elif answer and not answer.endswith("\n"):
        console.file.write("\n")
    answer = ""


# --- Lines and messages --------------------------------------------------------------

def show_tool(name, first_line):
    """One grey line for a tool that ran; then the spinner, as the model is called again."""
    end_answer()
    console.print(Text(f"  [{name}] {first_line}", style="dim"))
    start_waiting()


def error(message, hint=""):
    """An error in red, with the hint below it in yellow."""
    end_answer()
    console.print(Text(f"Error: {message}", style="bold red"))
    if hint:
        console.print(Text(f"  {hint}", style="yellow"))


def warning(message):
    console.print(Text(f"Warning: {message}", style="yellow"))


def hint(message):
    console.print(Text(message, style="yellow"))


def done(message):
    console.print(Text(message, style="green"))


def stats(seconds, tokens_in, tokens_out):
    console.print(Text(f"\n[{seconds:.1f} s | {tokens_in} tokens in, {tokens_out} out]\n", style="dim"))


# --- Approval boxes ---------------------------------------------------------------------

def show_request(name, arguments):
    """The yellow box shown before a tool runs that needs approval."""
    end_answer()
    console.print()
    console.print(Panel(request_view(name, arguments), title=f"Pygig wants to run {name}",
                        title_align="left", border_style="yellow", expand=False))


def request_view(name, arguments):
    """What a tool request will do, in a readable form.

    edit_file: the change, removed lines in red and added lines in green.
    move_to_trash: what will be moved, and that it can be restored.
    write_file: the new content, with syntax colours and line numbers.
    run_command: the command exactly as it will run.
    Any other tool: its inputs.
    """
    try:
        inputs = json.loads(arguments)
    except ValueError:
        return Text(arguments)
    if not isinstance(inputs, dict):
        return Text(arguments)
    if name == "edit_file":
        return edit_view(inputs)
    if name == "write_file":
        return write_view(inputs)
    if name == "move_to_trash":
        return trash_view(inputs)
    if name == "run_command":
        shell = "powershell" if platform.system() == "Windows" else "bash"
        return Syntax(str(inputs.get("command", "")), shell, theme="ansi_dark",
                      background_color="default", word_wrap=True)
    return Text(cut(json.dumps(inputs, indent=2, ensure_ascii=False)))


def edit_view(inputs):
    """The path, then the change line by line: "- " removed (red), "+ " added (green)."""
    old_lines = str(inputs.get("old_text", "")).splitlines()
    new_lines = str(inputs.get("new_text", "")).splitlines()
    text = Text(str(inputs.get("path", "")) + "\n", style="bold")
    shown = 0
    for line in difflib.ndiff(old_lines, new_lines):
        if line.startswith("? "):        # ndiff's hint lines, not part of the text
            continue
        if shown == MAX_LINES:
            text.append("...\n", style="dim")
            break
        if line.startswith("- "):
            text.append(line + "\n", style="red")
        elif line.startswith("+ "):
            text.append(line + "\n", style="green")
        else:
            text.append(line + "\n", style="dim")
        shown = shown + 1
    text.rstrip()
    return text


def trash_view(inputs):
    """The path, what it is (a file and its size, or a folder and its number of files),
    and where it goes."""
    path = str(inputs.get("path", ""))
    text = Text(path + "\n", style="bold")
    try:
        text.append(files.trash_summary(path) + "\n", style="red")
    except (OSError, ValueError) as err:            # missing or outside: the tool will report it
        text.append(f"{err}\n", style="dim")
    text.append(f"Goes to the {files.trash_name()}, where it can be restored.", style="dim")
    return text


def write_view(inputs):
    """The path, then the first lines of the new content with syntax colours."""
    path = str(inputs.get("path", ""))
    content = str(inputs.get("content", ""))
    lines = content.splitlines()
    shown = "\n".join(lines[:MAX_LINES])
    parts = [Text(path, style="bold"),
             Syntax(shown, Syntax.guess_lexer(path, shown), theme="ansi_dark",
                    background_color="default", line_numbers=True, word_wrap=True)]
    if len(lines) > MAX_LINES:
        parts.append(Text(f"... {len(lines) - MAX_LINES} more lines", style="dim"))
    return Group(*parts)


def cut(text, limit=2000):
    """text, cut to limit characters."""
    if len(text) > limit:
        return text[:limit] + " ..."
    return text
