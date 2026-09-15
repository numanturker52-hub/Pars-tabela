from unittest.mock import MagicMock, patch

import pytest
from agent.brain import (
    Brain,
    _model_matches,
    ollama_available,
    ollama_models,
    ollama_status_report,
    ollama_version,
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

    def test_with_nested_args(self, cfg):
        brain = Brain(cfg)
        r = brain._parse_tool_call('{"tool":"read_file","args":{"path":"a.txt"}}')
        assert r == ("read_file", {"path": "a.txt"})

    def test_invalid_returns_none(self, cfg):
        brain = Brain(cfg)
        assert brain._parse_tool_call("sadece metin") is None

    def test_broken_json_returns_none(self, cfg):
        brain = Brain(cfg)
        assert brain._parse_tool_call('{"tool":"list_dir"') is None


class TestOllamaAvailable:
    @patch("agent.brain.requests.get")
    def test_available(self, mock_get):
        mock_get.return_value.status_code = 200
        assert ollama_available("http://127.0.0.1:11434") is True

    @patch("agent.brain.requests.get")
    def test_unavailable(self, mock_get):
        mock_get.side_effect = ConnectionError()
        assert ollama_available("http://127.0.0.1:11434") is False


class TestOllamaHelpers:
    @patch("agent.brain.requests.get")
    def test_models(self, mock_get):
        mock_get.return_value.raise_for_status = MagicMock()
        mock_get.return_value.json.return_value = {"models": [{"name": "a:1"}, {"name": "b"}]}
        assert ollama_models("http://x") == ["a:1", "b"]

    @patch("agent.brain.requests.get")
    def test_models_error(self, mock_get):
        mock_get.side_effect = ConnectionError()
        assert ollama_models("http://x") == []

    @patch("agent.brain.requests.get")
    def test_version(self, mock_get):
        mock_get.return_value.status_code = 200
        mock_get.return_value.json.return_value = {"version": "0.9"}
        assert ollama_version("http://x") == "0.9"

    @patch("agent.brain.requests.get")
    def test_version_error(self, mock_get):
        mock_get.side_effect = ConnectionError()
        assert ollama_version("http://x") == "?"


class TestOllamaStatusReport:
    @patch("agent.brain.ollama_models", return_value=["llama3.2:3b"])
    @patch("agent.brain.ollama_version", return_value="0.1")
    @patch("agent.brain.requests.get")
    def test_running_with_models(self, mock_get, _ver, _models):
        mock_get.return_value.raise_for_status = MagicMock()
        report = ollama_status_report("http://127.0.0.1:11434", "llama3.2:3b")
        assert "CALISIYOR" in report
        assert "Aktif model" in report
        assert "8B+" in report

    @patch("agent.brain.ollama_models", return_value=["other:1"])
    @patch("agent.brain.ollama_version", return_value="0.1")
    @patch("agent.brain.requests.get")
    def test_running_alt_model(self, mock_get, _ver, _models):
        mock_get.return_value.raise_for_status = MagicMock()
        report = ollama_status_report("http://127.0.0.1:11434", "llama3.2:3b")
        assert "kullanilabilir" in report

    @patch("agent.brain.ollama_models", return_value=[])
    @patch("agent.brain.ollama_version", return_value="0.1")
    @patch("agent.brain.requests.get")
    def test_running_no_models(self, mock_get, _ver, _models):
        mock_get.return_value.raise_for_status = MagicMock()
        report = ollama_status_report("http://127.0.0.1:11434", "llama3.2:3b")
        assert "Hic model" in report
        assert "ollama pull" in report

    @patch("agent.brain.requests.get")
    def test_not_running(self, mock_get):
        mock_get.side_effect = ConnectionError()
        report = ollama_status_report("http://127.0.0.1:11434", "x")
        assert "CALISMIYOR" in report


class TestToolPayloadTagging:
    def test_web_content_marked_untrusted(self):
        from agent.brain import _tool_payload_for_llm

        out = _tool_payload_for_llm("web_fetch", {"ok": True, "content": "x"})
        assert "untrusted_web_content" in out

    def test_file_content_marked_untrusted(self):
        from agent.brain import _tool_payload_for_llm

        out = _tool_payload_for_llm("read_file", {"ok": True, "content": "x"})
        assert "untrusted_content" in out

    def test_neutral_tool_not_marked(self):
        from agent.brain import _tool_payload_for_llm

        out = _tool_payload_for_llm("system_info", {"ok": True})
        assert "untrusted" not in out


class TestBrainChatWithTools:
    @patch("agent.brain.ollama_available", return_value=False)
    def test_raises_when_offline(self, _avail, cfg):
        brain = Brain(cfg)
        with pytest.raises(RuntimeError, match="calismiyor"):
            brain.chat_with_tools("selam", "", lambda n, a: {"ok": True})

    @patch("agent.brain.ollama_available", return_value=True)
    @patch("agent.brain.ollama_models", return_value=[])
    def test_resolve_model_empty(self, _models, _avail, cfg):
        brain = Brain(cfg)
        with pytest.raises(RuntimeError, match="model yok"):
            brain.chat_with_tools("selam", "", lambda n, a: {"ok": True})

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
    def test_tool_call_round(self, mock_chat, _models, _avail, cfg):
        mock_chat.side_effect = [
            {
                "message": {
                    "content": "",
                    "tool_calls": [
                        {
                            "function": {
                                "name": "list_dir",
                                "arguments": '{"path":"."}',
                            }
                        }
                    ],
                }
            },
            {"message": {"content": "Liste tamam", "tool_calls": []}},
        ]
        calls = []

        def tool_fn(name, args):
            calls.append((name, args))
            return {"ok": True, "items": []}

        brain = Brain(cfg)
        result = brain.chat_with_tools("listele", "", tool_fn)
        assert calls[0][0] == "list_dir"
        assert "Liste" in result

    @patch("agent.brain.ollama_available", return_value=True)
    @patch("agent.brain.ollama_models", return_value=["llama3.2:3b"])
    @patch.object(Brain, "_generate_api")
    @patch.object(Brain, "_chat_api", return_value=None)
    def test_generate_fallback_tool(self, _chat, mock_gen, _models, _avail, cfg):
        calls = []

        def tool_fn(name, args):
            calls.append(name)
            return {"ok": True}

        # parser ic ice {} desteklemez; args'siz tool JSON kullan
        mock_gen.side_effect = [
            '{"tool":"system_info"}',
            "Sistem bilgisi alindi.",
        ]
        brain = Brain(cfg)
        brain.max_rounds = 3
        result = brain.chat_with_tools("sistem", "", tool_fn)
        assert "system_info" in calls
        assert "Sistem" in result

    @patch("agent.brain.ollama_available", return_value=True)
    @patch("agent.brain.ollama_models", return_value=["llama3.2:3b"])
    @patch.object(Brain, "_generate_api", return_value="Sadece metin cevap")
    @patch.object(Brain, "_chat_api", return_value=None)
    def test_generate_fallback_text(self, _chat, _gen, _models, _avail, cfg):
        brain = Brain(cfg)
        result = brain.chat_with_tools("selam", "", lambda n, a: {"ok": True})
        assert "Sadece metin" in result

    @patch("agent.brain.ollama_available", return_value=True)
    @patch("agent.brain.ollama_models", return_value=["llama3.2:3b"])
    @patch.object(Brain, "_chat_api")
    def test_max_rounds(self, mock_chat, _models, _avail, cfg):
        mock_chat.return_value = {
            "message": {
                "content": "",
                "tool_calls": [{"function": {"name": "list_dir", "arguments": "{}"}}],
            }
        }
        brain = Brain(cfg)
        brain.max_rounds = 2
        result = brain.chat_with_tools("x", "", lambda n, a: {"ok": True})
        assert "Maksimum" in result

    @patch("agent.brain.ollama_available", return_value=True)
    @patch("agent.brain.ollama_models", return_value=["llama3.2:3b"])
    @patch.object(Brain, "_chat_api")
    def test_loop_detection_breaks(self, mock_chat, _models, _avail, cfg):
        mock_chat.return_value = {
            "message": {
                "content": "",
                "tool_calls": [{"function": {"name": "list_dir", "arguments": '{"path":"."}'}}],
            }
        }
        calls = []
        brain = Brain(cfg)
        brain.max_rounds = 10
        result = brain.chat_with_tools("x", "", lambda n, a: calls.append(n) or {"ok": True})
        assert "dongu" in result.lower()
        assert len(calls) == 2  # 3. tekrar calistirilmadan kirilir

    @patch("agent.brain.ollama_models", return_value=["llama3.2:3b"])
    def test_model_resolution_cached(self, mock_models, cfg):
        brain = Brain(cfg)
        assert brain._resolve_model() == "llama3.2:3b"
        assert brain._resolve_model() == "llama3.2:3b"
        mock_models.assert_called_once()

    @patch("agent.brain.requests.post")
    def test_chat_api_404_returns_none(self, mock_post, cfg):
        mock_post.return_value.status_code = 404
        brain = Brain(cfg)
        assert brain._chat_api({"model": "x"}) is None

    @patch("agent.brain.requests.post")
    def test_generate_api(self, mock_post, cfg):
        mock_post.return_value.raise_for_status = MagicMock()
        mock_post.return_value.json.return_value = {"response": " kod "}
        brain = Brain(cfg)
        assert brain._generate_api("p", "m") == "kod"
