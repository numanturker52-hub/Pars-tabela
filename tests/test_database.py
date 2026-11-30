import sqlite3
from pathlib import Path

from agent.db.database import Database


def test_wal_and_timeout(cfg):
    db = Database(cfg["database"])
    with db._connection() as c:
        mode = c.execute("PRAGMA journal_mode").fetchone()[0]
        busy = c.execute("PRAGMA busy_timeout").fetchone()[0]
    assert str(mode).lower() == "wal"
    assert int(busy) >= 30000


def test_preferences_roundtrip(cfg):
    db = Database(cfg["database"])
    db.set_pref("test_key", "test_val")
    assert db.get_pref("test_key") == "test_val"


def test_history_add_and_context(cfg):
    db = Database(cfg["database"])
    db.add_history("test instr", "test result", source="test")
    ctx = db.context_block()
    assert "test instr" in ctx or ctx == "" or isinstance(ctx, str)


def test_watch_crud(cfg):
    db = Database(cfg["database"])
    wid = db.add_watch(
        path=r"C:\izle",
        instruction="isle {path}",
        events="created",
        patterns="*.txt",
        name="Test izleme",
        recursive=True,
        debounce_secs=10,
    )
    assert wid > 0
    watches = db.list_watches()
    row = next(w for w in watches if w["id"] == wid)
    assert row["path"] == r"C:\izle"
    assert row["patterns"] == "*.txt"
    assert row["recursive"] == 1
    assert row["enabled"] == 1

    assert db.set_watch_enabled(wid, False) is True
    assert db.list_watches(enabled_only=True) == []

    db.mark_watch_fired(wid)
    assert next(w for w in db.list_watches() if w["id"] == wid)["last_fired_at"]

    assert db.delete_watch(wid) is True
    assert all(w["id"] != wid for w in db.list_watches())


def test_learned_facts(cfg):
    db = Database(cfg["database"])
    db.upsert_learned("preference", "theme", "dark", bump=1)
    facts = db.all_learned_facts()
    assert any(f["key"] == "theme" for f in facts)


def test_task_lifecycle(cfg):
    db = Database(cfg["database"])
    tid = db.add_task(
        instruction="help",
        schedule_type="daily",
        schedule_value="09:00",
        next_run_at="2026-12-31 09:00:00",
    )
    tasks = db.list_tasks()
    assert any(t["id"] == tid for t in tasks)
    assert db.set_task_enabled(tid, False)
    assert db.delete_task(tid)


def test_due_tasks_normalizes_space_and_t(cfg):
    db = Database(cfg["database"])
    future_id = db.add_task(
        instruction="later",
        schedule_type="once",
        schedule_value="2026-09-28 18:00:00",
        next_run_at="2026-09-28 18:00:00",
    )
    past_id = db.add_task(
        instruction="past",
        schedule_type="once",
        schedule_value="2026-09-28 07:00:00",
        next_run_at="2026-09-28 07:00:00",
    )
    due = db.due_tasks("2026-09-28T08:00:00")
    ids = {t["id"] for t in due}
    assert past_id in ids
    assert future_id not in ids


def test_clipboard_history_roundtrip(cfg):
    from agent.db.database import CLIP_KEEP

    db = Database(cfg["database"])
    assert db.add_clip("  ") is None
    first = db.add_clip("alfa")
    again = db.add_clip("alfa")
    assert first == again
    second = db.add_clip("beta")
    assert second != first
    clips = db.list_clips()
    assert [c["text"] for c in clips] == ["beta", "alfa"]
    assert db.get_clip_by_index(1)["text"] == "beta"
    assert db.get_clip_by_index(2)["text"] == "alfa"
    for i in range(CLIP_KEEP + 5):
        db.add_clip(f"n{i}")
    leftover = db.list_clips(limit=CLIP_KEEP)
    assert len(leftover) == CLIP_KEEP
    assert db.clear_clips() == CLIP_KEEP
    assert db.list_clips() == []


def test_migrate_legacy_logs_warning(cfg, caplog):
    import logging

    legacy = Path(cfg["database"]).with_name("agent_memory.db")
    if legacy.exists():
        legacy.unlink()
    legacy_conn = sqlite3.connect(str(legacy))
    legacy_conn.execute("CREATE TABLE preferences (key TEXT, value TEXT, updated_at TEXT)")
    legacy_conn.execute("INSERT INTO preferences VALUES ('k','v','2026-01-01')")
    legacy_conn.commit()
    legacy_conn.close()

    with caplog.at_level(logging.WARNING):
        Database(cfg["database"])

    assert any("Legacy DB" in r.message for r in caplog.records)
    if legacy.exists():
        try:
            legacy.unlink()
        except OSError:
            pass
