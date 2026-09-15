import json

from agent.audit import AuditLog, safe_args


def test_safe_args_redacts_large_and_sensitive():
    out = safe_args({"content": "x" * 500, "path": "a.txt", "text": "gizli"})
    assert out["content"] == "<500 chars>"
    assert out["text"] == "<5 chars>"
    assert out["path"] == "a.txt"


def test_safe_args_truncates_long_plain_string():
    out = safe_args({"command": "y" * 400})
    assert out["command"].endswith("…")
    assert len(out["command"]) <= 201


def test_audit_disabled_when_no_path():
    log = AuditLog(None)
    log.record(tool="x", ok=True)  # patlamamali


def test_audit_writes_jsonl(tmp_path):
    p = tmp_path / "audit.jsonl"
    log = AuditLog(str(p))
    log.record(tool="list_dir", ok=True, duration_ms=3)
    log.record(tool="read_file", ok=False, error_code="file_not_found")
    lines = p.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 2
    first = json.loads(lines[0])
    assert first["tool"] == "list_dir"
    assert first["ok"] is True
    assert "ts" in first
    second = json.loads(lines[1])
    assert second["error_code"] == "file_not_found"


def test_audit_rotates_when_oversized(tmp_path):
    p = tmp_path / "audit.jsonl"
    log = AuditLog(str(p), max_bytes=200, backups=2)
    for _ in range(50):
        log.record(tool="x", note="a" * 50)
    # dondurulmus yedek olusmali, aktif dosya sinir civari kalmali
    assert (tmp_path / "audit.jsonl.1").exists()
    # backups=2 oldugundan .3 asla olusmamali
    assert not (tmp_path / "audit.jsonl.3").exists()
    # aktif dosya hala gecerli JSONL
    last = p.read_text(encoding="utf-8").strip().splitlines()
    assert json.loads(last[-1])["tool"] == "x"


def test_audit_tail(tmp_path):
    p = tmp_path / "audit.jsonl"
    log = AuditLog(str(p))
    for i in range(5):
        log.record(tool=f"t{i}", ok=True)
    last3 = log.tail(3)
    assert len(last3) == 3
    assert last3[-1]["tool"] == "t4"
    assert last3[0]["tool"] == "t2"


def test_audit_tail_no_file(tmp_path):
    assert AuditLog(str(tmp_path / "yok.jsonl")).tail() == []
    assert AuditLog(None).tail() == []


def test_orchestrator_writes_audit(agent):
    agent._execute_tool("list_scheduled_tasks", {})
    path = agent.cfg["audit_log"]
    with open(path, encoding="utf-8") as f:
        rows = [json.loads(x) for x in f if x.strip()]
    assert any(r["tool"] == "list_scheduled_tasks" and r["ok"] is True for r in rows)
    assert all("duration_ms" in r for r in rows)


def test_audit_records_source_context(agent):
    agent._current_source = "task#7"
    agent._execute_tool("list_scheduled_tasks", {}, silent=True)
    with open(agent.cfg["audit_log"], encoding="utf-8") as f:
        rows = [json.loads(x) for x in f if x.strip()]
    row = next(r for r in rows if r["tool"] == "list_scheduled_tasks")
    assert row["source"] == "task#7"
    assert row["silent"] is True
