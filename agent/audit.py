from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

# Buyuk/hassas alanlar loga ham yazilmaz; yalnizca uzunluk tutulur
_REDACT_KEYS = frozenset({"content", "text", "value"})


def safe_args(args: dict | None) -> dict[str, Any]:
    """Denetim logu icin argumanlari sadelestirir (buyuk/hassas alanlar kirpilir)."""
    out: dict[str, Any] = {}
    for key, val in (args or {}).items():
        if key in _REDACT_KEYS and isinstance(val, str):
            out[key] = f"<{len(val)} chars>"
        elif isinstance(val, str) and len(val) > 200:
            out[key] = val[:200] + "…"
        else:
            out[key] = val
    return out


class AuditLog:
    """Her arac yurutmesini JSONL olarak yazar. path bossa devre disi."""

    def __init__(self, path: str | None):
        self.path: Path | None = Path(path) if path else None

    def record(self, **fields: Any) -> None:
        if self.path is None:
            return
        entry = {"ts": datetime.now().isoformat(timespec="seconds"), **fields}
        try:
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except OSError:
            pass
