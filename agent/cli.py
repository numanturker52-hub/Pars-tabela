#!/usr/bin/env python3
"""PC Agent — yerel talimat uygulayici CLI."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

if sys.platform == "win32":
    for stream in (sys.stdout, sys.stderr):
        try:
            reconf = getattr(stream, "reconfigure", None)
            if callable(reconf):
                reconf(encoding="utf-8")
        except Exception:
            pass


def build_orchestrator(cfg: dict, *, daemon: bool, yes: bool):
    """Daemon asla auto_yes acmaz; onay yalnizca config scheduled_auto_confirm."""
    from agent.orchestrator import AgentOrchestrator

    if daemon:
        return AgentOrchestrator(cfg, auto_yes=False, enable_scheduler=True)
    return AgentOrchestrator(cfg, auto_yes=yes)


def main() -> int:
    from agent.config import load_config

    parser = argparse.ArgumentParser(
        description="PC Agent — talimatlarinizi bu bilgisayarda uygular",
    )
    parser.add_argument(
        "instruction",
        nargs="*",
        help="Talimat (bos birakilirsa interaktif mod)",
    )
    parser.add_argument("-i", "--interactive", action="store_true", help="Surekli sohbet modu")
    parser.add_argument(
        "-y",
        "--yes",
        action="store_true",
        help="Tehlikeli islemlerde otomatik onay",
    )
    parser.add_argument("--auto-write", action="store_true", help="Yazma islemlerinde onay sorma")
    parser.add_argument("--auto-exec", action="store_true", help="Shell komutlarinda onay sorma")
    parser.add_argument("--auto-delete", action="store_true", help="Silme islemlerinde onay sorma")
    parser.add_argument(
        "--daemon",
        action="store_true",
        help="Zamanlanmis gorevleri calistiran arka plan servisi",
    )
    parser.add_argument(
        "--run-due",
        action="store_true",
        help="Vakti gelen gorevleri bir kez calistir (Windows uyandirma)",
    )
    args = parser.parse_args()

    cfg = load_config()
    if args.auto_write:
        cfg["auto_confirm_write"] = True
    if args.auto_exec:
        cfg["auto_confirm_exec"] = True
    if args.auto_delete:
        cfg["auto_confirm_delete"] = True

    if args.run_due:
        from agent.win_wake import claim_scheduler_mutex

        if not claim_scheduler_mutex():
            return 0

    agent = build_orchestrator(cfg, daemon=args.daemon, yes=args.yes)
    if args.run_due:
        try:
            agent.scheduler.tick()
        finally:
            agent.scheduler.stop()
            agent.watcher.stop()
        return 0

    if args.daemon:
        print("PC Agent zamanlayici + klasor izleyici calisiyor. Durdurmak: Ctrl+C")
        print(f"Veritabani: {cfg['database']}")
        print("Onay: scheduled_auto_confirm kapaliysa yazma/silme/shell durur.")
        try:
            while True:
                time.sleep(3600)
        except KeyboardInterrupt:
            agent.scheduler.stop()
            agent.watcher.stop()
            print("\nZamanlayici durduruldu.")
        return 0

    if args.instruction:
        text = " ".join(args.instruction)
        print(agent.run(text))
        return 0

    if args.interactive or not args.instruction:
        print("PC Agent hazir. Cikis: quit | yardim: help")
        print(f"SQL DB: {cfg['database']}")
        print("-" * 50)
        while True:
            try:
                line = input("Talimat> ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\nGule gule.")
                break
            if not line:
                continue
            if line.lower() in ("quit", "exit", "cik", "çık"):
                print("Gule gule.")
                break
            print(agent.run(line))
            print("-" * 50)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
