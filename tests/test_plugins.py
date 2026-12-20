# test_plugins.py - checks how plugins are found and their tools added (tools/plugins.py).
# No plugin needs to be installed: entry_points is replaced by a function that
# returns pretend entries, each with a load() that gives a pretend plugin module.

import types

from pygig.tools import plugins
from pygig.tools.registry import TOOLS


def count_words(path):
    return "3 words"


COUNT_WORDS = {
    "name": "count_words",
    "description": "Count the words in a file.",
    "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]},
    "function": count_words,
}


class FakeEntry:
    """Stands in for an installed plugin's entry point."""

    def __init__(self, name, module=None, error=None):
        self.name = name
        self.module = module
        self.error = error

    def load(self):
        if self.error:
            raise self.error
        return self.module


def install(monkeypatch, entries):
    """Pretend these plugins are installed."""
    def entry_points(group):
        assert group == "pygig.plugins"
        return entries

    monkeypatch.setattr(plugins, "entry_points", entry_points)


def fake_module(tools, folder=None):
    """A pretend plugin module with these tools; folder: where its __init__.py would be."""
    module = types.SimpleNamespace(TOOLS=tools)
    if folder is not None:
        module.__file__ = str(folder / "__init__.py")
    return module


def test_a_plugin_adds_its_tools(monkeypatch):
    install(monkeypatch, [FakeEntry("word-count", fake_module([COUNT_WORDS]))])

    found = plugins.find_plugins()
    tools, warnings = plugins.combine_tools(TOOLS, found)

    assert found[0]["name"] == "word-count"
    assert plugins.tool_names(tools)[-1] == "count_words"
    assert len(tools) == len(TOOLS) + 1
    assert warnings == []


def test_plugin_tools_ask_first_unless_they_say_otherwise(monkeypatch):
    install(monkeypatch, [FakeEntry("word-count", fake_module([COUNT_WORDS]))])

    tool = plugins.find_plugins()[0]["tools"][0]

    assert tool["needs_approval"] is True
    assert "needs_approval" not in COUNT_WORDS        # the plugin's own dict is unchanged


def test_a_broken_plugin_is_reported_not_fatal(monkeypatch):
    install(monkeypatch, [FakeEntry("broken", error=ImportError("No module named 'chromadb'")),
                          FakeEntry("word-count", fake_module([COUNT_WORDS]))])

    tools, warnings = plugins.combine_tools(TOOLS, plugins.find_plugins())

    assert "count_words" in plugins.tool_names(tools)          # the other plugin still works
    assert warnings == ['Plugin "broken" did not load: ImportError: No module named \'chromadb\'']


def test_faulty_tools_are_left_out(monkeypatch):
    same_name = dict(COUNT_WORDS, name="read_file")            # clashes with a built-in tool
    no_function = {"name": "half_done", "description": "x", "parameters": {}}
    install(monkeypatch, [FakeEntry("odd", fake_module([same_name, no_function]))])

    tools, warnings = plugins.combine_tools(TOOLS, plugins.find_plugins())

    assert len(tools) == len(TOOLS)
    assert len(warnings) == 2
    assert "already exists" in warnings[0]
    assert "has no function" in warnings[1]


def test_a_plugin_skills_folder_is_found(monkeypatch, tmp_path):
    (tmp_path / "skills").mkdir()
    install(monkeypatch, [FakeEntry("word-count", fake_module([COUNT_WORDS], tmp_path))])

    assert plugins.find_plugins()[0]["skills_folder"] == tmp_path / "skills"
