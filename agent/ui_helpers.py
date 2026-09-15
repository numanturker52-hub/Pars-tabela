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
        return (
            "  (Arayüz açıkken zamanlayıcı otomatik çalışır; ayrı servis: python agent.py --daemon)"
        )
    return "  (Zamanlayıcı için: python agent.py --daemon)"


def allowed_roots_status_line(cfg: dict) -> str:
    roots = cfg.get("allowed_roots") or []
    if any(str(r).strip() == "*" for r in roots):
        return "allowed_roots: * (tüm yollar serbest)"
    if not roots:
        return (
            "allowed_roots: boş (tüm yollar serbest) — "
            'kaçış: ["*"]  |  boş config güvenli varsayılana döner'
        )
    return f"allowed_roots: {len(roots)} kök tanımlı"
