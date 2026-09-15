#!/usr/bin/env python3
"""PC Agent GUI — Ollama yasam dongusu ile baslat."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

if sys.platform == "win32":
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass


def main() -> int:
    from agent.config import load_config
    from agent.ollama_lifecycle import begin_managed, end_managed

    cfg = load_config()
    begin_managed(cfg)
    try:
        from agent.ui_app import main as ui_main

        ui_main()
    finally:
        end_managed()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
