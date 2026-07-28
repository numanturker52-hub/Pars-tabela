from unittest.mock import MagicMock, patch

from agent.ollama_lifecycle import OllamaLifecycle, end_managed, find_ollama_exe


@patch("agent.ollama_lifecycle.ollama_available", return_value=True)
def test_start_skips_if_already_running(_avail):
    lc = OllamaLifecycle({"ollama_url": "http://127.0.0.1:11434"})
    assert lc.start_if_needed() is False
    assert lc.started_by_agent is False


@patch("agent.ollama_lifecycle.ollama_available", side_effect=[False, False, True])
@patch("agent.ollama_lifecycle.find_ollama_exe")
@patch("agent.ollama_lifecycle.popen_hidden")
def test_start_and_stop(mock_popen, mock_find, _avail, tmp_path):
    exe = tmp_path / "ollama.exe"
    exe.write_text("", encoding="utf-8")
    mock_find.return_value = exe
    proc = MagicMock()
    proc.poll.return_value = None
    proc.pid = 12345
    mock_popen.return_value = proc

    lc = OllamaLifecycle({"ollama_url": "http://127.0.0.1:11434"})
    assert lc.start_if_needed(wait_seconds=1) is True
    lc.stop_if_started()
    proc.terminate.assert_called_once()


def test_end_managed_clears_singleton():
    with patch.object(OllamaLifecycle, "stop_if_started") as mock_stop:
        import agent.ollama_lifecycle as mod

        mod._MANAGED = OllamaLifecycle({})
        end_managed()
        mock_stop.assert_called_once()
        assert mod._MANAGED is None


def test_find_ollama_exe_returns_path_or_none():
    result = find_ollama_exe()
    assert result is None or result.is_file()
