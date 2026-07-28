import subprocess
from unittest.mock import patch

from agent.subprocess_win import _no_window_flags, popen_hidden, run_hidden


def test_no_window_flags_win32():
    with patch("agent.subprocess_win.sys.platform", "win32"):
        with patch.object(subprocess, "CREATE_NO_WINDOW", 0x08000000, create=True):
            assert _no_window_flags() == 0x08000000


def test_no_window_flags_other():
    with patch("agent.subprocess_win.sys.platform", "linux"):
        assert _no_window_flags() == 0


@patch("agent.subprocess_win.subprocess.run")
def test_run_hidden_sets_creationflags_on_win(mock_run):
    mock_run.return_value = type("R", (), {"returncode": 0})()
    with patch("agent.subprocess_win.sys.platform", "win32"):
        with patch("agent.subprocess_win._no_window_flags", return_value=99):
            run_hidden(["echo", "x"], capture_output=True)
    assert mock_run.call_args.kwargs.get("creationflags") == 99


@patch("agent.subprocess_win.subprocess.run")
def test_run_hidden_preserves_explicit_flags(mock_run):
    with patch("agent.subprocess_win.sys.platform", "win32"):
        run_hidden(["echo", "x"], creationflags=1)
    assert mock_run.call_args.kwargs.get("creationflags") == 1


@patch("agent.subprocess_win.subprocess.Popen")
def test_popen_hidden_sets_flags(mock_popen):
    with patch("agent.subprocess_win.sys.platform", "win32"):
        with patch("agent.subprocess_win._no_window_flags", return_value=7):
            popen_hidden(["cmd", "/c", "echo"])
    assert mock_popen.call_args.kwargs.get("creationflags") == 7
