# test_print_mode.py - checks print mode, "pygig -p question" (cli/main.py).
# The saved model is replaced by a scripted model, so no key or internet is needed.
# capsys: collects what was printed, standard output and standard error apart (given by pytest).

import sys

import pytest

from pygig.cli import main
from pygig.core.messages import AssistantMessage, ToolCall, Usage


class ScriptedModel:
    """Asks to write notes.md, then answers in two streamed pieces."""

    label = "Fake"

    def __init__(self):
        self.calls = 0

    def send(self, model, instructions, messages, tools=None, on_text=None):
        self.calls = self.calls + 1
        if self.calls == 1:
            request = ToolCall(id="call_1", name="write_file",
                               arguments='{"path": "notes.md", "content": "Buy milk"}')
            return AssistantMessage(text="", tool_calls=[request]), Usage(input_tokens=20, output_tokens=3)
        on_text("I could not ")
        on_text("write the file.")
        return AssistantMessage(text="I could not write the file.", tool_calls=[]), Usage(input_tokens=30, output_tokens=6)


def run_pygig(monkeypatch, tmp_path, args, model):
    """Run "pygig <args>" in an empty project folder with this model as the saved one."""
    monkeypatch.setenv("PYGIG_HOME", str(tmp_path / "home"))
    monkeypatch.chdir(tmp_path)

    def connect(agent):
        if model is None:
            return "No model chosen yet."
        agent.provider = model
        agent.model = "fake-model"
        return ""

    monkeypatch.setattr(main, "connect_saved_model", connect)
    monkeypatch.setattr(sys, "argv", ["pygig"] + args)
    main.main()


def test_only_the_answer_goes_to_standard_output(monkeypatch, tmp_path, capsys):
    run_pygig(monkeypatch, tmp_path, ["-p", "Write notes.md"], ScriptedModel())
    printed = capsys.readouterr()

    assert printed.out == "I could not write the file.\n"
    assert "print mode cannot ask for approval, so these tools were not run: write_file." in printed.err
    assert not (tmp_path / "notes.md").exists()          # nothing was changed


def test_print_mode_needs_a_chosen_model(monkeypatch, tmp_path, capsys):
    with pytest.raises(SystemExit) as stop:
        run_pygig(monkeypatch, tmp_path, ["-p", "Hello"], None)

    assert stop.value.code == 1
    assert "Run pygig and type /model first." in capsys.readouterr().err


def test_print_mode_needs_a_question(monkeypatch, tmp_path, capsys):
    with pytest.raises(SystemExit):
        run_pygig(monkeypatch, tmp_path, ["-p"], None)

    assert 'Usage: pygig -p "question"' in capsys.readouterr().err
