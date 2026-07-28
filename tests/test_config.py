from agent import __version__
from agent.config import DEFAULTS, load_config


def test_defaults_keys():
    assert "ollama_url" in DEFAULTS
    assert "stt_engine" in DEFAULTS
    assert "scheduler_in_ui" in DEFAULTS
    assert DEFAULTS["scheduler_in_ui"] is True


def test_load_config_paths(tmp_path, monkeypatch):
    cfg = load_config()
    assert cfg["database"].endswith(".db")
    assert cfg["log_file"].endswith(".log")


def test_version():
    assert __version__ == "1.1.10"
