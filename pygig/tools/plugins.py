"""Plugins: separately installed packages that add tools and skills to Pygig.

A plugin is an ordinary Python package that names itself in its pyproject.toml:

    [project.entry-points."pygig.plugins"]
    word-count = "pygig_word_count"

The module named there (here pygig_word_count) may contain:
    TOOLS     a list of tools, in the same format as pygig.tools.registry.TOOLS
    skills/   a folder of skills next to its __init__.py (see pygig.cli.skills)

"Entry points" are the standard way for Python packages to announce add-ons to
each other, so "pip install <plugin>" is the whole installation: Pygig finds the
plugin at its next start. A plugin's tools need the user's approval unless the
plugin sets "needs_approval": False, because Pygig cannot know what they change.
"""

from importlib.metadata import entry_points
from pathlib import Path

GROUP = "pygig.plugins"
REQUIRED = ["name", "description", "parameters", "function"]   # keys every tool must have


def find_plugins():
    """Load every installed plugin.

    Returns a list with one dict per plugin:
        name            the plugin's name, e.g. "word-count"
        tools           its tools
        skills_folder   Path of its skills folder, or None
        error           "" if it loaded, else what went wrong
    A plugin that fails to load is reported in "error"; it never stops Pygig.
    """
    plugins = []
    for entry in entry_points(group=GROUP):
        plugin = {"name": entry.name, "tools": [], "skills_folder": None, "error": ""}
        try:
            module = entry.load()
            for tool in getattr(module, "TOOLS", []):
                tool = dict(tool)                       # a copy, so the plugin's own list is untouched
                tool.setdefault("needs_approval", True)
                plugin["tools"].append(tool)
            if getattr(module, "__file__", None):
                folder = Path(module.__file__).parent / "skills"
                if folder.is_dir():
                    plugin["skills_folder"] = folder
        except Exception as err:
            plugin["error"] = f"{type(err).__name__}: {err}"
        plugins.append(plugin)
    return plugins


def combine_tools(built_in, plugins):
    """The built-in tools followed by the plugins' tools.

    Returns (tools, warnings). A tool with missing keys, or with a name already in
    use, is left out with a warning, so one faulty plugin cannot break the others.
    """
    tools = list(built_in)
    warnings = []
    for plugin in plugins:
        if plugin["error"]:
            warnings.append(f'Plugin "{plugin["name"]}" did not load: {plugin["error"]}')
            continue
        for tool in plugin["tools"]:
            missing = []
            for key in REQUIRED:
                if key not in tool:
                    missing.append(key)
            if missing:
                warnings.append(f'Plugin "{plugin["name"]}": a tool was left out, '
                                f'it has no {", ".join(missing)}.')
                continue
            if tool["name"] in tool_names(tools):
                warnings.append(f'Plugin "{plugin["name"]}": the tool "{tool["name"]}" was left out, '
                                f'a tool with that name already exists.')
                continue
            tools.append(tool)
    return tools, warnings


def tool_names(tools):
    """The names of a list of tools."""
    names = []
    for tool in tools:
        names.append(tool["name"])
    return names
