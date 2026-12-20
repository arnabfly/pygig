# test_files.py - checks the file tools in tools/files.py.
#
# tmp_path is given by pytest: a new, empty folder for each test, deleted afterwards.
# It stands in for the project folder, so no real file is touched.

import pytest

from pygig.tools import files


def use_folder(folder):
    """Make the file tools work in this folder."""
    files.project_folder = folder


def test_write_then_read(tmp_path):
    use_folder(tmp_path)

    assert files.write_file("notes.md", "Buy milk") == "Wrote 8 characters to notes.md."
    assert files.read_file("notes.md") == "Buy milk"


def test_write_creates_missing_folders(tmp_path):
    use_folder(tmp_path)

    files.write_file("plans/demo/notes.md", "Buy milk")

    assert (tmp_path / "plans" / "demo" / "notes.md").read_text() == "Buy milk"


def test_edit_replaces_text_that_appears_once(tmp_path):
    use_folder(tmp_path)
    files.write_file("notes.md", "Buy milk")

    assert files.edit_file("notes.md", "milk", "bread") == "Edited notes.md."
    assert files.read_file("notes.md") == "Buy bread"


def test_edit_refuses_text_that_is_missing_or_appears_twice(tmp_path):
    use_folder(tmp_path)
    files.write_file("notes.md", "Buy milk. Buy milk.")

    with pytest.raises(ValueError, match="was not found"):
        files.edit_file("notes.md", "bread", "eggs")
    with pytest.raises(ValueError, match="appears 2 times"):
        files.edit_file("notes.md", "Buy milk", "Buy eggs")


def test_list_files(tmp_path):
    use_folder(tmp_path)
    files.write_file("notes.md", "Buy milk")
    files.write_file("plans/demo.md", "Demo")

    assert files.list_files(".") == "notes.md\nplans/"
    assert files.list_files("plans") == "demo.md"


def test_paths_outside_the_project_folder_are_refused(tmp_path):
    use_folder(tmp_path / "project")
    (tmp_path / "project").mkdir()
    (tmp_path / "secret.txt").write_text("password")      # a file next to the project folder

    with pytest.raises(ValueError, match="outside the project folder"):
        files.read_file("../secret.txt")
    with pytest.raises(ValueError, match="outside the project folder"):
        files.write_file(str(tmp_path / "secret.txt"), "changed")   # a full path elsewhere


def test_read_missing_file(tmp_path):
    use_folder(tmp_path)

    with pytest.raises(FileNotFoundError, match="missing.md does not exist"):
        files.read_file("missing.md")


# --- find_files and search_files ------------------------------------------------
# The example project: notes.md, policies/leave.md, policies/travel.md, reports/q3.pdf,
# and a .git folder that must never be searched.

def make_project(tmp_path):
    use_folder(tmp_path)
    files.write_file("notes.md", "Buy milk")
    files.write_file("policies/leave.md", "Leave rules\nApply for leave two weeks in advance.")
    files.write_file("policies/travel.md", "Travel rules\nBook trains, not flights.")
    files.write_file("reports/q3.pdf", "not really a PDF")
    files.write_file(".git/config", "leave this alone")


def test_find_files_by_name_in_all_subfolders(tmp_path):
    make_project(tmp_path)

    assert files.find_files("*.md") == "notes.md\npolicies/leave.md\npolicies/travel.md"
    assert files.find_files("*.pdf") == "reports/q3.pdf"
    assert files.find_files("policies/*") == "policies/leave.md\npolicies/travel.md"
    assert files.find_files("*.xlsx") == "No files match *.xlsx."


def test_search_files_finds_lines_with_the_text(tmp_path):
    make_project(tmp_path)

    result = files.search_files("LEAVE")                 # capital letters do not matter

    assert result == ("policies/leave.md:1: Leave rules\n"
                      "policies/leave.md:2: Apply for leave two weeks in advance.")
    assert ".git" not in result                          # .git is skipped
    assert files.search_files("holiday") == "No lines contain holiday."


def test_search_files_skips_pdf_files(tmp_path):
    make_project(tmp_path)

    assert files.search_files("really") == "No lines contain really."


def test_every_tool_in_the_registry_is_complete():
    """Each tool has all five fields, and no two tools share a name."""
    from pygig.tools.registry import TOOLS

    names = []
    for tool in TOOLS:
        assert set(tool) == {"name", "description", "parameters", "function", "needs_approval"}
        names.append(tool["name"])
    assert len(names) == len(set(names))


# --- PDF and Word -------------------------------------------------------------
# tests/fixtures/leave.pdf has 2 pages: "Leave rules" and "Apply two weeks in advance."
# tests/fixtures/travel.docx has 2 paragraphs and a table (Trip | Budget, Oslo | 500 SEK).

import shutil
from pathlib import Path

FIXTURES = Path(__file__).parent / "fixtures"


def test_read_a_pdf(tmp_path):
    use_folder(tmp_path)
    shutil.copy(FIXTURES / "leave.pdf", tmp_path / "leave.pdf")

    assert files.read_file("leave.pdf") == ("--- page 1 ---\nLeave rules\n"
                                            "--- page 2 ---\nApply two weeks in advance.")


def test_read_a_word_file(tmp_path):
    use_folder(tmp_path)
    shutil.copy(FIXTURES / "travel.docx", tmp_path / "travel.docx")

    assert files.read_file("travel.docx") == ("Travel rules\nBook trains, not flights.\n\n"
                                              "Trip | Budget\nOslo | 500 SEK")


def test_an_old_word_file_gets_a_clear_message(tmp_path):
    use_folder(tmp_path)
    (tmp_path / "old.doc").write_bytes(b"old format")

    with pytest.raises(ValueError, match="Save it as .docx"):
        files.read_file("old.doc")


# --- move_to_trash ---------------------------------------------------------------
# send2trash is replaced by a function that only records the path, so no real
# Recycle Bin is touched by the tests.

def record_trash(monkeypatch):
    moved = []
    monkeypatch.setattr(files, "send2trash", moved.append)
    return moved


def test_a_file_goes_to_the_trash(tmp_path, monkeypatch):
    files.project_folder = tmp_path
    moved = record_trash(monkeypatch)
    (tmp_path / "notes.md").write_text("Buy milk")

    result = files.move_to_trash("notes.md")

    assert moved == [str((tmp_path / "notes.md").resolve())]
    assert result.startswith("Moved notes.md (file, 8 bytes) to the ")


def test_a_folder_reports_how_many_files_it_holds(tmp_path, monkeypatch):
    files.project_folder = tmp_path
    record_trash(monkeypatch)
    (tmp_path / "old" / "inner").mkdir(parents=True)
    (tmp_path / "old" / "a.txt").write_text("a")
    (tmp_path / "old" / "inner" / "b.txt").write_text("b")

    assert files.trash_summary("old") == "folder with 2 files"
    assert "(folder with 2 files)" in files.move_to_trash("old")


def test_the_trash_refuses_what_it_must_not_move(tmp_path, monkeypatch):
    files.project_folder = tmp_path
    moved = record_trash(monkeypatch)

    with pytest.raises(ValueError):
        files.move_to_trash("../outside.txt")        # outside the project folder
    with pytest.raises(ValueError):
        files.move_to_trash(".")                     # the project folder itself
    with pytest.raises(FileNotFoundError):
        files.move_to_trash("missing.txt")
    assert moved == []
