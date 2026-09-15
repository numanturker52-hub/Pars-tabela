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

CLIPBOARD_SENTINEL = "clipboard"


def is_clipboard_watch(watch: dict) -> bool:
    return str(watch.get("path") or "").strip().lower() == CLIPBOARD_SENTINEL


def clipboard_text_matches(patterns_csv: str, text: str) -> bool:
    """Pano metni desenlerden birine uyuyor mu? '*' her seye uyar."""
    patterns = _parse_csv(patterns_csv) or ["*"]
    body = text or ""
    low = body.lower()
    for pat in patterns:
        if pat == "*":
            return True
        if pat.lower() in low:
            return True
        if fnmatch.fnmatch(body, pat) or fnmatch.fnmatch(low, pat.lower()):
            return True
    return False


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


def _default_clipboard_text() -> str | None:
    try:
        from agent.tools.actions import clipboard_read

        result = clipboard_read()
    except Exception:
        return None
    if not result.get("ok"):
        return None
    return str(result.get("content") or "")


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

    def __init__(self, db: Any, runner: Runner, logger: logging.Logger | None = None, on_fire=None):
        self.db = db
        self.runner = runner
        self.logger = logger or logging.getLogger("pc_agent.watcher")
        self.on_fire = on_fire
        self._observer: Any = None
        self._last_fired: dict[int, float] = {}
        self._lock = threading.Lock()
        self._clip_stop = threading.Event()
        self._clip_thread: threading.Thread | None = None
        self._clip_last: str | None = None
        self._clipboard_reader: Callable[[], str | None] = _default_clipboard_text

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
        instruction = (
            watch["instruction"].replace("{path}", src_path).replace("{text}", src_path[:2000])
        )
        auto_confirm = bool(watch.get("auto_confirm", 0))
        if self.on_fire is not None:
            try:
                self.on_fire(watch, src_path, instruction)
            except Exception:
                self.logger.exception("Watch bildirim hatasi")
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
        watches = self.db.list_watches(enabled_only=True)
        files = [w for w in watches if not is_clipboard_watch(w)]
        clips = [w for w in watches if is_clipboard_watch(w)]
        if not files and not clips:
            self.logger.info("Etkin watch yok")
            return False

        scheduled = 0
        if files:
            if _wd is None or _Observer is None:
                self.logger.warning(
                    "watchdog kurulu degil; klasor izleme devre disi (pip install watchdog)"
                )
            else:
                observer = _Observer()
                for watch in files:
                    path = watch["path"]
                    if not Path(path).is_dir():
                        self.logger.warning(
                            "Watch #%s: klasor yok, atlaniyor: %s", watch["id"], path
                        )
                        continue
                    handler = _WatchHandler(self, watch)
                    observer.schedule(handler, path, recursive=bool(watch.get("recursive", 0)))
                    scheduled += 1
                if scheduled:
                    observer.start()
                    self._observer = observer
                else:
                    self.logger.info("Izlenecek gecerli klasor yok")

        if clips:
            self._start_clipboard()

        if scheduled or clips:
            self.logger.info("%s klasor + %s pano izleniyor", scheduled, len(clips))
            return True
        return False

    def _start_clipboard(self) -> None:
        if self._clip_thread and self._clip_thread.is_alive():
            return
        self._clip_stop.clear()
        self._clip_last = None
        self._clip_thread = threading.Thread(
            target=self._clipboard_loop, daemon=True, name="ClipboardWatch"
        )
        self._clip_thread.start()

    def ensure_clipboard(self) -> None:
        """Pano gecmisi icin izlemeyi izleyici olmasa da ac."""
        self._start_clipboard()

    def _clipboard_loop(self) -> None:
        while not self._clip_stop.wait(1.5):
            self.poll_clipboard()

    def poll_clipboard(self) -> None:
        """Tek pano ornegi; testler dogrudan cagirabilir."""
        text = self._clipboard_reader()
        if text is None:
            return
        if self._clip_last is None:
            self._clip_last = text
            return
        if text == self._clip_last:
            return
        self._clip_last = text
        add_clip = getattr(self.db, "add_clip", None)
        if callable(add_clip) and str(text).strip():
            try:
                add_clip(text)
            except Exception:
                self.logger.exception("Pano gecmisi yazilamadi")
        try:
            watches = [w for w in self.db.list_watches(enabled_only=True) if is_clipboard_watch(w)]
        except Exception:
            self.logger.exception("Pano watch listesi okunamadi")
            return
        snippet = text[:2000]
        for watch in watches:
            if not clipboard_text_matches(str(watch.get("patterns") or "*"), text):
                continue
            self.handle_event(watch, snippet)

    def stop(self) -> None:
        self._clip_stop.set()
        if self._clip_thread is not None:
            self._clip_thread.join(timeout=3)
            self._clip_thread = None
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
