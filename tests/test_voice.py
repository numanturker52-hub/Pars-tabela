from pathlib import Path
from unittest.mock import patch

from agent.coding import CodeMode
from agent.db.database import Database
from agent.voice import (
    _resolve_engine,
    offline_stt_ready,
    resolve_vosk_model_path,
    voice_status,
    vosk_model_ready,
)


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
