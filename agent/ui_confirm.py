from __future__ import annotations

import threading


class ConfirmBridge:
    """Isci thread -> GUI thread onay. X kapatma False doner (deadlock yok)."""

    def __init__(self) -> None:
        self._event = threading.Event()
        self._result: bool | None = None

    def begin(self) -> None:
        self._result = None
        self._event.clear()

    def complete(self, value: bool) -> None:
        self._result = bool(value)
        self._event.set()

    def wait(self, timeout: float | None = None) -> bool:
        self._event.wait(timeout)
        return bool(self._result)
