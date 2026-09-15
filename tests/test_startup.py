from pathlib import Path

from agent.startup import disable_startup, enable_startup, startup_status


def test_enable_disable_status(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    bad = enable_startup("foo")
    assert bad["ok"] is False

    result = enable_startup("ui")
    assert result["ok"] is True
    path = Path(result["path"])
    assert path.exists()
    text = path.read_text(encoding="utf-8")
    assert "launcher.py" in text
    assert "--daemon" not in text

    status = startup_status()
    assert status["enabled"] is True
    assert status["mode"] == "ui"

    daemon = enable_startup("daemon")
    assert daemon["ok"] is True
    assert "--daemon" in Path(daemon["path"]).read_text(encoding="utf-8")
    assert startup_status()["mode"] == "daemon"

    removed = disable_startup()
    assert removed["ok"] is True
    assert removed["removed"] is True
    assert not path.exists()
    again = disable_startup()
    assert again["ok"] is True
    assert again["removed"] is False
    assert startup_status()["enabled"] is False
