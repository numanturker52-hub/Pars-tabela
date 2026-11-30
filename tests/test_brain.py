from unittest.mock import MagicMock, patch

import pytest
from agent.brain import (
    LANG_REMINDER,
    TOOL_PROMPT,
    Brain,
    _model_matches,
    _system_prompt,
    model_identity_reply,
    ollama_available,
    ollama_models,
    ollama_status_report,
    ollama_version,
)


class TestTurkishLanguageLock:
    def test_system_prompt_requires_turkish(self):
        prompt = _system_prompt("llama3.2:3b")
        assert "YANIT DILI" in prompt
        assert "Ingilizce cumle kurma" in prompt
        assert "MUTLAKA Turkce" in prompt
        assert "llama3.2:3b" in prompt
        assert "Adin 'tr' degil" in prompt

    def test_tool_prompt_requires_turkish_text(self):
        assert "yalnizca Turkce" in TOOL_PROMPT

    def test_lang_reminder_not_duplicated(self, cfg):
        brain = Brain(cfg)
        messages: list[dict] = []
        brain._append_lang_reminder(messages)
        brain._append_lang_reminder(messages)
        assert messages == [{"role": "system", "content": LANG_REMINDER}]

    @patch("agent.brain.ollama_available", return_value=True)
    @patch("agent.brain.ollama_models", return_value=["llama3.2:3b", "qwen2.5:7b"])
    def test_model_identity_reply_turkish(self, _models, _avail):
        text = model_identity_reply("http://x", "llama3.2:3b", "llama3.2-vision")
        assert "Kullandigim dil modeli: llama3.2:3b" in text
        assert "tr" in text
        assert "qwen2.5:7b" in text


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

    def test_screen_text_marked_untrusted(self):
        from agent.brain import _tool_payload_for_llm

        out = _tool_payload_for_llm("screen_read_text", {"ok": True, "text": "tikla buraya"})
        assert "untrusted_content" in out

    def test_neutral_tool_not_marked(self):
        from agent.brain import _tool_payload_for_llm

        out = _tool_payload_for_llm("system_info", {"ok": True})
        assert "untrusted" not in out


class TestDescribeImage:
    def test_missing_file(self, cfg):
        brain = Brain(cfg)
        res = brain.describe_image("yok_boyle_dosya.png")
        assert res["ok"] is False
        assert "bulunamadi" in res["error"]

    @patch("agent.brain.ollama_models", return_value=["llama3.2:3b"])
    def test_no_vision_model(self, _models, cfg, tmp_path):
        img = tmp_path / "a.png"
        img.write_bytes(b"\x89PNG\r\n")
        brain = Brain(cfg)
        brain.vision_model = "llama3.2-vision"
        res = brain.describe_image(str(img))
        assert res["ok"] is False
        assert "Gorsel model yok" in res["error"]

    @patch("agent.brain.ollama_models", return_value=["llama3.2-vision:latest"])
    @patch.object(Brain, "_chat_api")
    def test_describe_success(self, mock_chat, _models, cfg, tmp_path):
        img = tmp_path / "a.png"
        img.write_bytes(b"\x89PNG\r\n")
        mock_chat.return_value = {"message": {"content": "Ekranda bir tarayici var."}}
        brain = Brain(cfg)
        res = brain.describe_image(str(img), prompt="ne var?")
        assert res["ok"] is True
        assert "tarayici" in res["description"]
        assert res["model"] == "llama3.2-vision:latest"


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
        first_payload = mock_chat.call_args_list[0].args[0]
        assert "llama3.2:3b" in first_payload["messages"][0]["content"]

    @patch("agent.brain.ollama_available", return_value=True)
    @patch("agent.brain.ollama_models", return_value=["llama3.2:3b"])
    @patch.object(Brain, "_chat_api")
    def test_rewrites_english_reply(self, mock_chat, _models, _avail, cfg):
        mock_chat.side_effect = [
            {
                "message": {
                    "content": "Sure, I can help you with that.",
                    "tool_calls": [],
                }
            },
            {"message": {"content": "Tabii, buna yardimci olabilirim."}},
        ]
        brain = Brain(cfg)
        result = brain.chat_with_tools("selam", "", lambda n, a: {"ok": True})
        assert "yardimci" in result.lower()
        assert "Sure" not in result
        assert mock_chat.call_count == 2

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
        second_payload = mock_chat.call_args_list[1].args[0]
        contents = [m.get("content") for m in second_payload["messages"]]
        assert LANG_REMINDER in contents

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
        assert LANG_REMINDER in mock_gen.call_args_list[0].args[0]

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
    def test_max_rounds_triggers_final_synthesis(self, mock_chat, _models, _avail, cfg):
        toolcall = {
            "message": {
                "content": "",
                "tool_calls": [{"function": {"name": "list_dir", "arguments": "{}"}}],
            }
        }
        # 2 tur arac cagrisi + adim limiti sonrasi final sentez cagrisi
        mock_chat.side_effect = [
            toolcall,
            toolcall,
            {"message": {"content": "Ozet: klasor listelendi.", "tool_calls": []}},
        ]
        brain = Brain(cfg)
        brain.max_rounds = 2
        result = brain.chat_with_tools("x", "", lambda n, a: {"ok": True})
        assert "Ozet" in result

    @patch("agent.brain.ollama_available", return_value=True)
    @patch("agent.brain.ollama_models", return_value=["llama3.2:3b"])
    @patch.object(Brain, "_chat_api")
    def test_loop_detection_final_synthesis(self, mock_chat, _models, _avail, cfg):
        toolcall = {
            "message": {
                "content": "",
                "tool_calls": [{"function": {"name": "list_dir", "arguments": '{"path":"."}'}}],
            }
        }
        # 3. ayni cagride dongu kirilir, ardindan final sentez cagrisi gelir
        mock_chat.side_effect = [
            toolcall,
            toolcall,
            toolcall,
            {"message": {"content": "Elde edilen sonucla cevap.", "tool_calls": []}},
        ]
        calls = []
        brain = Brain(cfg)
        brain.max_rounds = 10
        result = brain.chat_with_tools("x", "", lambda n, a: calls.append(n) or {"ok": True})
        assert "cevap" in result.lower()
        assert len(calls) == 2  # 3. tekrar calistirilmadan kirilir

    @patch("agent.brain.ollama_available", return_value=True)
    @patch("agent.brain.ollama_models", return_value=["llama3.2:3b"])
    @patch.object(Brain, "_chat_api")
    def test_self_correction_then_success(self, mock_chat, _models, _avail, cfg):
        bad = {
            "message": {
                "content": "",
                "tool_calls": [{"function": {"name": "read_file", "arguments": '{"path":"a"}'}}],
            }
        }
        good = {
            "message": {
                "content": "",
                "tool_calls": [{"function": {"name": "read_file", "arguments": '{"path":"b"}'}}],
            }
        }
        mock_chat.side_effect = [
            bad,
            bad,
            good,
            {"message": {"content": "Dosya sonunda okundu.", "tool_calls": []}},
        ]
        results = [
            {"ok": False, "error": "yok"},
            {"ok": False, "error": "yok"},
            {"ok": True, "content": "x"},
        ]

        def tool_fn(name, args):
            return results.pop(0)

        brain = Brain(cfg)
        brain.max_rounds = 6
        out = brain.chat_with_tools("oku", "", tool_fn)
        assert "okundu" in out.lower()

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
