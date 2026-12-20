# test_screen.py - checks the chat's screen (ui/screen.py): the logo and the approval boxes.
# The boxes are drawn into a recording console, and the text that would appear is checked.

from rich.console import Console

from pygig.ui import screen


def drawn(renderable):
    """The plain text a renderable shows on an 80-column screen."""
    console = Console(record=True, width=80, color_system=None)
    console.print(renderable)
    return console.export_text()


def test_the_logo_is_six_lines_of_twenty_one_characters():
    lines = drawn(screen.logo()).rstrip("\n").split("\n")

    assert len(lines) == 6                         # 11 rows of pixels, two per line
    assert max(len(line.rstrip()) for line in lines) == 21


def test_two_pixels_become_one_character():
    assert screen.block(".", ".") == (" ", None)
    assert screen.block("T", ".") == ("▀", screen.TEAL)
    assert screen.block(".", "O") == ("▄", screen.ORANGE)
    assert screen.block("T", "T") == ("█", screen.TEAL)
    assert screen.block("O", "T") == ("▀", f"{screen.ORANGE} on {screen.TEAL}")


def test_an_edit_shows_removed_and_added_lines():
    view = screen.request_view("edit_file", '{"path": "notes.md", "old_text": "Buy milk", '
                                            '"new_text": "Buy milk\\nBuy eggs"}')

    assert drawn(view).split("\n")[:3] == ["notes.md", "  Buy milk", "+ Buy eggs"]


def test_a_command_is_shown_exactly():
    view = screen.request_view("run_command", '{"command": "python test_program/bubble_sort.py"}')

    assert "python test_program/bubble_sort.py" in drawn(view)


def test_a_new_file_shows_its_first_lines_and_how_many_more():
    content = "\\n".join(f"line {n}" for n in range(1, 46))
    view = screen.request_view("write_file", '{"path": "notes.txt", "content": "' + content + '"}')
    text = drawn(view)

    assert "line 40" in text and "line 41" not in text
    assert "... 5 more lines" in text


def test_inputs_that_are_not_json_are_shown_as_they_are():
    assert drawn(screen.request_view("edit_file", "not json")).strip() == "not json"


def test_answers_have_no_trailing_spaces():
    from io import StringIO
    from rich.markdown import Markdown
    out = StringIO()
    console = Console(file=out, width=80, color_system=None)

    console.print(screen.Lines(Markdown("I have changed the line in **mergesort.py**.\n\n- one\n- two")))

    lines = out.getvalue().split("\n")
    assert "mergesort.py" in out.getvalue()
    assert all(line == line.rstrip(" ") for line in lines)


def test_only_the_last_lines_can_be_shown():
    from io import StringIO
    out = StringIO()
    console = Console(file=out, width=80, color_system=None)

    console.print(screen.Lines("one\ntwo\nthree", last=2))

    assert out.getvalue() == "two\nthree\n"


def test_moving_to_the_trash_shows_what_goes_and_that_it_can_be_restored(tmp_path):
    from pygig.tools import files
    files.project_folder = tmp_path
    (tmp_path / "old").mkdir()
    (tmp_path / "old" / "a.txt").write_text("a")

    text = drawn(screen.request_view("move_to_trash", '{"path": "old"}'))

    assert "folder with 1 file" in text
    assert "can be restored" in text
