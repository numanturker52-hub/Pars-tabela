"""Windows oturum acilisinda ajanin baslamasi (Startup klasoru)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from agent.paths import project_root

LAUNCHER_NAME = "PC-Agent.cmd"


def startup_dir() -> Path:
    appdata = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"


def shortcut_path() -> Path:
    return startup_dir() / LAUNCHER_NAME


def _command_line(mode: str) -> str:
    root = project_root()
    py = Path(sys.executable)
    # pythonw varsa konsol penceresi acilmaz
    pyw = py.with_name("pythonw.exe")
    exe = str(pyw if pyw.exists() else py)
    if mode == "daemon":
        cli = root / "agent" / "cli.py"
        return f'@echo off\r\nstart "" "{exe}" "{cli}" --daemon\r\n'
    launcher = root / "launcher.py"
    return f'@echo off\r\nstart "" "{exe}" "{launcher}"\r\n'


def enable_startup(mode: str = "ui") -> dict:
    mode = (mode or "ui").strip().lower()
    if mode not in ("ui", "daemon"):
        return {"ok": False, "error": "mode ui veya daemon olmali"}
    path = shortcut_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(_command_line(mode), encoding="utf-8")
    except OSError as e:
        return {"ok": False, "error": str(e)}
    return {"ok": True, "path": str(path), "mode": mode}


def disable_startup() -> dict:
    path = shortcut_path()
    if not path.exists():
        return {"ok": True, "removed": False, "path": str(path)}
    try:
        path.unlink()
    except OSError as e:
        return {"ok": False, "error": str(e)}
    return {"ok": True, "removed": True, "path": str(path)}


def startup_status() -> dict:
    path = shortcut_path()
    enabled = path.exists()
    mode = ""
    if enabled:
        text = path.read_text(encoding="utf-8", errors="replace").lower()
        mode = "daemon" if "--daemon" in text else "ui"
    return {"ok": True, "enabled": enabled, "mode": mode, "path": str(path)}


def ensure_ui_startup() -> dict:
    """Eller serbest icin oturum acilisinda UI'yi ac."""
    st = startup_status()
    if st.get("enabled"):
        return st
    return enable_startup("ui")
