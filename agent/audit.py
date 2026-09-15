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
    """Her arac yurutmesini JSONL olarak yazar. path bossa devre disi.

    Dosya `max_bytes`'i asinca boyut tabanli dondurme yapilir (audit.jsonl.1 ...).
    """

    def __init__(self, path: str | None, max_bytes: int = 2_000_000, backups: int = 3):
        self.path: Path | None = Path(path) if path else None
        self.max_bytes = max_bytes
        self.backups = backups

    def _rotate(self) -> None:
        if self.path is None:
            return
        try:
            if self.path.stat().st_size < self.max_bytes:
                return
        except OSError:
            return
        # en eski yedegi at, kalanlari kaydir: .2->.3, .1->.2, current->.1
        oldest = self.path.with_suffix(self.path.suffix + f".{self.backups}")
        if oldest.exists():
            try:
                oldest.unlink()
            except OSError:
                pass
        for i in range(self.backups - 1, 0, -1):
            src = self.path.with_suffix(self.path.suffix + f".{i}")
            dst = self.path.with_suffix(self.path.suffix + f".{i + 1}")
            if src.exists():
                try:
                    src.replace(dst)
                except OSError:
                    pass
        try:
            self.path.replace(self.path.with_suffix(self.path.suffix + ".1"))
        except OSError:
            pass

    def tail(self, n: int = 20) -> list[dict]:
        """Son n denetim kaydini (JSONL) okur; en yeni sonda."""
        if self.path is None or not self.path.exists():
            return []
        try:
            lines = self.path.read_text(encoding="utf-8").splitlines()
        except OSError:
            return []
        out: list[dict] = []
        for line in lines[-max(1, n) :]:
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except ValueError:
                continue
        return out

    def record(self, **fields: Any) -> None:
        if self.path is None:
            return
        self._rotate()
        entry = {"ts": datetime.now().isoformat(timespec="seconds"), **fields}
        try:
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except OSError:
            pass
