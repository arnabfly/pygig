"""Skills: folders of instructions that the model reads when a task needs them.

A skill is a folder holding a SKILL.md file that starts with a short header:

    ---
    name: word-report
    description: Report how long the documents in the project folder are.
    ---
    1. Use find_files to find the documents ...

Only the name and description of each skill go into the system prompt. When a task
matches a description, the model reads the whole SKILL.md with the read_skill tool,
so many skills cost little until one is used. The user can also start a skill by
name: "/word-report" followed by the task.

Skills are looked for in these places; the first skill found with a name is used:
    <project>/.pygig/skills/<name>/SKILL.md    project skills
    ~/.pygig/skills/<name>/SKILL.md            personal skills, for every project
    the skills folder of each plugin
Installing a skill means copying its folder into one of the first two places.
"""

from pathlib import Path

from pygig.auth.credentials import pygig_folder

loaded = []          # the skills of this run, set by pygig.cli.main; used by read_skill
MAX_FILES = 50       # most extra files of a skill listed by read_skill


def skill_places(folder, plugins):
    """The folders that may hold skills, in order of precedence."""
    places = [Path(folder) / ".pygig" / "skills", pygig_folder() / "skills"]
    for plugin in plugins:
        if plugin["skills_folder"] is not None:
            places.append(plugin["skills_folder"])
    return places


def find_skills(places):
    """The skills in these folders.

    Returns (skills, warnings). Each skill is a dict with name, description and
    folder. A SKILL.md without a description is left out with a warning, since the
    model could not know when to use it.
    """
    skills = []
    warnings = []
    for place in places:
        if not place.is_dir():
            continue
        for folder in sorted(place.iterdir()):
            path = folder / "SKILL.md"
            if not path.is_file():
                continue
            header = read_header(path)
            name = header.get("name") or folder.name
            description = header.get("description", "")
            if description == "":
                warnings.append(f"Skill left out, its SKILL.md has no description: {path}")
                continue
            if find(skills, name) is not None:
                continue                             # a skill with this name was found earlier
            skills.append({"name": name, "description": description, "folder": folder})
    return skills, warnings


def read_header(path):
    """The "key: value" lines between the two "---" lines at the top of SKILL.md, as a dict."""
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    header = {}
    if len(lines) == 0 or lines[0].strip() != "---":
        return header
    for line in lines[1:]:
        if line.strip() == "---":
            break
        if ":" in line:
            key, value = line.split(":", 1)
            header[key.strip()] = value.strip().strip('"').strip("'")
    return header


def instructions_of(skill):
    """The text of a skill's SKILL.md after its header."""
    text = (skill["folder"] / "SKILL.md").read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    if len(lines) > 0 and lines[0].strip() == "---":
        for position in range(1, len(lines)):
            if lines[position].strip() == "---":
                return "\n".join(lines[position + 1:]).strip()
    return text.strip()


def find(skills, name):
    """The skill with this name, or None."""
    for skill in skills:
        if skill["name"] == name:
            return skill
    return None


def skill_request(skill, task):
    """The message sent when the user starts a skill by name, e.g. "/word-report all files"."""
    if task == "":
        task = "No task was given with the skill. Ask the user what to do."
    return (f'Use the skill "{skill["name"]}". Its instructions:\n\n'
            f"{instructions_of(skill)}\n\nTask: {task}")


def describe_skills(skills):
    """The part of the system prompt that lists the skills."""
    lines = ["# Skills",
             "Skills hold instructions for particular tasks. When a task matches a skill's",
             "description, call read_skill with the skill's name first, then follow it."]
    for skill in skills:
        lines.append(f"- {skill['name']}: {skill['description']}")
    return "\n".join(lines)


def read_skill(name, file="SKILL.md"):
    """The read_skill tool: the text of a skill's SKILL.md, or of another file in its folder."""
    skill = find(loaded, name)
    if skill is None:
        raise ValueError(f'There is no skill named "{name}".')
    folder = skill["folder"].resolve()
    path = (folder / file).resolve()
    if folder not in path.parents:
        raise ValueError("Only files inside the skill's folder can be read.")
    if not path.is_file():
        raise ValueError(f'"{file}" was not found in the skill "{name}".')
    text = path.read_text(encoding="utf-8", errors="replace")
    if file != "SKILL.md":
        return text

    # Tell the model which other files the skill has (scripts, templates, ...).
    others = []
    for other in sorted(folder.rglob("*")):
        if other.is_file() and other.name != "SKILL.md":
            others.append(other.relative_to(folder).as_posix())
    if others:
        text = text + "\n\nOther files in this skill (read them with read_skill and file=...):\n"
        text = text + "\n".join(others[:MAX_FILES])
    return text


READ_SKILL_TOOL = {
    "name": "read_skill",
    "description": "Read the instructions of a skill (listed in the system prompt under Skills), "
                   "or another file in the skill's folder.",
    "parameters": {
        "type": "object",
        "properties": {
            "name": {"type": "string", "description": "The skill's name"},
            "file": {"type": "string", "description": "File in the skill's folder; "
                                                      "\"SKILL.md\" (the default) for its instructions"},
        },
        "required": ["name"],
    },
    "function": read_skill,
    "needs_approval": False,
}
