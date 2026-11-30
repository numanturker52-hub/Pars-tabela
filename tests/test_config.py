from agent import __version__
from agent.config import DEFAULTS, hands_free_active, load_config


def test_defaults_keys():
    assert "ollama_url" in DEFAULTS
    assert "stt_engine" in DEFAULTS
    assert "scheduler_in_ui" in DEFAULTS
    assert DEFAULTS["scheduler_in_ui"] is True
    assert DEFAULTS["wake_pc_for_tasks"] is True
    assert "allowed_roots" in DEFAULTS
    assert DEFAULTS["code_auto_run"] is False
    assert DEFAULTS["code_project"]
    assert DEFAULTS["notifications"] is True
    assert DEFAULTS["hands_free"] is True
    assert "ajan" in DEFAULTS["wake_word"]
    assert DEFAULTS["tray"] is True
    assert DEFAULTS["hotkey"] == "ctrl+alt+a"


def test_load_config_paths(tmp_path, monkeypatch):
    cfg = load_config()
    assert cfg["database"].endswith(".db")
    assert cfg["log_file"].endswith(".log")
    assert cfg["allowed_roots"]
    assert "*" not in cfg["allowed_roots"] or cfg["allowed_roots"] == ["*"]


def test_empty_allowed_roots_become_defaults(tmp_path, monkeypatch):
    from agent import config as cfgmod

    p = tmp_path / "config.json"
    p.write_text('{"allowed_roots": []}', encoding="utf-8")
    monkeypatch.setattr(cfgmod, "CONFIG_PATH", p)
    loaded = cfgmod.load_config()
    assert loaded["allowed_roots"]
    assert "*" not in loaded["allowed_roots"]


def test_star_keeps_unrestricted(tmp_path, monkeypatch):
    from agent import config as cfgmod

    p = tmp_path / "config.json"
    p.write_text('{"allowed_roots": ["*"]}', encoding="utf-8")
    monkeypatch.setattr(cfgmod, "CONFIG_PATH", p)
    loaded = cfgmod.load_config()
    assert loaded["allowed_roots"] == ["*"]


def test_hands_free_active_follows_config_and_stt():
    assert hands_free_active({"hands_free": False}, stt_ok=True) is False
    assert hands_free_active({"hands_free": True}, stt_ok=False) is False
    assert hands_free_active({"hands_free": True}, stt_ok=True) is True
    assert hands_free_active({}, stt_ok=True) is True


def test_version():
    assert __version__ == "1.72.0"


def test_relative_code_project_is_absolute(tmp_path, monkeypatch):
    from pathlib import Path

    from agent import config as cfgmod
    from agent.paths import project_root

    p = tmp_path / "config.json"
    p.write_text('{"code_project": "code"}', encoding="utf-8")
    monkeypatch.setattr(cfgmod, "CONFIG_PATH", p)
    loaded = cfgmod.load_config()
    assert Path(loaded["code_project"]).is_absolute()
    assert loaded["code_project"] == str(project_root() / "code")


def test_unknown_config_keys_dropped(tmp_path, monkeypatch):
    from agent import config as cfgmod

    p = tmp_path / "config.json"
    p.write_text('{"code_auto_run": true, "unknown_xyz": 1}', encoding="utf-8")
    monkeypatch.setattr(cfgmod, "CONFIG_PATH", p)
    loaded = cfgmod.load_config()
    assert loaded["code_auto_run"] is True
    assert "unknown_xyz" not in loaded


def test_save_user_flags_merges(tmp_path, monkeypatch):
    from agent import config as cfgmod

    p = tmp_path / "config.json"
    p.write_text('{"model": "keep-me", "auto_confirm_write": false}', encoding="utf-8")
    monkeypatch.setattr(cfgmod, "CONFIG_PATH", p)
    cfgmod.save_user_flags({"auto_confirm_gui": True, "voice_reply": True, "model": "ignore"})
    import json

    saved = json.loads(p.read_text(encoding="utf-8"))
    assert saved["model"] == "keep-me"
    assert saved["auto_confirm_gui"] is True
    assert saved["voice_reply"] is True
