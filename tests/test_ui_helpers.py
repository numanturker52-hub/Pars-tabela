from agent.ui_helpers import (
    allowed_roots_status_line,
    format_task_card,
    schedule_created_hint,
    task_status_label,
    task_toggle_label,
    truncate_text,
)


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
    assert "daemon" in schedule_created_hint({"scheduler_in_ui": False})


def test_allowed_roots_status_line():
    empty = allowed_roots_status_line({"allowed_roots": []})
    assert "boş" in empty
    assert "güvenli" in empty
    assert "tüm yollar serbest" not in empty
    filled = allowed_roots_status_line({"allowed_roots": [r"E:\Agent"]})
    assert "1 kök" in filled
    star = allowed_roots_status_line({"allowed_roots": ["*"]})
    assert "*" in star
