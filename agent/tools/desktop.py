"""Masaustu GUI otomasyonu: fare, klavye ve pencere yonetimi.

pyautogui (fare/klavye) ve pygetwindow (pencereler) kullanir. Bu araclar
etkilesimli oldugundan orchestrator onay ister (bkz. safety.check_tool).
"""

from __future__ import annotations

import time
from typing import Any

_pg: Any = None
try:
    import pyautogui as _pyautogui

    _pyautogui.FAILSAFE = True
    _pg = _pyautogui
except Exception:  # pyautogui import ortam (DISPLAY vb.) hatalari
    pass

_gw: Any = None
try:
    import pygetwindow as _pygetwindow

    _gw = _pygetwindow
except Exception:
    pass

_VALID_BUTTONS = frozenset({"left", "right", "middle"})


def _need_pyautogui() -> dict | None:
    if _pg is None:
        return {"ok": False, "error": "pyautogui kurulu degil: pip install pyautogui"}
    return None


def _need_pygetwindow() -> dict | None:
    if _gw is None:
        return {"ok": False, "error": "pygetwindow kurulu degil: pip install pygetwindow"}
    return None


def get_screen_size() -> dict:
    err = _need_pyautogui()
    if err:
        return err
    w, h = _pg.size()
    return {"ok": True, "width": int(w), "height": int(h)}


def get_mouse_position() -> dict:
    err = _need_pyautogui()
    if err:
        return err
    x, y = _pg.position()
    return {"ok": True, "x": int(x), "y": int(y)}


def mouse_move(x: int, y: int, duration: float = 0.2) -> dict:
    err = _need_pyautogui()
    if err:
        return err
    try:
        _pg.moveTo(int(x), int(y), duration=max(0.0, float(duration)))
    except Exception as e:
        return {"ok": False, "error": str(e)}
    return {"ok": True, "x": int(x), "y": int(y)}


def mouse_click(
    x: int | None = None,
    y: int | None = None,
    button: str = "left",
    clicks: int = 1,
) -> dict:
    err = _need_pyautogui()
    if err:
        return err
    if button not in _VALID_BUTTONS:
        return {"ok": False, "error": f"Gecersiz dugme: {button}"}
    clicks = max(1, min(int(clicks), 3))
    try:
        if x is not None and y is not None:
            _pg.click(x=int(x), y=int(y), clicks=clicks, button=button)
        else:
            _pg.click(clicks=clicks, button=button)
    except Exception as e:
        return {"ok": False, "error": str(e)}
    return {"ok": True, "button": button, "clicks": clicks, "x": x, "y": y}


def mouse_scroll(amount: int) -> dict:
    err = _need_pyautogui()
    if err:
        return err
    try:
        _pg.scroll(int(amount))
    except Exception as e:
        return {"ok": False, "error": str(e)}
    return {"ok": True, "amount": int(amount)}


def type_text(text: str, interval: float = 0.02) -> dict:
    err = _need_pyautogui()
    if err:
        return err
    try:
        _pg.write(str(text), interval=max(0.0, float(interval)))
    except Exception as e:
        return {"ok": False, "error": str(e)}
    return {"ok": True, "length": len(text)}


def press_keys(keys: str) -> dict:
    """'enter' tek tus; 'ctrl+c' kombinasyon (hotkey); 'a,b,c' sirali."""
    err = _need_pyautogui()
    if err:
        return err
    combo = str(keys).strip().lower()
    try:
        if "+" in combo:
            parts = [k.strip() for k in combo.split("+") if k.strip()]
            _pg.hotkey(*parts)
        elif "," in combo:
            for k in (k.strip() for k in combo.split(",") if k.strip()):
                _pg.press(k)
        else:
            _pg.press(combo)
    except Exception as e:
        return {"ok": False, "error": str(e)}
    return {"ok": True, "keys": combo}


def start_menu_search(query: str) -> dict:
    """Win+S ile Baslat aramasi, metin yaz, Enter."""
    q = (query or "").strip()
    if not q:
        return {"ok": False, "error": "Bos arama", "error_code": "empty_query"}
    opened = press_keys("win+s")
    if not opened.get("ok"):
        return opened
    time.sleep(0.4)
    typed = type_text(q)
    if not typed.get("ok"):
        return typed
    time.sleep(0.25)
    entered = press_keys("enter")
    if not entered.get("ok"):
        return entered
    return {"ok": True, "searched": q}


def _window_summary(win: Any) -> dict:
    try:
        box = win.box
        return {
            "title": win.title,
            "left": box.left,
            "top": box.top,
            "width": box.width,
            "height": box.height,
            "active": bool(getattr(win, "isActive", False)),
        }
    except Exception:
        return {"title": getattr(win, "title", "")}


def list_windows() -> dict:
    err = _need_pygetwindow()
    if err:
        return err
    wins = [w for w in _gw.getAllWindows() if (w.title or "").strip()]
    return {"ok": True, "count": len(wins), "windows": [_window_summary(w) for w in wins]}


def _find_window(title: str) -> Any:
    matches = _gw.getWindowsWithTitle(title)
    if matches:
        return matches[0]
    low = title.lower()
    for w in _gw.getAllWindows():
        if low in (w.title or "").lower():
            return w
    return None


def activate_window(title: str) -> dict:
    err = _need_pygetwindow()
    if err:
        return err
    win = _find_window(title)
    if win is None:
        return {"ok": False, "error": f"Pencere bulunamadi: {title}"}
    try:
        if win.isMinimized:
            win.restore()
        win.activate()
    except Exception as e:
        return {"ok": False, "error": str(e)}
    return {"ok": True, "window": _window_summary(win)}


def move_window(title: str, x: int, y: int) -> dict:
    err = _need_pygetwindow()
    if err:
        return err
    win = _find_window(title)
    if win is None:
        return {"ok": False, "error": f"Pencere bulunamadi: {title}"}
    try:
        win.moveTo(int(x), int(y))
    except Exception as e:
        return {"ok": False, "error": str(e)}
    return {"ok": True, "window": _window_summary(win)}


def resize_window(title: str, width: int, height: int) -> dict:
    err = _need_pygetwindow()
    if err:
        return err
    win = _find_window(title)
    if win is None:
        return {"ok": False, "error": f"Pencere bulunamadi: {title}"}
    try:
        win.resizeTo(int(width), int(height))
    except Exception as e:
        return {"ok": False, "error": str(e)}
    return {"ok": True, "window": _window_summary(win)}


def window_action(title: str, action: str) -> dict:
    """minimize | maximize | restore | close"""
    err = _need_pygetwindow()
    if err:
        return err
    win = _find_window(title)
    if win is None:
        return {"ok": False, "error": f"Pencere bulunamadi: {title}"}
    act = (action or "").strip().lower()
    fn = {
        "minimize": getattr(win, "minimize", None),
        "maximize": getattr(win, "maximize", None),
        "restore": getattr(win, "restore", None),
        "close": getattr(win, "close", None),
    }.get(act)
    if fn is None:
        return {"ok": False, "error": f"Gecersiz eylem: {action}"}
    try:
        fn()
    except Exception as e:
        return {"ok": False, "error": str(e)}
    return {"ok": True, "action": act, "title": title}


def minimize_all_windows() -> dict:
    """Acik pencereleri kucult (masaustusunu goster)."""
    err = _need_pygetwindow()
    if err:
        return err
    n = 0
    for w in _gw.getAllWindows():
        if not (w.title or "").strip():
            continue
        try:
            w.minimize()
            n += 1
        except Exception:
            continue
    return {"ok": True, "minimized": n}
