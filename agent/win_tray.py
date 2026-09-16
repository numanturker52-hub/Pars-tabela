"""Windows tepsi ikonu + global kisayol. Bagimlilik yok; ctypes."""

from __future__ import annotations

import ctypes
import sys
import threading
from collections.abc import Callable
from ctypes import wintypes
from typing import Any

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

_VK: dict[str, int] = {ch: ord(ch.upper()) for ch in "abcdefghijklmnopqrstuvwxyz"}
_VK.update({str(d): 0x30 + d for d in range(10)})
_VK.update({f"f{i}": 0x6F + i for i in range(1, 13)})
_VK["space"] = 0x20
_VK["esc"] = 0x1B
_VK["escape"] = 0x1B

_MOD: dict[str, int] = {
    "ctrl": MOD_CONTROL,
    "control": MOD_CONTROL,
    "alt": MOD_ALT,
    "shift": MOD_SHIFT,
    "win": MOD_WIN,
    "windows": MOD_WIN,
}

_HOTKEY_ID = 1
_TRAY_ID = 1
WM_HOTKEY = 0x0312
WM_APP = 0x8000
WM_TRAY = WM_APP + 1
WM_LBUTTONUP = 0x0202
WM_LBUTTONDBLCLK = 0x0203
WM_RBUTTONUP = 0x0205
WM_DESTROY = 0x0002
WM_CLOSE = 0x0010
WM_COMMAND = 0x0111
WM_QUIT = 0x0012
WS_POPUP = 0x80000000
NIM_ADD = 0
NIM_DELETE = 2
NIF_MESSAGE = 0x00000001
NIF_ICON = 0x00000002
NIF_TIP = 0x00000004
IDI_APPLICATION = 32512
MF_STRING = 0x0000
TPM_RIGHTBUTTON = 0x0002
ID_SHOW = 1
ID_HIDE = 2
ID_QUIT = 3
LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(
    LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
)


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("hWnd", wintypes.HWND),
        ("uID", wintypes.UINT),
        ("uFlags", wintypes.UINT),
        ("uCallbackMessage", wintypes.UINT),
        ("hIcon", wintypes.HICON),
        ("szTip", wintypes.WCHAR * 128),
    ]


class WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style", wintypes.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HANDLE),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
    ]


class POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("message", wintypes.UINT),
        ("wParam", wintypes.WPARAM),
        ("lParam", wintypes.LPARAM),
        ("time", wintypes.DWORD),
        ("pt", POINT),
    ]


def parse_hotkey(spec: str) -> tuple[int, int] | None:
    """'ctrl+alt+a' -> (modifiers, vk). Gecersizse None."""
    parts = [p.strip().lower() for p in (spec or "").replace("-", "+").split("+") if p.strip()]
    if len(parts) < 2:
        return None
    key = parts[-1]
    vk = _VK.get(key)
    if vk is None:
        return None
    mods = 0
    for part in parts[:-1]:
        bit = _MOD.get(part)
        if bit is None:
            return None
        mods |= bit
    if mods == 0:
        return None
    return mods | MOD_NOREPEAT, vk


def format_hotkey(spec: str) -> str:
    parsed = parse_hotkey(spec)
    if parsed is None:
        return (spec or "").strip() or "Ctrl+Alt+A"
    pretty = {
        "ctrl": "Ctrl",
        "control": "Ctrl",
        "alt": "Alt",
        "shift": "Shift",
        "win": "Win",
        "windows": "Win",
    }
    labels = []
    raw = [p.strip().lower() for p in spec.replace("-", "+").split("+") if p.strip()]
    for part in raw[:-1]:
        labels.append(pretty.get(part, part.title()))
    labels.append(raw[-1].upper())
    return "+".join(labels)


def supported() -> bool:
    return sys.platform == "win32"


class TrayHost:
    """Tepsi ikonu + global kisayol. Tk isleri marshal uzerinden."""

    def __init__(
        self,
        *,
        hotkey: str = "ctrl+alt+a",
        tooltip: str = "PC Agent",
        marshal: Callable[[Callable[[], None]], Any],
        on_toggle: Callable[[], None],
        on_show: Callable[[], None],
        on_hide: Callable[[], None],
        on_quit: Callable[[], None],
    ) -> None:
        self.hotkey = hotkey
        self.tooltip = tooltip[:120]
        self._marshal = marshal
        self._on_toggle = on_toggle
        self._on_show = on_show
        self._on_hide = on_hide
        self._on_quit = on_quit
        self.running = False
        self.hotkey_ok = False
        self._thread: threading.Thread | None = None
        self._hwnd: Any = None
        self._wndproc: Any = None
        self._class_name = "PCAgentTrayHost"
        self._tid = 0
        self._ready = threading.Event()

    def start(self) -> bool:
        if self.running or not supported():
            return self.running
        self._thread = threading.Thread(target=self._loop, name="pc-agent-tray", daemon=True)
        self._thread.start()
        self._ready.wait(timeout=4)
        return self.running

    def stop(self) -> None:
        if not self.running and self._thread is None:
            return
        user32 = ctypes.windll.user32
        hwnd = self._hwnd
        if hwnd:
            user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
        elif self._tid:
            user32.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)
        if self._thread is not None:
            self._thread.join(timeout=3)
        self.running = False
        self._hwnd = None
        self._thread = None

    def _loop(self) -> None:
        try:
            self._run()
        except Exception:
            self.running = False
            self._ready.set()

    def _run(self) -> None:
        user32 = ctypes.windll.user32
        user32.CreateWindowExW.restype = wintypes.HWND
        user32.DefWindowProcW.restype = LRESULT
        user32.GetModuleHandleW.restype = wintypes.HINSTANCE
        user32.LoadIconW.restype = wintypes.HICON
        parsed = parse_hotkey(self.hotkey)
        self._tid = int(ctypes.windll.kernel32.GetCurrentThreadId())
        self._wndproc = WNDPROC(self._dispatch)
        inst = user32.GetModuleHandleW(None)
        wc = WNDCLASSW()
        wc.lpfnWndProc = self._wndproc
        wc.hInstance = inst
        wc.lpszClassName = self._class_name
        user32.RegisterClassW(ctypes.byref(wc))
        hwnd = user32.CreateWindowExW(
            0,
            self._class_name,
            "PCAgentTray",
            WS_POPUP,
            0,
            0,
            0,
            0,
            None,
            None,
            inst,
            None,
        )
        if not hwnd:
            self._ready.set()
            return
        self._hwnd = hwnd
        if parsed is not None:
            mods, vk = parsed
            self.hotkey_ok = bool(user32.RegisterHotKey(hwnd, _HOTKEY_ID, mods, vk))
        self._add_icon(hwnd)
        self.running = True
        self._ready.set()
        msg = MSG()
        while True:
            ret = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
            if ret == 0 or ret == -1:
                break
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
        self._cleanup(hwnd)
        self.running = False

    def _add_icon(self, hwnd: Any) -> None:
        user32 = ctypes.windll.user32
        shell32 = ctypes.windll.shell32
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = hwnd
        nid.uID = _TRAY_ID
        nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        nid.uCallbackMessage = WM_TRAY
        nid.hIcon = user32.LoadIconW(None, ctypes.c_void_p(IDI_APPLICATION))
        nid.szTip = self.tooltip
        shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid))

    def _cleanup(self, hwnd: Any) -> None:
        user32 = ctypes.windll.user32
        shell32 = ctypes.windll.shell32
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = hwnd
        nid.uID = _TRAY_ID
        shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(nid))
        user32.UnregisterHotKey(hwnd, _HOTKEY_ID)
        user32.DestroyWindow(hwnd)
        user32.UnregisterClassW(self._class_name, None)

    def _dispatch(self, hwnd: Any, msg: int, wparam: int, lparam: int) -> int:
        user32 = ctypes.windll.user32
        if msg == WM_HOTKEY and int(wparam) == _HOTKEY_ID:
            self._marshal(self._on_toggle)
            return 0
        if msg == WM_TRAY:
            event = int(lparam) & 0xFFFF
            if event in (WM_LBUTTONUP, WM_LBUTTONDBLCLK):
                self._marshal(self._on_show)
                return 0
            if event == WM_RBUTTONUP:
                self._popup(hwnd)
                return 0
        if msg == WM_COMMAND:
            cmd = int(wparam) & 0xFFFF
            if cmd == ID_SHOW:
                self._marshal(self._on_show)
            elif cmd == ID_HIDE:
                self._marshal(self._on_hide)
            elif cmd == ID_QUIT:
                self._marshal(self._on_quit)
            return 0
        if msg == WM_CLOSE:
            user32.PostQuitMessage(0)
            return 0
        if msg == WM_DESTROY:
            user32.PostQuitMessage(0)
            return 0
        return int(user32.DefWindowProcW(hwnd, msg, wparam, lparam))

    def _popup(self, hwnd: Any) -> None:
        user32 = ctypes.windll.user32
        pt = POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        menu = user32.CreatePopupMenu()
        user32.AppendMenuW(menu, MF_STRING, ID_SHOW, "Goster")
        user32.AppendMenuW(menu, MF_STRING, ID_HIDE, "Gizle")
        user32.AppendMenuW(menu, MF_STRING, ID_QUIT, "Cikis")
        user32.SetForegroundWindow(hwnd)
        user32.TrackPopupMenu(menu, TPM_RIGHTBUTTON, pt.x, pt.y, 0, hwnd, None)
        user32.DestroyMenu(menu)
