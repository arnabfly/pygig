# test_instructions.py - checks that AGENTS.md and CLAUDE.md are read into the system prompt.
#
# tmp_path: a new, empty folder for each test (given by pytest).
# monkeypatch.setenv: sets an environment variable for this test only (given by pytest).
# PYGIG_HOME points the personal folder (normally C:\Users\<name>\.pygig) to an empty test folder.

from pygig.cli.instructions import build_instructions, notes_files


def make_folders(tmp_path, monkeypatch):
    """An empty personal folder and an empty project folder."""
    home = tmp_path / "home"
    project = tmp_path / "project"
    home.mkdir()
    project.mkdir()
    monkeypatch.setenv("PYGIG_HOME", str(home))
    return home, project


def test_no_notes_files(tmp_path, monkeypatch):
    home, project = make_folders(tmp_path, monkeypatch)

    assert notes_files(project) == []
    assert "Notes from" not in build_instructions(project)


def test_agents_md_in_the_project_folder(tmp_path, monkeypatch):
    home, project = make_folders(tmp_path, monkeypatch)
    (project / "AGENTS.md").write_text("Run tests with pytest.")

    text = build_instructions(project)

    assert notes_files(project) == [project / "AGENTS.md"]
    assert "Run tests with pytest." in text


def test_claude_md_is_used_when_there_is_no_agents_md(tmp_path, monkeypatch):
    home, project = make_folders(tmp_path, monkeypatch)
    (project / "CLAUDE.md").write_text("Write in British English.")

    assert "Write in British English." in build_instructions(project)


def test_agents_md_wins_over_claude_md(tmp_path, monkeypatch):
    home, project = make_folders(tmp_path, monkeypatch)
    (project / "AGENTS.md").write_text("From AGENTS.md")
    (project / "CLAUDE.md").write_text("From CLAUDE.md")

    text = build_instructions(project)

    assert "From AGENTS.md" in text
    assert "From CLAUDE.md" not in text


def test_personal_notes_come_before_project_notes(tmp_path, monkeypatch):
    home, project = make_folders(tmp_path, monkeypatch)
    (home / "AGENTS.md").write_text("Personal: answer briefly.")
    (project / "AGENTS.md").write_text("Project: run tests with pytest.")

    text = build_instructions(project)

    assert notes_files(project) == [home / "AGENTS.md", project / "AGENTS.md"]
    assert text.index("Personal:") < text.index("Project:")
