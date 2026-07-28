#!/usr/bin/env python3
"""PC Agent — kapsamli saglik kontrolu (python status.py)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agent.brain import ollama_available, ollama_models, ollama_status_report
from agent.config import load_config
from agent.db.database import Database
from agent.ollama_lifecycle import find_ollama_exe
from agent.paths import resolve_path
from agent.tool_schemas import validate_tool_args
from agent.ui_helpers import allowed_roots_status_line
from agent.voice import offline_stt_ready, tts_available


def _startup_status() -> str:
    startup = Path.home() / "AppData/Roaming/Microsoft/Windows/Start Menu/Programs/Startup"
    bat = startup / "PC Agent Zamanlayici.bat"
    vbs = startup / "PC Agent Zamanlayici.vbs"
    if vbs.is_file():
        return "OK (VBS — konsol flasi yok)"
    if bat.is_file():
        return "UYARI: eski .bat var — oturum acilisinda CMD flasi olabilir. KURULUM.bat adim 4 calistirin"
    return "Yok — zamanlanmis gorevler icin KURULUM.bat veya daemon_hidden.vbs"


def main() -> int:
    cfg = load_config()
    issues: list[str] = []
    ok_lines: list[str] = []

    print("=== PC Agent Saglik Kontrolu ===\n")

    db_path = Path(cfg["database"])
    ok_lines.append(f"Veritabani: {db_path} ({'OK' if db_path.exists() else 'EKSIK'})")
    if not db_path.exists():
        issues.append("agent.db bulunamadi")

    log_path = Path(cfg["log_file"])
    ok_lines.append(f"Log: {log_path} ({'OK' if log_path.exists() else 'henuz yok'})")

    # Ollama
    exe = find_ollama_exe()
    ok_lines.append(f"Ollama exe: {exe or 'bulunamadi'}")
    if ollama_available(cfg["ollama_url"]):
        models = ollama_models(cfg["ollama_url"])
        ok_lines.append(f"Ollama API: CALISIYOR — {', '.join(models[:5])}")
        if cfg["model"] not in models:
            issues.append(f"Config modeli '{cfg['model']}' indirilmemis — ollama pull {cfg['model']}")
    else:
        issues.append("Ollama API kapali — agent.bat ile acilir veya ollama serve")

    # Alias / pydantic
    alias = resolve_path(r"c:\pas")
    if "PAS" in alias.upper():
        ok_lines.append(f"Path alias: c:\\pas -> {alias}")
    else:
        issues.append(f"Path alias bozuk: {alias}")

    _, perr = validate_tool_args("web_research", {"query": "t", "max_results": "4"})
    if perr:
        issues.append(f"Pydantic: {perr}")
    else:
        ok_lines.append("Pydantic arguman dogrulama: OK")

    # Ses
    ok_lines.append(f"TTS: {'OK' if tts_available() else 'pyttsx3 eksik'}")
    ok_lines.append(f"STT offline (Vosk): {'OK' if offline_stt_ready(cfg) else 'model/paket yok (opsiyonel)'}")

    # Gorevler
    db = Database(cfg["database"])
    all_tasks = db.list_tasks()
    active = [t for t in all_tasks if t["enabled"]]
    ok_lines.append(f"Zamanlanmis gorev: {len(all_tasks)} toplam, {len(active)} aktif")
    for t in active:
        line = f"  #{t['id']} [{t['schedule_type']} {t['schedule_value']}] {t['instruction'][:50]}"
        ok_lines.append(line)
        if "Get-Date" in t["instruction"] and t["schedule_type"] == "interval":
            issues.append(f"Gorev #{t['id']}: sik Get-Date araligi konsol flasi uretebilir (durdur: gorev iptal {t['id']})")

    ok_lines.append(f"Startup zamanlayici: {_startup_status()}")
    ok_lines.append(f"ollama_auto_lifecycle: {cfg.get('ollama_auto_lifecycle', True)}")
    ok_lines.append(f"scheduler_in_ui: {cfg.get('scheduler_in_ui', True)}")
    ok_lines.append(allowed_roots_status_line(cfg))

    for line in ok_lines:
        print(line)

    if issues:
        print("\n=== Dikkat ===")
        for i in issues:
            print(f"  ! {i}")
        print("\nSonuc: CALISIR ama yukaridaki maddeleri gozden gecirin.")
        return 1

    print("\nSonuc: TUM KONTROLLER GECTI")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
