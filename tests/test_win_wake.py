from pathlib import Path

from agent.win_wake import build_wake_xml, start_boundary, wake_task_name


def test_wake_task_name():
    assert wake_task_name(12) == "PC-Agent-wake-12"


def test_start_boundary_space_and_t():
    assert start_boundary("2026-09-28 10:00:00") == "2026-09-28T10:00:00"
    assert start_boundary("2026-09-28T10:00:00") == "2026-09-28T10:00:00"
    assert start_boundary("2026-09-28T10:00") == "2026-09-28T10:00:00"


def test_build_wake_xml_has_wake_to_run():
    xml = build_wake_xml(3, "2026-09-28 18:30:00")
    assert "<WakeToRun>true</WakeToRun>" in xml
    assert "<StartBoundary>2026-09-28T18:30:00</StartBoundary>" in xml
    assert "--run-due" in xml
    assert "PC-Agent-wake-3" in xml
    assert "<StartWhenAvailable>true</StartWhenAvailable>" in xml


def test_build_wake_xml_escapes_ampersand(tmp_path, monkeypatch):
    from agent import win_wake

    weird = tmp_path / "a&b"
    weird.mkdir()
    (weird / "agent").mkdir()
    (weird / "agent" / "cli.py").write_text("#", encoding="utf-8")
    monkeypatch.setattr(win_wake, "project_root", lambda: Path(weird))
    xml = build_wake_xml(1, "2026-09-28T10:00:00")
    assert "a&amp;b" in xml
