from __future__ import annotations

import threading

from agent.handsfree import parse_confirm_speech


class ConfirmBridge:
    """Isci thread -> GUI thread onay. X kapatma False doner (deadlock yok)."""

    def __init__(self) -> None:
        self._event = threading.Event()
        self._lock = threading.Lock()
        self._result: bool | None = None
        self._active = False

    def begin(self) -> None:
        with self._lock:
            self._result = None
            self._active = True
            self._event.clear()

    def complete(self, value: bool) -> bool:
        """Ilk cagri kazanir (ses / yazi / dialog). True = bu cagri sonucu yazdi."""
        with self._lock:
            if not self._active or self._event.is_set():
                return False
            self._result = bool(value)
            self._event.set()
            return True

    def is_pending(self) -> bool:
        """Yalnizca begin() sonrasi, henuz cevap yokken True."""
        with self._lock:
            return self._active and not self._event.is_set()

    def wait(self, timeout: float | None = None) -> bool:
        self._event.wait(timeout)
        with self._lock:
            self._active = False
            return bool(self._result)


def try_typed_confirm(bridge: ConfirmBridge, text: str) -> bool | None:
    """Yazili evet/hayir. None = onay cumlesi degil (bridge dokunulmaz)."""
    if not bridge.is_pending():
        return None
    ans = parse_confirm_speech(text)
    if ans is None:
        return None
    if not bridge.complete(ans):
        return None
    return ans
