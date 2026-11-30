from datetime import datetime

from agent.schedule_parser import (
    complete_pending_schedule,
    compute_next_run,
    parse_schedule_instruction,
)


class TestComputeNextRun:
    def test_daily_future_today(self):
        after = datetime(2026, 7, 7, 10, 0, 0)
        nxt = compute_next_run("daily", "08:30", after=after)
        assert nxt is not None
        assert nxt.date() == datetime(2026, 7, 8).date()
        assert nxt.hour == 8
        assert nxt.minute == 30

    def test_daily_later_same_day(self):
        after = datetime(2026, 7, 7, 7, 0, 0)
        nxt = compute_next_run("daily", "08:30", after=after)
        assert nxt is not None
        assert nxt.date() == datetime(2026, 7, 7).date()
        assert nxt.hour == 8
        assert nxt.minute == 30

    def test_once_valid(self):
        nxt = compute_next_run("once", "2026-12-31 23:59:00")
        assert nxt is not None
        assert nxt.year == 2026

    def test_once_past_returns_none(self):
        nxt = compute_next_run("once", "2020-01-01 08:00:00")
        assert nxt is None

    def test_weekly_monday(self):
        after = datetime(2026, 7, 7, 10, 0, 0)  # Tuesday
        nxt = compute_next_run("weekly", "mon,09:00", after=after)
        assert nxt is not None
        assert nxt.weekday() == 0

    def test_interval_minimum(self):
        after = datetime(2026, 7, 7, 10, 0, 0)
        nxt = compute_next_run("interval", "5", after=after)
        assert nxt is not None
        assert (nxt - after).total_seconds() >= 10

    def test_once_iso_t_separator(self):
        nxt = compute_next_run("once", "2026-12-31T23:59:00")
        assert nxt is not None
        assert nxt.year == 2026
        assert nxt.month == 12


class TestParseScheduleInstruction:
    def test_daily_planla(self):
        r = parse_schedule_instruction("planla her gun 08:30 listele pas")
        assert r is not None
        assert r["schedule_type"] == "daily"
        assert r["schedule_value"] == "08:30"
        assert "pas" in r["instruction"].lower()

    def test_interval_dakikada_bir(self):
        r = parse_schedule_instruction("planla 5 dakikada bir sistem bilgisi")
        assert r is not None
        assert r["schedule_type"] == "interval"
        assert int(r["schedule_value"]) == 300

    def test_list_tasks(self):
        r = parse_schedule_instruction("gorevler")
        assert r == {"action": "list_tasks"}

    def test_cancel_task(self):
        r = parse_schedule_instruction("gorev iptal 3")
        assert r == {"action": "cancel_task", "task_id": 3}

    def test_saat_planla(self):
        now = datetime(2026, 9, 15, 8, 0, 0)
        r = parse_schedule_instruction("planla saat 18:00'de listele pas", now=now)
        assert r is not None
        assert r["schedule_type"] == "once"
        assert r["schedule_value"] == "2026-09-15 18:00:00"
        assert "listele" in r["instruction"].lower()

    def test_saat_curly_apostrophe(self):
        now = datetime(2026, 9, 15, 8, 0, 0)
        r = parse_schedule_instruction("saat 10:00\u2019da PAS klasorunu ac", now=now)
        assert r is not None
        assert r["schedule_type"] == "once"
        assert r["schedule_value"] == "2026-09-15 10:00:00"
        assert "pas" in r["instruction"].lower()

    def test_yarin(self):
        r = parse_schedule_instruction("planla yarin 14:30 sistem bilgisi")
        assert r is not None
        assert r["schedule_type"] == "once"

    def test_disable_task(self):
        r = parse_schedule_instruction("gorev durdur 5")
        assert r == {"action": "disable_task", "task_id": 5}

    def test_relative_reminder(self):
        now = datetime(2026, 9, 15, 12, 0, 0)
        r = parse_schedule_instruction("5 dakika sonra hatirlat kahve", now=now)
        assert r is not None
        assert r["schedule_type"] == "once"
        assert r["schedule_value"] == "2026-09-15 12:05:00"
        assert r["instruction"] == "bildirim goster kahve"

    def test_hatirlat_prefix(self):
        now = datetime(2026, 9, 15, 12, 0, 0)
        r = parse_schedule_instruction("hatirlat 10 dakika sonra toplantı", now=now)
        assert r is not None
        assert r["schedule_value"] == "2026-09-15 12:10:00"
        assert "toplant" in r["instruction"]

    def test_reminder_keeps_command(self):
        now = datetime(2026, 9, 15, 12, 0, 0)
        r = parse_schedule_instruction("5 dakika sonra listele pas", now=now)
        assert r is not None
        assert r["instruction"].startswith("listele")

    def test_hatirlat_at_time(self):
        now = datetime(2026, 9, 15, 12, 0, 0)
        r = parse_schedule_instruction("hatirlat 18:30 ilac", now=now)
        assert r is not None
        assert r["schedule_value"] == "2026-09-15 18:30:00"
        assert r["instruction"] == "bildirim goster ilac"

    def test_hours_later(self):
        now = datetime(2026, 9, 15, 12, 0, 0)
        r = parse_schedule_instruction("2 saat sonra hatirlat fatura", now=now)
        assert r is not None
        assert r["schedule_value"] == "2026-09-15 14:00:00"

    def test_remember_not_reminder(self):
        assert parse_schedule_instruction("hatirla proje = E:\\code") is None

    def test_interval_not_reminder(self):
        r = parse_schedule_instruction("planla 5 dakikada bir sistem bilgisi")
        assert r is not None
        assert r["schedule_type"] == "interval"

    def test_saat_without_planla(self):
        now = datetime(2026, 9, 15, 8, 0, 0)
        r = parse_schedule_instruction(
            "saat 10:00 da PAS klasorunu ac",
            now=now,
        )
        assert r is not None
        assert r["schedule_type"] == "once"
        assert r["schedule_value"] == "2026-09-15 10:00:00"
        assert "pas" in r["instruction"].lower()

    def test_saat_without_planla_rolls_to_tomorrow(self):
        now = datetime(2026, 9, 15, 11, 0, 0)
        r = parse_schedule_instruction("saat 10:00 da sistem bilgisi", now=now)
        assert r is not None
        assert r["schedule_type"] == "once"
        assert r["schedule_value"] == "2026-09-16 10:00:00"

    def test_saat_glued_to_time(self):
        now = datetime(2026, 9, 15, 8, 0, 0)
        r = parse_schedule_instruction(
            "saat10:00 da listele pas",
            now=now,
        )
        assert r is not None
        assert r["schedule_type"] == "once"
        assert r["schedule_value"] == "2026-09-15 10:00:00"
        assert "listele" in r["instruction"].lower()

    def test_her_gun_without_planla(self):
        r = parse_schedule_instruction("her gun 08:00 listele Downloads")
        assert r is not None
        assert r["schedule_type"] == "daily"
        assert r["schedule_value"] == "08:00"
        assert "downloads" in r["instruction"].lower()

    def test_planla_her_gun_without_body_asks(self):
        r = parse_schedule_instruction("planla her gun 08:00")
        assert r is not None
        assert r["action"] == "ask_schedule_body"
        assert r["hour"] == 8
        assert r["minute"] == 0
        assert r["repeat"] == "daily"

    def test_incomplete_schedule_asks(self):
        r = parse_schedule_instruction("saat 10:00 bir gorev verecegim")
        assert r is not None
        assert r["action"] == "ask_schedule_body"
        assert r["hour"] == 10
        assert r["minute"] == 0
        assert r["repeat"] == "once"

    def test_hhmm_de_without_saat_schedules_once(self):
        now = datetime(2026, 9, 15, 13, 30, 0)
        r = parse_schedule_instruction("13:35 de google chrome aç", now=now)
        assert r is not None
        assert r["schedule_type"] == "once"
        assert r["schedule_value"] == "2026-09-15 13:35:00"
        assert "chrome" in r["instruction"].lower()

    def test_saat_te_suffix_still_schedules(self):
        now = datetime(2026, 9, 15, 8, 0, 0)
        r = parse_schedule_instruction(
            "saat 13:15 te listele pas",
            now=now,
        )
        assert r is not None
        assert r["schedule_type"] == "once"
        assert "listele" in r["instruction"].lower()

    def test_complete_pending_once(self):
        now = datetime(2026, 9, 15, 8, 0, 0)
        r = complete_pending_schedule(
            {"hour": 10, "minute": 0, "repeat": "once"},
            "PAS klasorunu ac",
            now=now,
        )
        assert r is not None
        assert r["schedule_type"] == "once"
        assert r["instruction"] == "PAS klasorunu ac"
        assert r["schedule_value"] == "2026-09-15 10:00:00"

    def test_fuzzy_list_scheduled(self):
        assert parse_schedule_instruction("zamnalanmis gorev hazir mi") == {
            "action": "list_tasks"
        }
        assert parse_schedule_instruction("zamnalanmis gorev hgazir mi") == {
            "action": "list_tasks"
        }

    def test_why_not_scheduled(self):
        assert parse_schedule_instruction("neden zimmetli degil") == {
            "action": "explain_schedule"
        }
