from agent.ui_helpers import (
    action_preamble,
    allowed_roots_status_line,
    format_audit_line,
    format_task_card,
    format_tool_progress,
    format_watch_card,
    index_status_line,
    schedule_created_hint,
    system_panel_snapshot,
    task_status_label,
    task_toggle_label,
    truncate_text,
)


def test_format_watch_card():
    card = format_watch_card(
        {
            "id": 5,
            "enabled": 1,
            "path": r"C:\izle",
            "instruction": "isle {path}",
            "events": "created",
            "patterns": "*.txt",
        }
    )
    assert card["id"] == 5
    assert card["status"] == "Aktif"
    assert card["toggle"] == "Pasif yap"
    assert "created" in card["detail"] and "*.txt" in card["detail"]


def test_format_audit_line():
    line = format_audit_line(
        {
            "ts": "2026-09-15T11:22:33",
            "tool": "read_file",
            "ok": True,
            "duration_ms": 12,
            "source": "watch#3",
        }
    )
    assert "read_file" in line
    assert "OK" in line
    assert "12ms" in line
    assert "watch#3" in line


def test_format_audit_line_error():
    line = format_audit_line(
        {"ts": "x", "tool": "delete_path", "ok": False, "error_code": "user_cancelled"}
    )
    assert "HATA" in line
    assert "user_cancelled" in line


def test_index_status_line():
    assert index_status_line({"ok": True, "files": 3, "chunks": 9}) == "İndeks: 3 dosya / 9 parça"
    assert index_status_line({}) == "İndeks: —"


def test_system_panel_snapshot():
    snap = system_panel_snapshot(
        watches=[
            {
                "id": 1,
                "enabled": 1,
                "path": r"C:\izle",
                "instruction": "isle",
                "events": "created",
                "patterns": "*",
            }
        ],
        audit_entries=[
            {"ts": "2026-09-15T11:00:00", "tool": "list_dir", "ok": True, "duration_ms": 4},
            {"ts": "2026-09-15T11:00:01", "tool": "read_file", "ok": False},
        ],
        index_status={"ok": True, "files": 2, "chunks": 8},
    )
    assert snap["watch_count"] == 1
    assert snap["audit_count"] == 2
    assert "2 dosya" in str(snap["index_line"])
    assert "read_file" in str(snap["audit_lines"][0])  # en yeni basta
    assert snap["watch_cards"][0]["id"] == 1


def test_system_panel_snapshot_empty():
    snap = system_panel_snapshot([], [], {})
    assert snap["watch_count"] == 0
    assert snap["audit_lines"] == []
    assert "İndeks: —" in str(snap["index_line"])


def test_truncate_text():
    assert truncate_text("kısa") == "kısa"
    assert truncate_text("x" * 60).endswith("...")
    assert len(truncate_text("x" * 60)) == 58


def test_task_labels():
    assert task_status_label(True) == "Aktif"
    assert task_status_label(False) == "Pasif"
    assert task_toggle_label(True) == "Pasif yap"
    assert task_toggle_label(False) == "Aktif yap"


def test_format_task_card():
    card = format_task_card(
        {
            "id": 7,
            "enabled": 1,
            "instruction": "listele pas her gun sabah",
            "schedule_type": "daily",
            "schedule_value": "08:00",
            "next_run_at": "2026-07-29T08:00:00",
        }
    )
    assert card["id"] == 7
    assert card["status"] == "Aktif"
    assert card["toggle"] == "Pasif yap"
    assert "Sonraki: 2026-07-29T08:00:00" in str(card["schedule_line"])
    assert "Görev #7" in str(card["delete_confirm"])


def test_schedule_created_hint():
    assert "otomatik" in schedule_created_hint({"scheduler_in_ui": True}).lower()
    assert "daemon" in schedule_created_hint({"scheduler_in_ui": False, "wake_pc_for_tasks": False})
    hint = schedule_created_hint({"wake_pc_for_tasks": True})
    assert "uyku" in hint.lower()
    assert "kapali" in hint.lower() or "kapalı" in hint.lower()


def test_allowed_roots_status_line():
    empty = allowed_roots_status_line({"allowed_roots": []})
    assert "boş" in empty
    assert "güvenli" in empty
    assert "tüm yollar serbest" not in empty
    filled = allowed_roots_status_line({"allowed_roots": [r"E:\Agent"]})
    assert "1 kök" in filled
    star = allowed_roots_status_line({"allowed_roots": ["*"]})
    assert "*" in star


def test_format_tool_progress_and_preamble():
    assert "caravella" in format_tool_progress("web_research", {"query": "caravella"})
    assert format_tool_progress("list_windows", {}) == "Pencereler listeleniyor..."
    head = action_preamble([("web_research", {"query": "caravella"})])
    assert head.startswith("Yaptım")
    assert "caravella" in head
    assert action_preamble([]) == ""
    assert action_preamble(None) == ""
    failed = action_preamble(
        [("list_dir", {"path": r"D:\\x"})],
        [{"ok": False, "error": "yok"}],
    )
    assert failed.startswith("Yapılamadı")
