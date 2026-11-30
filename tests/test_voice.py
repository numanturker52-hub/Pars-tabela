from pathlib import Path
from unittest.mock import patch

from agent.coding import CodeMode
from agent.db.database import Database
from agent.voice import (
    _resolve_engine,
    offline_stt_ready,
    pick_tts_voice,
    resolve_vosk_model_path,
    voice_status,
    vosk_model_ready,
)


class _FakeVoice:
    def __init__(self, name, vid, languages=None):
        self.name = name
        self.id = vid
        self.languages = languages or []


def test_pick_tts_skips_zira_for_turkish():
    voices = [
        _FakeVoice("Microsoft Zira Desktop", r"TTS_MS_EN-US_ZIRA_11.0"),
        _FakeVoice("Microsoft David Desktop", r"TTS_MS_EN-US_DAVID_11.0"),
        _FakeVoice("Microsoft Tolga Desktop", r"TTS_MS_TR-TR_TOLGA_11.0"),
    ]
    assert pick_tts_voice(voices) == r"TTS_MS_TR-TR_TOLGA_11.0"


def test_pick_tts_zira_alone_is_not_turkish():
    voices = [_FakeVoice("Microsoft Zira Desktop", r"TTS_MS_EN-US_ZIRA_11.0")]
    assert pick_tts_voice(voices) is None


def test_onecore_token_name_counts_as_turkish():
    from agent.voice import _is_turkish_voice_blob

    assert _is_turkish_voice_blob("MSTTS_V110_trTR_Tolga")
    assert not _is_turkish_voice_blob("TTS_MS_EN-US_ZIRA_11.0")


def test_tts_say_uses_onecore_not_english():
    from agent.voice import _tts_say

    with (
        patch("agent.voice._pick_onecore_turkish_token", return_value="tolga"),
        patch("agent.voice._speak_sapi_token", return_value=True) as speak_tok,
        patch("agent.voice._coinitialize"),
    ):
        _tts_say("Eller serbest acik", 175)
    speak_tok.assert_called_once()


def test_langs_are_turkish_rejects_translate():
    from agent.voice import _langs_are_turkish

    assert _langs_are_turkish(["tr-TR"]) is True
    assert _langs_are_turkish(["tr"]) is True
    assert _langs_are_turkish(["translate"]) is False
    assert _langs_are_turkish(["traditional"]) is False


def test_pick_tts_by_language_lcid():
    voices = [
        _FakeVoice("Microsoft Zira Desktop", "zira", languages=["en_US"]),
        _FakeVoice("TR Voice", "token", languages=[1055]),
    ]
    assert pick_tts_voice(voices) == "token"


def test_vosk_model_ready_false(tmp_path):
    assert vosk_model_ready(tmp_path) is False


def test_vosk_model_ready_true(tmp_path):
    (tmp_path / "am").mkdir()
    assert vosk_model_ready(tmp_path) is True


def test_resolve_vosk_model_path(cfg, tmp_path):
    model_dir = tmp_path / "vosk-tr"
    (model_dir / "conf").mkdir(parents=True)
    cfg["vosk_model_path"] = str(model_dir)
    assert resolve_vosk_model_path(cfg) == model_dir


def test_auto_engine_prefers_vosk_when_model(cfg, tmp_path):
    model_dir = tmp_path / "vosk-tr"
    (model_dir / "am").mkdir(parents=True)
    cfg["vosk_model_path"] = str(model_dir)
    cfg["stt_engine"] = "auto"
    with (
        patch("agent.voice.vosk_available", return_value=True),
        patch("agent.voice._mic_available", return_value=True),
    ):
        assert _resolve_engine(cfg) == "vosk"


def test_auto_engine_google_without_model(cfg):
    cfg["stt_engine"] = "auto"
    cfg["vosk_model_path"] = str(Path("/nonexistent/model"))
    with patch("agent.voice._mic_available", return_value=True):
        assert _resolve_engine(cfg) == "google"


def test_offline_stt_ready_requires_model_and_vosk(cfg, tmp_path):
    cfg["vosk_model_path"] = str(tmp_path / "missing")
    with (
        patch("agent.voice.vosk_available", return_value=True),
        patch("agent.voice._mic_available", return_value=True),
    ):
        assert offline_stt_ready(cfg) is False


def test_voice_status_mentions_vosk(cfg, tmp_path):
    model_dir = tmp_path / "vosk-tr"
    (model_dir / "graph").mkdir(parents=True)
    cfg["vosk_model_path"] = str(model_dir)
    cfg["stt_engine"] = "vosk"
    with (
        patch("agent.voice.vosk_available", return_value=True),
        patch("agent.voice._mic_available", return_value=True),
    ):
        status = voice_status(cfg)
    assert "Vosk" in status


def test_coding_run_python_cancelled(cfg, tmp_path):
    db = Database(cfg["database"])
    cm = CodeMode(db, cfg)
    fp = tmp_path / "x.py"
    fp.write_text("print(1)", encoding="utf-8")
    with patch("agent.coding.confirm_action", return_value=False):
        result = cm.run_python(fp)
    assert result["ok"] is False
    assert "iptal" in result["error"].lower()
