"""Proaktif tetikleyiciler: bir klasorde dosya degisikligi olunca talimat calistir.

`watchdog` kutuphanesini kullanir. Cekirdek eslesme/debounce mantigi
(`event_matches`, `WatchManager._should_fire`) kutuphaneden bagimsizdir ve
birim testlerle dogrulanir.
"""

from __future__ import annotations

import fnmatch
import logging
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

_wd: Any = None
_Observer: Any = None
_FileSystemEventHandler: Any = object
try:
    from watchdog.events import FileSystemEventHandler as _FSEH
    from watchdog.observers import Observer as _Obs

    _Observer = _Obs
    _FileSystemEventHandler = _FSEH
    _wd = True
except ImportError:
    pass

# Runner imzasi: runner(instruction, auto_confirm=bool, source=str) -> str
Runner = Callable[..., str]


def _parse_csv(text: str) -> list[str]:
    return [p.strip() for p in (text or "").replace(";", ",").split(",") if p.strip()]


def event_matches(events_csv: str, patterns_csv: str, event_type: str, src_path: str) -> bool:
    """Olay tipi izlenen tiplerden biri mi ve dosya adi desenlerden birine uyuyor mu?"""
    events = _parse_csv(events_csv) or ["created", "modified"]
    if event_type not in events:
        return False
    patterns = _parse_csv(patterns_csv) or ["*"]
    name = Path(src_path).name
    return any(fnmatch.fnmatch(name, pat) for pat in patterns)


class _WatchHandler(_FileSystemEventHandler):  # type: ignore[misc,valid-type]
    def __init__(self, manager: WatchManager, watch: dict):
        self.manager = manager
        self.watch = watch

    def on_any_event(self, event: Any) -> None:
        if getattr(event, "is_directory", False):
            return
        etype = getattr(event, "event_type", "")
        src = getattr(event, "src_path", "") or ""
        if event_matches(self.watch["events"], self.watch["patterns"], etype, src):
            self.manager.handle_event(self.watch, src)


class WatchManager:
    """Etkin watch kayitlarini watchdog ile izler, eslesince runner'i tetikler."""

    def __init__(self, db: Any, runner: Runner, logger: logging.Logger | None = None):
        self.db = db
        self.runner = runner
        self.logger = logger or logging.getLogger("pc_agent.watcher")
        self._observer: Any = None
        self._last_fired: dict[int, float] = {}
        self._lock = threading.Lock()

    def _should_fire(self, watch_id: int, debounce_secs: int, now: float | None = None) -> bool:
        """Debounce: son tetiklemeden bu yana yeterli sure gecti mi?"""
        now = time.monotonic() if now is None else now
        with self._lock:
            last = self._last_fired.get(watch_id, 0.0)
            if now - last < max(0, debounce_secs):
                return False
            self._last_fired[watch_id] = now
        return True

    def handle_event(self, watch: dict, src_path: str) -> None:
        if not self._should_fire(watch["id"], int(watch.get("debounce_secs", 5))):
            return
        self.logger.info("Watch #%s tetiklendi: %s", watch["id"], src_path)
        try:
            self.db.mark_watch_fired(watch["id"])
        except Exception:
            self.logger.exception("mark_watch_fired hatasi")
        instruction = watch["instruction"].replace("{path}", src_path)
        auto_confirm = bool(watch.get("auto_confirm", 0))
        threading.Thread(
            target=self._run_instruction,
            args=(instruction, auto_confirm, watch["id"]),
            daemon=True,
            name=f"watch-{watch['id']}",
        ).start()

    def _run_instruction(self, instruction: str, auto_confirm: bool, watch_id: int) -> None:
        try:
            self.runner(instruction, auto_confirm=auto_confirm, source=f"watch#{watch_id}")
        except Exception:
            self.logger.exception("Watch #%s calistirma hatasi", watch_id)

    def start(self) -> bool:
        if _wd is None or _Observer is None:
            self.logger.warning("watchdog kurulu degil; izleme devre disi (pip install watchdog)")
            return False
        watches = self.db.list_watches(enabled_only=True)
        if not watches:
            self.logger.info("Etkin watch yok")
            return False
        observer = _Observer()
        scheduled = 0
        for watch in watches:
            path = watch["path"]
            if not Path(path).is_dir():
                self.logger.warning("Watch #%s: klasor yok, atlaniyor: %s", watch["id"], path)
                continue
            handler = _WatchHandler(self, watch)
            observer.schedule(handler, path, recursive=bool(watch.get("recursive", 0)))
            scheduled += 1
        if scheduled == 0:
            self.logger.info("Izlenecek gecerli klasor yok")
            return False
        observer.start()
        self._observer = observer
        self.logger.info("%s watch izleniyor", scheduled)
        return True

    def stop(self) -> None:
        if self._observer is not None:
            try:
                self._observer.stop()
                self._observer.join(timeout=5)
            except Exception:
                self.logger.exception("Watcher durdurma hatasi")
            self._observer = None

    def reload(self) -> bool:
        self.stop()
        return self.start()
