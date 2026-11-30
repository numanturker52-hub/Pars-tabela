"""Oturum, ses, medya ve pano. Yamali isimler actions modulunden okunur."""

from __future__ import annotations

import base64
import json

from agent.act_words import _BRIGHT_ACT, _MEDIA_ACT, _VOLUME_ACT, _map_act
from agent.coerce import clamp_int


def _host():
    import agent.tools.actions as actions

    return actions


def lock_workstation() -> dict:
    """Windows oturumunu kilitle (Win+L)."""
    try:
        import ctypes

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        lock = getattr(user32, "LockWorkStation", None) if user32 is not None else None
        if lock is None:
            return _host()._fail("unsupported", "Oturum kilitleme yalnizca Windows")
        if not lock():
            return _host()._fail("lock_failed", "Kilitleme basarisiz")
        return {"ok": True, "locked": True}
    except Exception as e:
        return _host()._fail("lock_failed", str(e))


def sleep_workstation() -> dict:
    """Bilgisayari uykuya al (onay gerektirir)."""
    try:
        import ctypes

        powrprof = getattr(getattr(ctypes, "windll", None), "powrprof", None)
        suspend = getattr(powrprof, "SetSuspendState", None) if powrprof is not None else None
        if suspend is None:
            return _host()._fail("unsupported", "Uyku yalnizca Windows")
        if not suspend(False, True, False):
            return _host()._fail("sleep_failed", "Uyku basarisiz")
        return {"ok": True, "sleeping": True}
    except Exception as e:
        return _host()._fail("sleep_failed", str(e))


def hibernate_workstation() -> dict:
    """Bilgisayari hazirda beklet (onay gerektirir)."""
    try:
        import ctypes

        powrprof = getattr(getattr(ctypes, "windll", None), "powrprof", None)
        suspend = getattr(powrprof, "SetSuspendState", None) if powrprof is not None else None
        if suspend is None:
            return _host()._fail("unsupported", "Hazirda bekle yalnizca Windows")
        if not suspend(True, True, False):
            return _host()._fail("hibernate_failed", "Hazirda bekle basarisiz")
        return {"ok": True, "hibernating": True}
    except Exception as e:
        return _host()._fail("hibernate_failed", str(e))


def monitor_off() -> dict:
    """Ekrani kapat (fare/tus ile acilir)."""
    try:
        import ctypes

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        send = getattr(user32, "SendMessageW", None) if user32 is not None else None
        if send is None:
            return _host()._fail("unsupported", "Ekran kapatma yalnizca Windows")
        send(0xFFFF, 0x0112, 0xF170, 2)
        return {"ok": True, "monitor_off": True}
    except Exception as e:
        return _host()._fail("monitor_failed", str(e))


_SHUTDOWN_DELAY = 60


def _run_shutdown(args: list[str]) -> dict:
    try:
        proc = _host().run_hidden(["shutdown", *args], capture_output=True, timeout=15)
    except Exception as e:
        return _host()._fail("shutdown_failed", str(e))
    enc = _host()._console_encoding()
    stdout = (proc.stdout or b"").decode(enc, errors="replace")
    stderr = (proc.stderr or b"").decode(enc, errors="replace")
    if proc.returncode not in (0, 1116):
        return _host()._fail(
            "shutdown_failed",
            (stderr or stdout or f"exit {proc.returncode}").strip()[:400],
        )
    return {"ok": True, "exit_code": proc.returncode}


def shutdown_workstation() -> dict:
    """Bilgisayari kapat (onay, 60 sn)."""
    r = _run_shutdown(["/s", "/t", str(_SHUTDOWN_DELAY)])
    if not r.get("ok"):
        return r
    return {"ok": True, "shutting_down": True, "delay": _SHUTDOWN_DELAY}


def restart_workstation() -> dict:
    """Bilgisayari yeniden baslat (onay, 60 sn)."""
    r = _run_shutdown(["/r", "/t", str(_SHUTDOWN_DELAY)])
    if not r.get("ok"):
        return r
    return {"ok": True, "restarting": True, "delay": _SHUTDOWN_DELAY}


def abort_shutdown() -> dict:
    """Bekleyen kapatma/yeniden baslatmayi iptal et."""
    r = _run_shutdown(["/a"])
    if not r.get("ok"):
        return r
    return {"ok": True, "shutdown_aborted": True}


_VK_VOLUME_MUTE = 0xAD


_VK_VOLUME_DOWN = 0xAE


_VK_VOLUME_UP = 0xAF


_VK_MEDIA_NEXT = 0xB0


_VK_MEDIA_PREV = 0xB1


_VK_MEDIA_STOP = 0xB2


_VK_MEDIA_PLAY = 0xB3


_KEYEVENTF_EXTENDEDKEY = 0x0001


_KEYEVENTF_KEYUP = 0x0002


def _send_vk(vk: int) -> str | None:
    try:
        import ctypes

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        keybd = getattr(user32, "keybd_event", None) if user32 is not None else None
        if keybd is None:
            return "Medya tuslari yalnizca Windows"
        keybd(vk, 0, _KEYEVENTF_EXTENDEDKEY, 0)
        keybd(vk, 0, _KEYEVENTF_EXTENDEDKEY | _KEYEVENTF_KEYUP, 0)
        return None
    except Exception as e:
        return str(e)


def _guid(d1: int, d2: int, d3: int, d4: tuple[int, ...]):
    import ctypes

    class GUID(ctypes.Structure):
        _fields_ = [
            ("Data1", ctypes.c_uint32),
            ("Data2", ctypes.c_uint16),
            ("Data3", ctypes.c_uint16),
            ("Data4", ctypes.c_ubyte * 8),
        ]

    g = GUID()
    g.Data1 = d1
    g.Data2 = d2
    g.Data3 = d3
    for i, b in enumerate(d4):
        g.Data4[i] = b
    return g


def _com_method(this: object, index: int, restype, *argtypes):
    import ctypes

    ptr = ctypes.cast(this, ctypes.POINTER(ctypes.c_void_p))  # type: ignore[arg-type]
    vtbl = ctypes.cast(ptr[0], ctypes.POINTER(ctypes.c_void_p))
    return ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)(vtbl[index])


def _endpoint_volume():
    """(volume_iface, release_fn) veya (None, hata)."""
    import ctypes

    ole32 = getattr(getattr(ctypes, "windll", None), "ole32", None)
    if ole32 is None:
        return None, "Ses yalnizca Windows"
    clsid = _guid(0xBCDE0395, 0xE52F, 0x467C, (0x8E, 0x3D, 0xC4, 0x57, 0x92, 0x91, 0x69, 0x2E))
    iid_enum = _guid(0xA95664D2, 0x9614, 0x4F35, (0xA7, 0x46, 0xDE, 0x8D, 0xB6, 0x36, 0x17, 0xE6))
    iid_vol = _guid(0x5CDF2C82, 0x841E, 0x4546, (0x97, 0x22, 0x0C, 0xF7, 0x40, 0x78, 0x22, 0x9A))
    ole32.CoInitialize(None)
    enumerator = ctypes.c_void_p()
    hr = ole32.CoCreateInstance(
        ctypes.byref(clsid),
        None,
        1,
        ctypes.byref(iid_enum),
        ctypes.byref(enumerator),
    )
    if hr < 0 or not enumerator:
        return None, "Ses aygiti yok"
    device = ctypes.c_void_p()
    get_default = _com_method(
        enumerator,
        4,
        ctypes.HRESULT,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.POINTER(ctypes.c_void_p),
    )
    hr = get_default(enumerator, 0, 0, ctypes.byref(device))
    if hr < 0 or not device:
        _com_method(enumerator, 2, ctypes.c_ulong)(enumerator)
        return None, "Varsayilan hoparlor yok"
    volume = ctypes.c_void_p()
    activate = _com_method(
        device,
        3,
        ctypes.HRESULT,
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_void_p),
    )
    hr = activate(device, ctypes.byref(iid_vol), 1, None, ctypes.byref(volume))
    _com_method(device, 2, ctypes.c_ulong)(device)
    _com_method(enumerator, 2, ctypes.c_ulong)(enumerator)
    if hr < 0 or not volume:
        return None, "Ses kontrolu acilamadi"

    def _release() -> None:
        _com_method(volume, 2, ctypes.c_ulong)(volume)

    return volume, _release


def _mute_get() -> bool | None:
    import ctypes

    try:
        volume, rel = _endpoint_volume()
        if volume is None:
            return None
        try:
            muted = ctypes.c_int()
            get_mute = _com_method(volume, 15, ctypes.HRESULT, ctypes.POINTER(ctypes.c_int))
            hr = get_mute(volume, ctypes.byref(muted))
            if hr < 0:
                return None
            return bool(muted.value)
        finally:
            if callable(rel):
                rel()
    except Exception:
        return None


def _mute_set(muted: bool) -> str | None:
    import ctypes

    try:
        volume, rel = _endpoint_volume()
        if volume is None:
            return str(rel) if isinstance(rel, str) else "Ses aygiti yok"
        try:
            set_mute = _com_method(
                volume,
                14,
                ctypes.HRESULT,
                ctypes.c_int,
                ctypes.c_void_p,
            )
            hr = set_mute(volume, 1 if muted else 0, None)
            if hr < 0:
                return "Ses kilitlenemedi"
            return None
        finally:
            if callable(rel):
                rel()
    except Exception as e:
        return str(e)


def volume_control(action: str, steps: int = 5) -> dict:
    """mute / unmute / toggle / get / up / down — mute Core Audio, seviye tus."""
    act = _map_act(action, _VOLUME_ACT, default="mute")
    steps_n = clamp_int(steps, default=5, lo=1, hi=50)
    if act in {"get", "toggle", "mute", "unmute"}:
        result = _host()._bool_radio(
            action,
            getter=_host()._mute_get,
            setter=_host()._mute_set,
            result_key="volume",
            unread="Ses durumu okunamadi",
            invalid="Gecersiz ses eylemi: {action}",
            prepared={"mute": "on", "unmute": "off"}.get(act, act),
            skip_same=True,
            on_label="mute",
            off_label="unmute",
        )
        if act == "get" and result.get("ok"):
            result["read"] = True
        return result
    def _tap(vk: int) -> dict | None:
        err = _send_vk(vk)
        if err:
            return _host()._fail("unsupported", err)
        return None

    return _host()._choice_radio(
        action,
        choices={"up": _VK_VOLUME_UP, "down": _VK_VOLUME_DOWN},
        setter=_tap,
        result_key="volume",
        invalid="Gecersiz ses eylemi: {action}",
        prepared=act,
        extra={"steps": steps_n},
        repeat=steps_n,
    )


def media_control(action: str) -> dict:
    """next / prev / stop / play — Windows medya tuslari."""
    act = _map_act(action, _MEDIA_ACT, default="play")

    def _apply(vk: int) -> dict | None:
        err = _send_vk(vk)
        if err:
            return _host()._fail("unsupported", err)
        return None

    return _host()._choice_radio(
        action,
        choices={
            "next": _VK_MEDIA_NEXT,
            "prev": _VK_MEDIA_PREV,
            "stop": _VK_MEDIA_STOP,
            "play": _VK_MEDIA_PLAY,
        },
        setter=_apply,
        result_key="media",
        invalid="Gecersiz medya eylemi: {action}",
        prepared=act,
    )


def _brightness_current() -> int | None:
    r = _host().run_powershell(
        "Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness | "
        "Select-Object CurrentBrightness | ConvertTo-Json"
    )
    if not r.get("ok"):
        return None
    raw = (r.get("stdout") or "").strip()
    if not raw or raw in {"null", "[]"}:
        return None
    try:
        data = json.loads(raw)
        row = data[0] if isinstance(data, list) else data
        if not isinstance(row, dict):
            return None
        val = row.get("CurrentBrightness")
        if val is None:
            return None
        return clamp_int(val, default=0, lo=0, hi=100)
    except json.JSONDecodeError:
        return None


def brightness_control(action: str, percent: int = 50) -> dict:
    """up / down / set / get — dizustu ekran parlakligi (WMI)."""
    act = _map_act(action, _BRIGHT_ACT, default="get")

    def _set(level: int) -> str | None:
        written = _host().run_powershell(
            "(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods)"
            f".WmiSetBrightness(1,{level})"
        )
        if not written.get("ok"):
            return written.get("error") or written.get("stderr") or "Parlaklik ayarlanamadi"
        return None

    result = _host()._level_radio(
        action,
        getter=_brightness_current,
        setter=_set,
        result_key="brightness",
        unread="Parlaklik okunamadi (masaüstü ekran)",
        invalid="Gecersiz parlaklik eylemi: {action}",
        missing=50,
        set_value=percent,
        prepared=act,
    )
    if act == "get" and result.get("ok"):
        result["read"] = True
    return result


def clipboard_read() -> dict:
    r = _host().run_powershell("Get-Clipboard -Raw")
    if r.get("ok"):
        r["content"] = r.get("stdout", "")
    return r


def read_selection() -> dict:
    """Aktif penceredeki secimi panoya kopyalayip okur."""
    from agent.tools.desktop import press_keys

    copied = press_keys("ctrl+c")
    if not copied.get("ok"):
        return copied
    _host().time.sleep(0.2)
    clip = _host().clipboard_read()
    if clip.get("ok"):
        clip["from_selection"] = True
    return clip


def clipboard_write(text: str) -> dict:
    """Kullanici metnini komut dizesine gommeden panoya yazar."""
    b64 = base64.b64encode((text or "").encode("utf-8")).decode("ascii")
    cmd = (
        "Set-Clipboard -Value "
        f"([Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{b64}')))"
    )
    return _host().run_powershell(cmd)
