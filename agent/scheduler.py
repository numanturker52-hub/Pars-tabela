from __future__ import annotations

import logging
import threading
from datetime import datetime

from agent.db.database import Database
from agent.schedule_parser import compute_next_run
from agent.win_wake import claim_scheduler_mutex, register_wake_task, unregister_wake_task


class TaskScheduler:
    """SQL'deki zamanlanmis gorevleri calistirir."""

    def __init__(
        self,
        db: Database,
        runner,
        poll_seconds: int = 15,
        scheduled_auto_confirm: bool = False,
        on_complete=None,
        wake_pc: bool = True,
    ):
        self.db = db
        self.runner = runner  # callable(instruction, auto_confirm) -> str
        self.poll_seconds = max(5, poll_seconds)
        self.scheduled_auto_confirm = scheduled_auto_confirm
        self.on_complete = on_complete
        self.wake_pc = wake_pc
        self.logger = logging.getLogger("pc_agent.scheduler")
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._running: set[int] = set()
        self._running_lock = threading.Lock()

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        claim_scheduler_mutex()
        self._log_missed_tasks()
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="TaskScheduler")
        self._thread.start()
        self.logger.info("Scheduler basladi (poll=%ss)", self.poll_seconds)

    def _log_missed_tasks(self) -> None:
        """Uygulama kapaliyken vakti gecmis gorevleri gorunur kilar."""
        now_iso = datetime.now().isoformat(timespec="seconds")
        missed = self.db.due_tasks(now_iso)
        if missed:
            ids = ", ".join(f"#{t['id']}" for t in missed)
            self.logger.info(
                "%s kacirilmis/vakti gecmis gorev calistirilacak: %s", len(missed), ids
            )

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)
        self.logger.info("Scheduler durdu")

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self.tick()
            except Exception:
                self.logger.exception("Scheduler tick hatasi")
            self._stop.wait(self.poll_seconds)

    def tick(self) -> None:
        now_iso = datetime.now().isoformat(timespec="seconds")
        due = self.db.due_tasks(now_iso)
        for task in due:
            self._run_task(task)

    def _run_task(self, task: dict) -> None:
        task_id = task["id"]
        # Es zamanli tekrar calismayi engelle: uzun suren gorev bir sonraki tick'te
        # next_run_at henuz guncellenmemis olabilir.
        with self._running_lock:
            if task_id in self._running:
                self.logger.info("Gorev #%s zaten calisiyor, atlaniyor", task_id)
                return
            self._running.add(task_id)
        try:
            self._execute_task(task)
        finally:
            with self._running_lock:
                self._running.discard(task_id)

    def _execute_task(self, task: dict) -> None:
        task_id = task["id"]
        instruction = task["instruction"]
        auto_confirm = bool(task.get("auto_confirm", 0)) and self.scheduled_auto_confirm
        run_id = self.db.start_task_run(task_id)
        self.logger.info("Gorev #%s calisiyor: %s", task_id, instruction[:120])

        try:
            result = self.runner(instruction, auto_confirm=auto_confirm, source=f"task#{task_id}")
            orch = getattr(self.runner, "__self__", None)
            if orch is not None and hasattr(orch, "_last_run_success"):
                status = "ok" if orch._last_run_success else "error"
            else:
                has_error = "HATA" in result[:200] or "iptal" in result.lower()[:200]
                status = "error" if has_error else "ok"
        except Exception as e:
            result = str(e)
            status = "error"
            self.logger.exception("Gorev #%s hatasi", task_id)

        self.db.finish_task_run(run_id, status, result)
        self.db.add_history(instruction, result, source=f"scheduled#{task_id}")

        now = datetime.now()
        if task["schedule_type"] == "once":
            self.db.set_task_enabled(task_id, False)
            now_iso = now.isoformat(timespec="seconds")
            self.db.update_task_next_run(task_id, None, last_run_at=now_iso)
        else:
            nxt = compute_next_run(task["schedule_type"], task["schedule_value"], after=now)
            nxt_iso = nxt.isoformat(timespec="seconds") if nxt else None
            now_iso = now.isoformat(timespec="seconds")
            self.db.update_task_next_run(task_id, nxt_iso, last_run_at=now_iso)

        self.sync_windows_wake(task_id)

        if self.on_complete is not None:
            try:
                self.on_complete(task, status, result)
            except Exception:
                self.logger.exception("Gorev tamamlanma bildirimi hatasi")

    def schedule_from_parsed(self, parsed: dict, name: str = "") -> dict:
        nxt = compute_next_run(parsed["schedule_type"], parsed["schedule_value"])
        if not nxt:
            return {"ok": False, "error": "Zaman gecmis veya gecersiz"}
        nxt_iso = nxt.isoformat(timespec="seconds")

        task_id = self.db.add_task(
            instruction=parsed["instruction"],
            schedule_type=parsed["schedule_type"],
            schedule_value=parsed["schedule_value"],
            name=name,
            auto_confirm=self.scheduled_auto_confirm,
            next_run_at=nxt_iso,
        )
        self.sync_windows_wake(task_id)
        return {
            "ok": True,
            "task_id": task_id,
            "schedule_type": parsed["schedule_type"],
            "schedule_value": parsed["schedule_value"],
            "next_run_at": nxt_iso,
            "instruction": parsed["instruction"],
        }

    def sync_windows_wake(self, task_id: int, deleted: bool = False) -> None:
        """Uyku/hazirda icin Windows uyandirma gorevini next_run_at ile hizalar."""
        if not self.wake_pc:
            return
        try:
            if deleted:
                unregister_wake_task(task_id)
                return
            task = self.db.get_task(task_id)
            if not task or not task.get("enabled") or not task.get("next_run_at"):
                unregister_wake_task(task_id)
                return
            result = register_wake_task(task_id, str(task["next_run_at"]))
            if not result.get("ok") and not result.get("skipped"):
                self.logger.info(
                    "Windows uyandirma #%s: %s",
                    task_id,
                    result.get("error") or result,
                )
        except Exception:
            self.logger.exception("Windows uyandirma #%s yazilamadi", task_id)
