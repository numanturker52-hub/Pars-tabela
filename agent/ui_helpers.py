"""Arayüz ve durum için Tk bağımsız yardımcılar (test edilebilir)."""

from __future__ import annotations


def truncate_text(text: str, max_len: int = 55) -> str:
    text = text or ""
    if len(text) <= max_len:
        return text
    return text[:max_len] + "..."


def task_status_label(enabled: bool) -> str:
    return "Aktif" if enabled else "Pasif"


def task_toggle_label(enabled: bool) -> str:
    return "Pasif yap" if enabled else "Aktif yap"


def format_task_schedule_line(task: dict) -> str:
    next_run = task.get("next_run_at") or "—"
    return f"{task.get('schedule_type', '')} {task.get('schedule_value', '')}\nSonraki: {next_run}"


def format_task_card(task: dict, instruction_max: int = 55) -> dict[str, str | int | bool]:
    """Görev kartı için düz metin alanları."""
    enabled = bool(task.get("enabled"))
    return {
        "id": int(task["id"]),
        "enabled": enabled,
        "status": task_status_label(enabled),
        "toggle": task_toggle_label(enabled),
        "instruction": truncate_text(str(task.get("instruction") or ""), instruction_max),
        "schedule_line": format_task_schedule_line(task),
        "delete_confirm": f"Görev #{int(task['id'])} silinsin mi?",
    }


def schedule_created_hint(cfg: dict) -> str:
    if cfg.get("scheduler_in_ui"):
        return "  (Arayüz açıkken zamanlayıcı otomatik çalışır; ayrı servis: pc-agent --daemon)"
    return "  (Zamanlayıcı için: pc-agent --daemon)"


def format_watch_card(watch: dict, instruction_max: int = 45) -> dict[str, str | int | bool]:
    """Klasor izleyici karti icin duz metin alanlari."""
    enabled = bool(watch.get("enabled"))
    return {
        "id": int(watch["id"]),
        "enabled": enabled,
        "status": task_status_label(enabled),
        "toggle": task_toggle_label(enabled),
        "path": truncate_text(str(watch.get("path") or ""), 40),
        "instruction": truncate_text(str(watch.get("instruction") or ""), instruction_max),
        "detail": f"{watch.get('events', '')} | {watch.get('patterns', '')}",
        "delete_confirm": f"İzleyici #{int(watch['id'])} silinsin mi?",
    }


def format_audit_line(entry: dict) -> str:
    """Denetim kaydini tek satirlik ozet metne cevirir."""
    ts = str(entry.get("ts", ""))[-8:]
    tool = entry.get("tool", "?")
    ok = entry.get("ok")
    mark = "OK" if ok is True else ("HATA" if ok is False else "—")
    dur = entry.get("duration_ms")
    dur_s = f" {dur}ms" if isinstance(dur, int) else ""
    src = entry.get("source", "")
    src_s = f" [{src}]" if src and src != "manual" else ""
    err = entry.get("error_code")
    err_s = f" ({err})" if err else ""
    return f"{ts} {tool} {mark}{dur_s}{src_s}{err_s}"


def index_status_line(status: dict) -> str:
    if not status or not status.get("ok"):
        return "İndeks: —"
    return f"İndeks: {status.get('files', 0)} dosya / {status.get('chunks', 0)} parça"


def system_panel_snapshot(
    watches: list[dict],
    audit_entries: list[dict],
    index_status: dict,
) -> dict[str, object]:
    """Sistem paneli icin duz metin ozeti (Tk bagimsiz)."""
    newest_first = list(reversed(audit_entries or []))
    return {
        "index_line": index_status_line(index_status),
        "watch_count": len(watches or []),
        "watch_cards": [format_watch_card(w) for w in (watches or [])],
        "audit_count": len(audit_entries or []),
        "audit_lines": [format_audit_line(e) for e in newest_first],
        "empty_watches": "Henüz klasör izleyici yok.\nÖrnek: watch_folder ile bir klasör izle.",
        "empty_audit": "Henüz denetim kaydı yok.",
    }


def allowed_roots_status_line(cfg: dict) -> str:
    roots = cfg.get("allowed_roots") or []
    if any(str(r).strip() == "*" for r in roots):
        return "allowed_roots: * (tüm yollar serbest)"
    if not roots:
        return 'allowed_roots: boş (güvenli varsayılan kökler) — tüm yollar için ["*"]'
    return f"allowed_roots: {len(roots)} kök tanımlı"
