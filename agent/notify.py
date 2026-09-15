"""Windows masaustu bildirimleri (toast). winotify yoksa zarifce devre disi."""

from __future__ import annotations

from typing import Any

_Notification: Any = None
try:
    from winotify import Notification

    _Notification = Notification
except ImportError:
    pass


def show_toast(title: str, message: str, duration: str = "short") -> dict:
    """Kisa bir Windows bildirimi gosterir."""
    title = (title or "PC Agent").strip()[:60] or "PC Agent"
    body = (message or "").strip().replace("\n", " ")[:220]
    if duration not in ("short", "long"):
        duration = "short"
    if _Notification is None:
        return {"ok": False, "error": "winotify kurulu degil: pip install winotify"}
    try:
        toast = _Notification(app_id="PC Agent", title=title, msg=body, duration=duration)
        toast.show()
    except Exception as e:
        return {"ok": False, "error": str(e)}
    return {"ok": True, "title": title, "message": body}
