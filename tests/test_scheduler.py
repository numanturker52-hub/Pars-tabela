from datetime import datetime, timedelta

from agent.orchestrator import AgentOrchestrator
from agent.scheduler import TaskScheduler


def test_scheduler_starts_and_stops(cfg, agent):
    sched = agent.scheduler
    assert sched._thread is None or not sched._thread.is_alive()

    sched.start()
    assert sched._thread is not None
    assert sched._thread.is_alive()

    sched.stop()
    sched._thread.join(timeout=2)
    assert not sched._thread.is_alive()


def test_schedule_from_parsed(agent):
    result = agent.scheduler.schedule_from_parsed(
        {
            "instruction": "help",
            "schedule_type": "daily",
            "schedule_value": "09:00",
        }
    )
    assert result["ok"] is True
    assert "task_id" in result
    assert "T" in result["next_run_at"]


def test_once_past_schedule_rejected(agent):
    result = agent.scheduler.schedule_from_parsed(
        {
            "instruction": "help",
            "schedule_type": "once",
            "schedule_value": "2020-01-01 08:00:00",
        }
    )
    assert result["ok"] is False
    assert "gecmis" in result.get("error", "").lower() or "gecersiz" in result.get("error", "").lower()


def test_once_next_run_isoformat_not_due_early(agent):
    future = (datetime.now() + timedelta(hours=3)).strftime("%Y-%m-%d %H:%M:%S")
    result = agent.scheduler.schedule_from_parsed(
        {
            "instruction": "help",
            "schedule_type": "once",
            "schedule_value": future,
        }
    )
    assert result["ok"] is True
    assert "T" in result["next_run_at"]
    due = agent.db.due_tasks(datetime.now().isoformat(timespec="seconds"))
    assert all(t["id"] != result["task_id"] for t in due)


def test_sync_windows_wake_registers_and_unregisters(agent, monkeypatch):
    seen: list[tuple] = []
    monkeypatch.setattr(
        "agent.scheduler.register_wake_task",
        lambda tid, nxt: seen.append(("reg", tid, nxt)) or {"ok": True},
    )
    monkeypatch.setattr(
        "agent.scheduler.unregister_wake_task",
        lambda tid: seen.append(("unreg", tid)) or {"ok": True, "removed": True},
    )
    agent.scheduler.wake_pc = True
    future = (datetime.now() + timedelta(hours=2)).strftime("%Y-%m-%d %H:%M:%S")
    created = agent.scheduler.schedule_from_parsed(
        {
            "instruction": "help",
            "schedule_type": "once",
            "schedule_value": future,
        }
    )
    tid = created["task_id"]
    assert any(x[0] == "reg" and x[1] == tid for x in seen)
    agent.scheduler.sync_windows_wake(tid, deleted=True)
    assert ("unreg", tid) in seen


def test_due_task_run_status(cfg, agent):
    sched = TaskScheduler(
        agent.db,
        runner=agent.run_internal,
        poll_seconds=5,
        scheduled_auto_confirm=True,
    )
    future = (datetime.now() + timedelta(seconds=2)).isoformat(timespec="seconds")
    task_id = agent.db.add_task(
        instruction="help",
        schedule_type="once",
        schedule_value=future,
        auto_confirm=True,
        next_run_at=future,
    )
    task = agent.db.get_task(task_id)
    assert task is not None

    sched._run_task(task)
    runs = agent.db.recent_task_runs(limit=5)
    assert any(r["task_id"] == task_id and r["status"] == "ok" for r in runs)


def test_overlap_prevention_skips_running_task(cfg, agent):
    sched = TaskScheduler(agent.db, runner=agent.run_internal, poll_seconds=5)
    future = datetime.now().isoformat(timespec="seconds")
    task_id = agent.db.add_task(
        instruction="help",
        schedule_type="daily",
        schedule_value="09:00",
        next_run_at=future,
    )
    task = agent.db.get_task(task_id)
    executed = []
    sched._execute_task = lambda t: executed.append(t["id"])  # type: ignore[assignment]

    with sched._running_lock:
        sched._running.add(task_id)
    sched._run_task(task)  # calisiyor kabul edilir, atlanir
    assert executed == []

    with sched._running_lock:
        sched._running.discard(task_id)
    sched._run_task(task)
    assert executed == [task_id]


def test_on_complete_callback(cfg, agent):
    seen: list = []
    sched = TaskScheduler(
        agent.db,
        runner=lambda *a, **k: "ok",
        poll_seconds=5,
        scheduled_auto_confirm=True,
        on_complete=lambda task, status, result: seen.append((task["id"], status, result)),
    )
    future = datetime.now().isoformat(timespec="seconds")
    task_id = agent.db.add_task(
        instruction="help",
        schedule_type="once",
        schedule_value=future,
        auto_confirm=True,
        next_run_at=future,
    )
    task = agent.db.get_task(task_id)
    assert task is not None
    sched._run_task(task)
    assert seen == [(task_id, "ok", "ok")]


def test_scheduled_delete_requires_confirm(cfg):
    agent = AgentOrchestrator(cfg, auto_yes=False)
    sched = TaskScheduler(agent.db, runner=agent.run_internal, poll_seconds=5)
    future = datetime.now().isoformat(timespec="seconds")
    task_id = agent.db.add_task(
        instruction="sil C:\\temp\\danger.txt",
        schedule_type="once",
        schedule_value=future,
        auto_confirm=True,
        next_run_at=future,
    )
    task = agent.db.get_task(task_id)
    sched._run_task(task)
    runs = agent.db.recent_task_runs(limit=1)
    assert runs
    assert runs[0]["status"] == "error"
    assert "onay" in runs[0]["result"].lower()
