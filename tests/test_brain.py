from unittest.mock import MagicMock, patch

import pytest
from agent.brain import (
    Brain,
    _model_matches,
    ollama_available,
    ollama_status_report,
)


class TestModelMatches:
    def test_exact_match(self):
        assert _model_matches(["llama3.2:3b", "other"], "llama3.2:3b") == "llama3.2:3b"

    def test_base_match(self):
        assert _model_matches(["llama3.2:latest"], "llama3.2:3b") == "llama3.2:latest"

    def test_fallback_first(self):
        assert _model_matches(["a", "b"], "missing") == "a"

    def test_empty(self):
        assert _model_matches([], "x") is None


class TestParseToolCall:
    def test_valid_json(self, cfg):
        brain = Brain(cfg)
        text = '{"tool":"list_dir"}'
        r = brain._parse_tool_call(text)
        assert r == ("list_dir", {})

    def test_invalid_returns_none(self, cfg):
        brain = Brain(cfg)
        assert brain._parse_tool_call("sadece metin") is None


class TestOllamaAvailable:
    @patch("agent.brain.requests.get")
    def test_available(self, mock_get):
        mock_get.return_value.status_code = 200
        assert ollama_available("http://127.0.0.1:11434") is True

    @patch("agent.brain.requests.get")
    def test_unavailable(self, mock_get):
        mock_get.side_effect = ConnectionError()
        assert ollama_available("http://127.0.0.1:11434") is False


class TestOllamaStatusReport:
    @patch("agent.brain.ollama_models", return_value=["llama3.2:3b"])
    @patch("agent.brain.ollama_version", return_value="0.1")
    @patch("agent.brain.requests.get")
    def test_running_with_models(self, mock_get, _ver, _models):
        mock_get.return_value.raise_for_status = MagicMock()
        report = ollama_status_report("http://127.0.0.1:11434", "llama3.2:3b")
        assert "CALISIYOR" in report

    @patch("agent.brain.requests.get")
    def test_not_running(self, mock_get):
        mock_get.side_effect = ConnectionError()
        report = ollama_status_report("http://127.0.0.1:11434", "x")
        assert "CALISMIYOR" in report


class TestBrainChatWithTools:
    @patch("agent.brain.ollama_available", return_value=True)
    @patch("agent.brain.ollama_models", return_value=["llama3.2:3b"])
    @patch.object(Brain, "_chat_api")
    def test_direct_answer(self, mock_chat, _models, _avail, cfg):
        mock_chat.return_value = {
            "message": {"content": "Merhaba, yardimci olabilirim.", "tool_calls": []},
        }
        brain = Brain(cfg)
        result = brain.chat_with_tools("selam", "", lambda n, a: {"ok": True})
        assert "Merhaba" in result

    @patch("agent.brain.ollama_available", return_value=True)
    @patch("agent.brain.ollama_models", return_value=["llama3.2:3b"])
    @patch.object(Brain, "_chat_api")
    def test_tool_call_then_answer(self, mock_chat, _models, _avail, cfg):
        mock_chat.side_effect = [
            {
                "message": {
                    "content": "",
                    "tool_calls": [
                        {
                            "function": {
                                "name": "list_dir",
                                "arguments": '{"path":"."}',
                            },
                        }
                    ],
                },
            },
            {
                "message": {"content": "Listeledim.", "tool_calls": []},
            },
        ]
        brain = Brain(cfg)
        calls = []

        def executor(name, args):
            calls.append((name, args))
            return {"ok": True, "items": []}

        result = brain.chat_with_tools("listele", "", executor)
        assert calls
        assert calls[0][0] == "list_dir"
        assert "Listeledim" in result

    @patch("agent.brain.ollama_available", return_value=False)
    def test_raises_when_ollama_down(self, _avail, cfg):
        brain = Brain(cfg)
        with pytest.raises(RuntimeError, match="Ollama"):
            brain.chat_with_tools("x", "", lambda n, a: {})
