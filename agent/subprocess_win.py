from __future__ import annotations

import subprocess
import sys


def _no_window_flags() -> int:
    if sys.platform == "win32":
        return subprocess.CREATE_NO_WINDOW  # type: ignore[attr-defined]
    return 0


def run_hidden(*popenargs, **kwargs):
    """Windows'ta konsol penceresi acmadan subprocess.run."""
    if sys.platform == "win32" and "creationflags" not in kwargs:
        kwargs["creationflags"] = _no_window_flags()
    return subprocess.run(*popenargs, **kwargs)


def popen_hidden(*popenargs, **kwargs):
    """Windows'ta konsol penceresi acmadan subprocess.Popen."""
    if sys.platform == "win32" and "creationflags" not in kwargs:
        kwargs["creationflags"] = _no_window_flags()
    return subprocess.Popen(*popenargs, **kwargs)
