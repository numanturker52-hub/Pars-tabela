from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config.json"

DEFAULTS = {
    "ollama_url": "http://127.0.0.1:11434",
    "model": "llama3.2:3b",
    "auto_confirm_write": False,
    "auto_confirm_exec": False,
    "auto_confirm_delete": False,
    "max_tool_rounds": 12,
    "log_file": "agent.log",
    "database": "agent.db",
    "scheduler_poll_seconds": 15,
    "scheduled_auto_confirm": False,
    "voice_reply": False,
    "voice_lang": "tr-TR",
    "stt_engine": "auto",
    "vosk_model_path": "models/vosk-tr",
    "ollama_auto_lifecycle": True,
    "scheduler_in_ui": False,
    "web_search_max_results": 5,
    "code_project": r"E:\Agent\code",
    "code_auto_run": True,
    "code_max_fix_rounds": 3,
    "allowed_roots": [],
}


def load_config() -> dict:
    cfg = dict(DEFAULTS)
    if CONFIG_PATH.exists():
        with open(CONFIG_PATH, encoding="utf-8") as f:
            cfg.update(json.load(f))
    log_name = str(cfg.get("log_file") or "agent.log")
    cfg["log_file"] = str(ROOT / log_name)
    db_key = "database" if "database" in cfg else "memory_db"
    db_name = str(cfg.get(db_key) or "agent.db")
    cfg["database"] = str(ROOT / db_name)
    cfg["memory_db"] = cfg["database"]
    return cfg
