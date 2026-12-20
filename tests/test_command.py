# test_command.py - checks the run_command tool (tools/command.py).
# The commands used here (echo, exit, sleep) work the same in PowerShell and in bash.

import pytest

from pygig.tools import command, files


def test_a_command_runs_in_the_project_folder(tmp_path):
    files.project_folder = tmp_path

    assert command.run_command("echo hello") == "hello"


def test_a_failing_command_is_marked_with_its_exit_code(tmp_path):
    files.project_folder = tmp_path

    assert command.run_command("exit 3").startswith("[exit 3]")


def test_dangerous_commands_are_refused_before_running(tmp_path):
    files.project_folder = tmp_path

    with pytest.raises(ValueError, match='"rm" is not allowed in Pygig. Use the move_to_trash tool'):
        command.run_command("rm -rf notes")
    with pytest.raises(ValueError, match='"shutdown" is not allowed in Pygig. Ask the user'):
        command.run_command("shutdown /s")
    with pytest.raises(ValueError, match='"Remove-Item" is not allowed'):
        command.run_command("echo ok; Remove-Item notes")      # the second part is checked too


def test_a_slow_command_is_stopped(tmp_path, monkeypatch):
    files.project_folder = tmp_path
    monkeypatch.setattr(command, "TIMEOUT", 1)                 # 1 second instead of 60, for this test

    assert command.run_command("sleep 5").startswith("[stopped after 1 s]")
