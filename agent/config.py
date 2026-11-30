from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from agent.paths import (
    project_parent_root,
    project_root,
    resolve_agent_dir,
    resolve_pas_dir,
    set_config_aliases,
)

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config.json"
UNRESTRICTED_ROOT = "*"


class AgentSettings(BaseModel):
    """config.json dogrulama. Bilinmeyen anahtarlar yok sayilir."""

    model_config = ConfigDict(extra="ignore")

    ollama_url: str = "http://127.0.0.1:11434"
    model: str = "llama3.2:3b"
    vision_model: str = "llama3.2-vision"
    embed_model: str = "nomic-embed-text"
    auto_confirm_write: bool = False
    auto_confirm_exec: bool = False
    auto_confirm_delete: bool = False
    auto_confirm_gui: bool = False
    notifications: bool = True
    max_tool_rounds: int = Field(default=12, ge=1, le=32)
    log_file: str = "agent.log"
    audit_log: str = "audit.jsonl"
    database: str = "agent.db"
    scheduler_poll_seconds: int = Field(default=15, ge=5, le=3600)
    scheduled_auto_confirm: bool = False
    # config.json bu iki anahtari ezer. Urun varsayilani: sesli yanit kapali, eller serbest acik.
    voice_reply: bool = False
    hands_free: bool = True
    wake_word: str = "ajan,asistan,ajen,acan"
    tray: bool = True
    hotkey: str = "ctrl+alt+a"
    voice_lang: str = "tr-TR"
    stt_engine: str = "auto"
    vosk_model_path: str = "models/vosk-tr"
    ollama_auto_lifecycle: bool = True
    scheduler_in_ui: bool = True
    wake_pc_for_tasks: bool = True
    web_search_max_results: int = Field(default=5, ge=1, le=10)
    code_project: str = ""
    code_auto_run: bool = False
    code_max_fix_rounds: int = Field(default=3, ge=0, le=10)
    allowed_roots: list[str] = Field(default_factory=list)
    path_aliases: dict[str, str] = Field(default_factory=dict)


def default_allowed_roots() -> list[str]:
    """Kullanici klasorleri + proje koku + cozulmus alias hedefleri."""
    home = Path.home()
    roots = [
        str(project_root()),
        project_parent_root() or "",
        resolve_pas_dir(),
        resolve_agent_dir(),
        str(home / "Desktop"),
        str(home / "Downloads"),
        str(home / "Documents"),
        str(home / "Masaüstü"),
        str(home / "İndirilenler"),
        str(home / "Belgeler"),
        r"%USERPROFILE%\Desktop",
        r"%USERPROFILE%\Downloads",
        r"%USERPROFILE%\Documents",
        r"E:\PAS",
        r"D:\PAS",
        r"E:\Agent",
    ]
    seen: set[str] = set()
    out: list[str] = []
    for raw in roots:
        if not raw or not str(raw).strip():
            continue
        key = raw.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(raw)
    return out


def normalize_allowed_roots(raw: object) -> list[str]:
    """Bos liste = guvenli varsayilan. ['*'] = tum yollar serbest."""
    if raw is None or raw == []:
        return default_allowed_roots()
    if not isinstance(raw, list):
        return default_allowed_roots()
    roots = [str(r) for r in raw if r is not None and str(r).strip()]
    if any(r.strip() == UNRESTRICTED_ROOT for r in roots):
        return [UNRESTRICTED_ROOT]
    root_s = str(project_root())
    if root_s not in roots:
        roots.append(root_s)
    parent = project_parent_root()
    if parent and parent not in roots:
        roots.append(parent)
    return roots


def _resolve_code_project(raw: str) -> str:
    """Bos veya goreli `code_project` degerini proje kokune baglar."""
    text = (raw or "").strip()
    if not text:
        return str(project_root() / "code")
    p = Path(text)
    if not p.is_absolute():
        p = project_root() / p
    return str(p)


DEFAULTS: dict[str, Any] = {
    **AgentSettings(
        code_project=str(project_root() / "code"),
        allowed_roots=default_allowed_roots(),
    ).model_dump(),
}


def hands_free_active(cfg: dict, *, stt_ok: bool) -> bool:
    """Eller serbest yalnizca config acikken ve konusma tanima varken baslar."""
    return bool(cfg.get("hands_free", True)) and bool(stt_ok)


def load_config() -> dict:
    raw: dict[str, Any] = dict(DEFAULTS)
    if CONFIG_PATH.exists():
        with open(CONFIG_PATH, encoding="utf-8") as f:
            loaded = json.load(f)
        if isinstance(loaded, dict):
            raw.update(loaded)
    settings = AgentSettings.model_validate(raw)
    cfg = settings.model_dump()
    log_name = str(cfg.get("log_file") or "agent.log")
    cfg["log_file"] = str(ROOT / log_name)
    audit_name = str(cfg.get("audit_log") or "").strip()
    cfg["audit_log"] = str(ROOT / audit_name) if audit_name else ""
    db_name = str(cfg.get("database") or "agent.db")
    cfg["database"] = str(ROOT / db_name)
    cfg["memory_db"] = cfg["database"]
    cfg["code_project"] = _resolve_code_project(str(cfg.get("code_project") or ""))
    cfg["allowed_roots"] = normalize_allowed_roots(cfg.get("allowed_roots"))
    set_config_aliases(cfg.get("path_aliases") or {})
    return cfg


RUNTIME_FLAG_KEYS = (
    "auto_confirm_write",
    "auto_confirm_exec",
    "auto_confirm_delete",
    "auto_confirm_gui",
    "voice_reply",
    "hands_free",
    "notifications",
)

RUNTIME_FLAG_DEFAULTS = {
    "notifications": True,
}


def save_user_flags(cfg: dict) -> None:
    """GUI anahtarlarini config.json'a yazar; diger ayarlari korur."""
    flags = {
        key: bool(cfg.get(key, RUNTIME_FLAG_DEFAULTS.get(key, False))) for key in RUNTIME_FLAG_KEYS
    }
    data: dict[str, Any] = {}
    if CONFIG_PATH.exists():
        try:
            loaded = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data = loaded
        except (OSError, json.JSONDecodeError):
            data = {}
    data.update(flags)
    CONFIG_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
