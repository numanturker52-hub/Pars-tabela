from __future__ import annotations

import json
import logging
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

logger = logging.getLogger("pc_agent.db")

CLIP_KEEP = 50
CLIP_MAX_CHARS = 4000


class Database:
    """SQL veritabani katmani (SQLite)."""

    def __init__(self, db_path: str):
        self.db_path = db_path
        self.schema_path = Path(__file__).parent / "schema.sql"
        self._init_db()
        self._migrate_legacy()

    @contextmanager
    def _connection(self):
        conn = sqlite3.connect(self.db_path, timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=30000")
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_db(self) -> None:
        sql = self.schema_path.read_text(encoding="utf-8")
        with self._connection() as c:
            c.executescript(sql)

    def _migrate_legacy(self) -> None:
        """Eski agent_memory.db verisini tasir."""
        legacy = Path(self.db_path).with_name("agent_memory.db")
        if not legacy.exists():
            return
        with self._connection() as c:
            row = c.execute(
                "SELECT COUNT(*) AS n FROM instruction_history WHERE source='legacy'"
            ).fetchone()
            if row and row["n"] > 0:
                return
        try:
            old = sqlite3.connect(str(legacy))
            old.row_factory = sqlite3.Row
            with self._connection() as c:
                for row in old.execute("SELECT key,value,updated_at FROM preferences"):
                    c.execute(
                        "INSERT OR IGNORE INTO preferences VALUES(?,?,?)",
                        (row["key"], row["value"], row["updated_at"]),
                    )
                for row in old.execute("SELECT instruction,result,created_at FROM history"):
                    c.execute(
                        "INSERT INTO instruction_history(instruction,result,source,created_at) "
                        "VALUES(?,?,?,?)",
                        (row["instruction"], row["result"], "legacy", row["created_at"]),
                    )
            old.close()
        except Exception as exc:
            logger.warning("Legacy DB migrasyonu basarisiz: %s", exc)

    def _now(self) -> str:
        return datetime.now().isoformat(timespec="seconds")

    # ── Preferences ─────────────────────────────────────────

    def set_pref(self, key: str, value: str) -> None:
        now = self._now()
        with self._connection() as c:
            c.execute(
                "INSERT INTO preferences(key,value,updated_at) VALUES(?,?,?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value, "
                "updated_at=excluded.updated_at",
                (key, value, now),
            )

    def get_pref(self, key: str, default: str = "") -> str:
        with self._connection() as c:
            row = c.execute("SELECT value FROM preferences WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default

    def all_prefs(self) -> dict[str, str]:
        with self._connection() as c:
            rows = c.execute("SELECT key, value FROM preferences").fetchall()
        return {r["key"]: r["value"] for r in rows}

    # ── History ───────────────────────────────────────────────

    def add_history(self, instruction: str, result: str, source: str = "manual") -> None:
        now = self._now()
        with self._connection() as c:
            c.execute(
                "INSERT INTO instruction_history(instruction, result, source, created_at) "
                "VALUES(?,?,?,?)",
                (instruction, result[:8000], source, now),
            )

    def recent_history(self, limit: int = 8) -> list[dict]:
        with self._connection() as c:
            rows = c.execute(
                "SELECT instruction, result, source, created_at "
                "FROM instruction_history ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in reversed(rows)]

    def context_block(self) -> str:
        prefs = self.all_prefs()
        hist = self.recent_history(5)
        tasks = self.list_tasks(enabled_only=True)[:5]
        parts = []
        if prefs:
            parts.append("Kullanici tercihleri: " + json.dumps(prefs, ensure_ascii=False))
        if hist:
            lines = [f"- {h['instruction'][:120]} => {h['result'][:200]}" for h in hist]
            parts.append("Son talimatlar:\n" + "\n".join(lines))
        if tasks:
            lines = [
                f"- #{t['id']} {t['name'] or t['instruction'][:60]} "
                f"({t['schedule_type']} {t['schedule_value']}) sonraki: {t['next_run_at']}"
                for t in tasks
            ]
            parts.append("Aktif zamanlanmis gorevler:\n" + "\n".join(lines))
        return "\n".join(parts)

    # ── Scheduled tasks ───────────────────────────────────────

    def add_task(
        self,
        instruction: str,
        schedule_type: str,
        schedule_value: str,
        name: str = "",
        auto_confirm: bool = False,
        next_run_at: str | None = None,
    ) -> int:
        now = self._now()
        with self._connection() as c:
            cur = c.execute(
                "INSERT INTO scheduled_tasks("
                "name, instruction, schedule_type, schedule_value, "
                "enabled, auto_confirm, next_run_at, created_at, updated_at"
                ") VALUES(?,?,?,?,1,?,?,?,?)",
                (
                    name or instruction[:80],
                    instruction,
                    schedule_type,
                    schedule_value,
                    1 if auto_confirm else 0,
                    next_run_at,
                    now,
                    now,
                ),
            )
            return int(cur.lastrowid)

    def update_task_next_run(
        self,
        task_id: int,
        next_run_at: str | None,
        last_run_at: str | None = None,
    ) -> None:
        now = self._now()
        with self._connection() as c:
            if last_run_at is not None:
                c.execute(
                    "UPDATE scheduled_tasks "
                    "SET next_run_at=?, last_run_at=?, updated_at=? WHERE id=?",
                    (next_run_at, last_run_at, now, task_id),
                )
            else:
                c.execute(
                    "UPDATE scheduled_tasks SET next_run_at=?, updated_at=? WHERE id=?",
                    (next_run_at, now, task_id),
                )

    def list_tasks(self, enabled_only: bool = False) -> list[dict]:
        q = "SELECT * FROM scheduled_tasks"
        if enabled_only:
            q += " WHERE enabled=1"
        q += " ORDER BY id DESC"
        with self._connection() as c:
            rows = c.execute(q).fetchall()
        return [dict(r) for r in rows]

    def get_task(self, task_id: int) -> dict | None:
        with self._connection() as c:
            row = c.execute("SELECT * FROM scheduled_tasks WHERE id=?", (task_id,)).fetchone()
        return dict(row) if row else None

    def set_task_enabled(self, task_id: int, enabled: bool) -> bool:
        with self._connection() as c:
            cur = c.execute(
                "UPDATE scheduled_tasks SET enabled=?, updated_at=? WHERE id=?",
                (1 if enabled else 0, self._now(), task_id),
            )
            return cur.rowcount > 0

    def delete_task(self, task_id: int) -> bool:
        with self._connection() as c:
            cur = c.execute("DELETE FROM scheduled_tasks WHERE id=?", (task_id,))
            return cur.rowcount > 0

    def due_tasks(self, now_iso: str) -> list[dict]:
        # once gorevleri "YYYY-MM-DD HH:MM:SS", tick ise isoformat ("T") yazar;
        # ham string karsilastirmasi ayni gun icinde yanlis due uretir.
        with self._connection() as c:
            rows = c.execute(
                "SELECT * FROM scheduled_tasks "
                "WHERE enabled=1 AND next_run_at IS NOT NULL "
                "AND REPLACE(next_run_at, 'T', ' ') <= REPLACE(?, 'T', ' ') "
                "ORDER BY next_run_at ASC",
                (now_iso,),
            ).fetchall()
        return [dict(r) for r in rows]

    def start_task_run(self, task_id: int) -> int:
        now = self._now()
        with self._connection() as c:
            cur = c.execute(
                "INSERT INTO task_runs(task_id, started_at, status) VALUES(?,?,'running')",
                (task_id, now),
            )
            return int(cur.lastrowid)

    def finish_task_run(self, run_id: int, status: str, result: str) -> None:
        with self._connection() as c:
            c.execute(
                "UPDATE task_runs SET finished_at=?, status=?, result=? WHERE id=?",
                (self._now(), status, result[:8000], run_id),
            )

    def recent_task_runs(self, limit: int = 10) -> list[dict]:
        with self._connection() as c:
            rows = c.execute(
                "SELECT r.*, t.name, t.instruction "
                "FROM task_runs r JOIN scheduled_tasks t ON t.id=r.task_id "
                "ORDER BY r.id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    # ── Watches (proaktif tetikleyiciler) ─────────────────────

    def add_watch(
        self,
        path: str,
        instruction: str,
        events: str = "created,modified",
        patterns: str = "*",
        name: str = "",
        recursive: bool = False,
        debounce_secs: int = 5,
        auto_confirm: bool = False,
    ) -> int:
        now = self._now()
        with self._connection() as c:
            cur = c.execute(
                "INSERT INTO watches("
                "name, path, events, patterns, instruction, recursive, enabled, "
                "debounce_secs, auto_confirm, created_at, updated_at"
                ") VALUES(?,?,?,?,?,?,1,?,?,?,?)",
                (
                    name or instruction[:80],
                    path,
                    events,
                    patterns,
                    instruction,
                    1 if recursive else 0,
                    max(0, int(debounce_secs)),
                    1 if auto_confirm else 0,
                    now,
                    now,
                ),
            )
            return int(cur.lastrowid)

    def list_watches(self, enabled_only: bool = False) -> list[dict]:
        q = "SELECT * FROM watches"
        if enabled_only:
            q += " WHERE enabled=1"
        q += " ORDER BY id DESC"
        with self._connection() as c:
            rows = c.execute(q).fetchall()
        return [dict(r) for r in rows]

    def set_watch_enabled(self, watch_id: int, enabled: bool) -> bool:
        with self._connection() as c:
            cur = c.execute(
                "UPDATE watches SET enabled=?, updated_at=? WHERE id=?",
                (1 if enabled else 0, self._now(), watch_id),
            )
            return cur.rowcount > 0

    def delete_watch(self, watch_id: int) -> bool:
        with self._connection() as c:
            cur = c.execute("DELETE FROM watches WHERE id=?", (watch_id,))
            return cur.rowcount > 0

    def mark_watch_fired(self, watch_id: int) -> None:
        with self._connection() as c:
            c.execute(
                "UPDATE watches SET last_fired_at=? WHERE id=?",
                (self._now(), watch_id),
            )

    # ── Belge indeksi (doc_chunks) ────────────────────────────

    def clear_doc_chunks_for_path(self, path: str) -> int:
        with self._connection() as c:
            cur = c.execute("DELETE FROM doc_chunks WHERE path=?", (path,))
            return cur.rowcount

    def clear_all_doc_chunks(self) -> int:
        with self._connection() as c:
            cur = c.execute("DELETE FROM doc_chunks")
            return cur.rowcount

    def add_doc_chunk(
        self,
        path: str,
        chunk_index: int,
        content: str,
        embedding: str,
        mtime: float | None,
    ) -> int:
        with self._connection() as c:
            cur = c.execute(
                "INSERT INTO doc_chunks(path, chunk_index, content, embedding, mtime, created_at) "
                "VALUES(?,?,?,?,?,?)",
                (path, chunk_index, content, embedding, mtime, self._now()),
            )
            return int(cur.lastrowid)

    def get_doc_mtime(self, path: str) -> float | None:
        with self._connection() as c:
            row = c.execute("SELECT mtime FROM doc_chunks WHERE path=? LIMIT 1", (path,)).fetchone()
        return row["mtime"] if row else None

    def iter_doc_chunks(self) -> list[dict]:
        with self._connection() as c:
            rows = c.execute(
                "SELECT id, path, chunk_index, content, embedding FROM doc_chunks"
            ).fetchall()
        return [dict(r) for r in rows]

    def count_doc_chunks(self) -> dict:
        with self._connection() as c:
            row = c.execute(
                "SELECT COUNT(*) AS chunks, COUNT(DISTINCT path) AS files FROM doc_chunks"
            ).fetchone()
        return {"chunks": row["chunks"], "files": row["files"]}

    # ── Ogrenme (learned_facts + usage_log) ───────────────────

    def upsert_learned(
        self,
        fact_type: str,
        key: str,
        value: str,
        bump: int = 1,
    ) -> None:
        now = self._now()
        key = key.strip().lower()
        with self._connection() as c:
            row = c.execute(
                "SELECT id, hit_count FROM learned_facts WHERE fact_type=? AND key=?",
                (fact_type, key),
            ).fetchone()
            if row:
                c.execute(
                    "UPDATE learned_facts SET value=?, hit_count=hit_count+?, "
                    "confidence=MIN(confidence+0.1, 3.0), last_used_at=? WHERE id=?",
                    (value, max(0, bump), now, row["id"]),
                )
            else:
                c.execute(
                    "INSERT INTO learned_facts(fact_type,key,value,confidence,hit_count,"
                    "last_used_at,created_at) VALUES(?,?,?,1.0,?,?,?)",
                    (fact_type, key, value, max(1, bump), now, now),
                )

    def get_learned_aliases(self) -> dict[str, str]:
        with self._connection() as c:
            rows = c.execute(
                "SELECT key, value FROM learned_facts "
                "WHERE fact_type IN ('path_alias','correction') ORDER BY hit_count DESC"
            ).fetchall()
        return {r["key"]: r["value"] for r in rows}

    def top_learned_facts(self, limit: int = 12) -> list[dict]:
        with self._connection() as c:
            rows = c.execute(
                "SELECT * FROM learned_facts ORDER BY hit_count DESC, last_used_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    def all_learned_facts(self) -> list[dict]:
        with self._connection() as c:
            rows = c.execute(
                "SELECT * FROM learned_facts ORDER BY fact_type, hit_count DESC"
            ).fetchall()
        return [dict(r) for r in rows]

    def delete_learned(self, key: str) -> bool:
        with self._connection() as c:
            cur = c.execute("DELETE FROM learned_facts WHERE key=?", (key.strip().lower(),))
            return cur.rowcount > 0

    def log_usage(
        self,
        tool_name: str | None,
        path_used: str | None,
        instruction: str,
        success: bool,
    ) -> None:
        with self._connection() as c:
            c.execute(
                "INSERT INTO usage_log(tool_name, path_used, instruction, success, created_at) "
                "VALUES(?,?,?,?,?)",
                (tool_name, path_used, instruction[:500], 1 if success else 0, self._now()),
            )

    def count_path_keyword(self, keyword: str, path: str) -> int:
        kw = f"%{keyword.lower()}%"
        with self._connection() as c:
            row = c.execute(
                "SELECT COUNT(*) AS n FROM usage_log "
                "WHERE LOWER(instruction) LIKE ? AND path_used=? AND success=1",
                (kw, path),
            ).fetchone()
        return int(row["n"]) if row else 0

    def top_used_paths(self, limit: int = 5) -> list[dict]:
        with self._connection() as c:
            rows = c.execute(
                "SELECT path_used, COUNT(*) AS cnt FROM usage_log "
                "WHERE path_used IS NOT NULL AND success=1 "
                "GROUP BY path_used ORDER BY cnt DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    def add_clip(self, text: str) -> int | None:
        body = (text or "").strip()
        if not body:
            return None
        body = body[:CLIP_MAX_CHARS]
        now = self._now()
        with self._connection() as c:
            last = c.execute(
                "SELECT id, text FROM clipboard_history ORDER BY id DESC LIMIT 1"
            ).fetchone()
            if last and last["text"] == body:
                return int(last["id"])
            cur = c.execute(
                "INSERT INTO clipboard_history(text, created_at) VALUES(?,?)",
                (body, now),
            )
            clip_id = int(cur.lastrowid)
            extras = c.execute("SELECT id FROM clipboard_history ORDER BY id DESC").fetchall()
            if len(extras) > CLIP_KEEP:
                drop = [int(r["id"]) for r in extras[CLIP_KEEP:]]
                c.executemany(
                    "DELETE FROM clipboard_history WHERE id=?",
                    [(i,) for i in drop],
                )
        return clip_id

    def list_clips(self, limit: int = 20) -> list[dict]:
        n = max(1, min(int(limit or 20), CLIP_KEEP))
        with self._connection() as c:
            rows = c.execute(
                "SELECT id, text, created_at FROM clipboard_history ORDER BY id DESC LIMIT ?",
                (n,),
            ).fetchall()
        out: list[dict] = []
        for i, row in enumerate(rows, 1):
            item = dict(row)
            item["index"] = i
            out.append(item)
        return out

    def get_clip_by_index(self, index: int) -> dict | None:
        clips = self.list_clips(limit=CLIP_KEEP)
        for row in clips:
            if int(row["index"]) == int(index):
                return row
        return None

    def clear_clips(self) -> int:
        with self._connection() as c:
            cur = c.execute("SELECT COUNT(*) AS n FROM clipboard_history")
            n = int(cur.fetchone()["n"])
            c.execute("DELETE FROM clipboard_history")
        return n
