# test_skills.py - checks how skills are found, listed and read (cli/skills.py).
# tmp_path: a new, empty folder for each test (given by pytest).
# PYGIG_HOME points the personal folder (normally ~/.pygig) to an empty test folder.

import pytest

from pygig.cli import skills
from pygig.cli.instructions import build_instructions

WORD_REPORT = """---
name: word-report
description: Report how long the documents in the project folder are.
---
1. Use find_files to find the documents.
2. Use count_words on each one.
"""


def make_skill(place, folder_name, text):
    """Write a SKILL.md into place/folder_name."""
    folder = place / folder_name
    folder.mkdir(parents=True)
    (folder / "SKILL.md").write_text(text, encoding="utf-8")
    return folder


def project_and_home(tmp_path, monkeypatch):
    """An empty project folder and an empty personal folder."""
    project = tmp_path / "project"
    home = tmp_path / "home"
    project.mkdir()
    home.mkdir()
    monkeypatch.setenv("PYGIG_HOME", str(home))
    return project, home


def test_a_project_skill_is_found(tmp_path, monkeypatch):
    project, home = project_and_home(tmp_path, monkeypatch)
    make_skill(project / ".pygig" / "skills", "word-report", WORD_REPORT)

    found, warnings = skills.find_skills(skills.skill_places(project, []))

    assert len(found) == 1
    assert found[0]["name"] == "word-report"
    assert found[0]["description"] == "Report how long the documents in the project folder are."
    assert warnings == []


def test_the_project_skill_wins_over_a_personal_one_with_the_same_name(tmp_path, monkeypatch):
    project, home = project_and_home(tmp_path, monkeypatch)
    mine = make_skill(project / ".pygig" / "skills", "word-report", WORD_REPORT)
    make_skill(home / "skills", "word-report", WORD_REPORT)

    found, warnings = skills.find_skills(skills.skill_places(project, []))

    assert len(found) == 1
    assert found[0]["folder"] == mine


def test_a_skill_without_a_description_is_left_out(tmp_path, monkeypatch):
    project, home = project_and_home(tmp_path, monkeypatch)
    make_skill(home / "skills", "vague", "---\nname: vague\n---\nDo things.")

    found, warnings = skills.find_skills(skills.skill_places(project, []))

    assert found == []
    assert "no description" in warnings[0]


def test_the_name_defaults_to_the_folder_name(tmp_path, monkeypatch):
    project, home = project_and_home(tmp_path, monkeypatch)
    make_skill(home / "skills", "tidy-up", "---\ndescription: Tidy the project folder.\n---\nSteps.")

    found, warnings = skills.find_skills(skills.skill_places(project, []))

    assert found[0]["name"] == "tidy-up"


def test_read_skill_gives_the_instructions_and_lists_other_files(tmp_path, monkeypatch):
    project, home = project_and_home(tmp_path, monkeypatch)
    folder = make_skill(home / "skills", "word-report", WORD_REPORT)
    (folder / "table.md").write_text("| file | words |")
    found, warnings = skills.find_skills(skills.skill_places(project, []))
    monkeypatch.setattr(skills, "loaded", found)          # as Pygig does at start

    text = skills.read_skill("word-report")

    assert text.startswith("---\nname: word-report")
    assert text.endswith("table.md")
    assert skills.read_skill("word-report", "table.md") == "| file | words |"


def test_read_skill_stays_inside_the_skill_folder(tmp_path, monkeypatch):
    project, home = project_and_home(tmp_path, monkeypatch)
    make_skill(home / "skills", "word-report", WORD_REPORT)
    (home / "credentials.json").write_text("{}")
    found, warnings = skills.find_skills(skills.skill_places(project, []))
    monkeypatch.setattr(skills, "loaded", found)

    with pytest.raises(ValueError):
        skills.read_skill("word-report", "../../credentials.json")
    with pytest.raises(ValueError):
        skills.read_skill("no-such-skill")


def test_starting_a_skill_by_name(tmp_path, monkeypatch):
    project, home = project_and_home(tmp_path, monkeypatch)
    make_skill(home / "skills", "word-report", WORD_REPORT)
    found, warnings = skills.find_skills(skills.skill_places(project, []))

    message = skills.skill_request(found[0], "only the PDF files")

    assert message.startswith('Use the skill "word-report". Its instructions:\n\n1. Use find_files')
    assert message.endswith("Task: only the PDF files")


def test_the_system_prompt_lists_the_skills(tmp_path, monkeypatch):
    project, home = project_and_home(tmp_path, monkeypatch)
    make_skill(home / "skills", "word-report", WORD_REPORT)
    found, warnings = skills.find_skills(skills.skill_places(project, []))

    prompt = build_instructions(project, found)

    assert "# Skills" in prompt
    assert "- word-report: Report how long the documents in the project folder are." in prompt
    assert "# Skills" not in build_instructions(project)          # no skills, no section
