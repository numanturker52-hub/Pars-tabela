"""Kayit, SPI ve aygit ayarlari. Yamali isimler actions modulunden okunur."""

from __future__ import annotations

import json
import re
from collections.abc import Callable

from agent.act_words import (
    _PLAYBACK_ACT,
    _THEME_ACT,
    _THEME_ALLOW,
    _WIFI_ACT,
    A11Y_OFF,
    A11Y_ON,
    BT_OFF,
    BT_ON,
    EXPL_OFF,
    EXPL_ON,
    FOCUS_OFF,
    FOCUS_ON,
    IDLE_DEFAULT_WORDS,
    IDLE_NEVER_WORDS,
    PLAIN_OFF,
    PLAIN_ON,
    PRIV_OFF,
    PRIV_ON,
    TASK_OFF,
    TASK_ON,
    _act,
    _map_act,
    _radio_act,
)


def _host():
    import agent.tools.actions as actions

    return actions


def wifi_status() -> dict:
    """Wi-Fi / ag baglantisi (salt okunur)."""
    r = _host().run_powershell(
        "Get-NetAdapter | Where-Object Name -Match 'Wi-Fi|WiFi|WLAN' | "
        "Select-Object Name,Status,LinkSpeed | ConvertTo-Json"
    )
    if not r.get("ok"):
        return r
    raw = (r.get("stdout") or "").strip()
    adapters: list[dict] = []
    if raw and raw not in {"null", "[]"}:
        try:
            data = json.loads(raw)
            rows = data if isinstance(data, list) else [data]
            for row in rows:
                if not isinstance(row, dict):
                    continue
                adapters.append(
                    {
                        "name": row.get("Name") or "",
                        "status": row.get("Status") or "",
                        "speed": str(row.get("LinkSpeed") or ""),
                    }
                )
        except json.JSONDecodeError:
            return {"ok": True, "connected": False, "adapters": [], "raw": raw[:500]}
    connected = any(str(a.get("status") or "").lower() == "up" for a in adapters)
    return {"ok": True, "connected": connected, "adapters": adapters}


_THEME_KEY = r"HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Themes\Personalize"


def _theme_get_light() -> int | None:
    r = _host().run_powershell(
        f"Get-ItemProperty -Path {_THEME_KEY} | "
        "Select-Object AppsUseLightTheme,SystemUsesLightTheme | ConvertTo-Json"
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
        val = row.get("AppsUseLightTheme")
        if val is None:
            val = row.get("SystemUsesLightTheme")
        if val is None:
            return None
        return 1 if int(val) else 0
    except (json.JSONDecodeError, TypeError, ValueError):
        return None


def theme_control(action: str) -> dict:
    """dark / light / toggle / get — Windows uygulama+sistem temasi."""
    act = _act(action, _THEME_ACT, default="get", allow=_THEME_ALLOW)
    if act is None:
        return _host()._fail("invalid_action", f"Gecersiz tema eylemi: {action}")

    def _light() -> bool | None:
        cur = _theme_get_light()
        if cur is None:
            return None
        return bool(cur)

    def _apply(on: bool) -> str | None:
        light = 1 if on else 0
        for name in ("AppsUseLightTheme", "SystemUsesLightTheme"):
            written = _host().run_powershell(
                f"Set-ItemProperty -Path {_THEME_KEY} -Name {name} -Value {light}"
            )
            if not written.get("ok"):
                return written.get("error") or written.get("stderr") or "Tema ayarlanamadi"
        return None

    result = _host()._bool_radio(
        action,
        getter=_light,
        setter=_apply,
        result_key="theme",
        unread="Tema okunamadi",
        invalid="Gecersiz tema eylemi: {action}",
        prepared=act,
        on_label="light",
        off_label="dark",
    )
    if act == "get" and result.get("ok"):
        result["read"] = True
    return result


def _netsh(args: list[str]) -> dict:
    try:
        proc = _host().run_hidden(["netsh", *args], capture_output=True, timeout=20)
    except Exception as e:
        return _host()._fail("wifi_failed", str(e))
    enc = _host()._console_encoding()
    stdout = (proc.stdout or b"").decode(enc, errors="replace")
    stderr = (proc.stderr or b"").decode(enc, errors="replace")
    if proc.returncode != 0:
        return _host()._fail(
            "wifi_failed",
            (stderr or stdout or f"exit {proc.returncode}").strip()[:400],
        )
    return {"ok": True, "stdout": stdout, "exit_code": proc.returncode}


def _wifi_profiles(raw: str) -> list[str]:
    names: list[str] = []
    for line in (raw or "").splitlines():
        low = line.lower()
        if ":" not in line:
            continue
        if "profile" not in low and "profil" not in low:
            continue
        if "information" in low or "bilgi" in low:
            continue
        name = line.split(":", 1)[1].strip()
        if name:
            names.append(name)
    return names


ADMIN_MESSAGE = "Bu islem icin yonetici gerekir"


ADMIN_WRITES: tuple[tuple[str, str], ...] = (
    ("wifi_control", "on/off"),
    ("bluetooth_control", "on/off/toggle"),
    ("airplane_control", "on/off/toggle"),
    ("touchpad_control", "on/off/toggle"),
    ("touchscreen_control", "on/off/toggle"),
    ("hotspot_control", "on/off/toggle"),
    ("metered_control", "on/off/toggle"),
)


_ADMIN_HINTS = (
    "access is denied",
    "access denied",
    "erisim engellendi",
    "erişim engellendi",
    "requires elevation",
    "yukseltme gerektir",
    "yükseltme gerektir",
    "unauthorizedaccess",
    "registry access is not allowed",
    "erisimine izin verilmiyor",
    "erişimine izin verilmiyor",
    "80070005",
    "yeterli ayricaliga",
    "yeterli ayrıcalığa",
    "administrator privilege",
    "yonetici olarak",
    "yönetici olarak",
)


def _is_admin_denial(raw: str | None) -> bool:
    text = (raw or "").lower()
    return any(hint in text for hint in _ADMIN_HINTS)


def _fail_admin(raw: str | None, fallback: str) -> dict:
    """Izin reddi admin_required; diger yazma hatasi unsupported."""
    if _is_admin_denial(raw):
        return _host()._fail("admin_required", ADMIN_MESSAGE)
    text = (raw or "").strip() or fallback
    return _host()._fail("unsupported", text)


def _wifi_radio_set(on: bool) -> dict:
    listed = _host().wifi_status()
    if not listed.get("ok"):
        return listed
    adapters = list(listed.get("adapters") or [])
    if not adapters:
        return _host()._fail("unsupported", "Wi-Fi baglantisi bulunamadi")
    failed = _device_apply(
        adapters,
        id_key="name",
        on=on,
        cmd_on="Enable-NetAdapter",
        cmd_off="Disable-NetAdapter",
        cmd_arg="Name",
        err="Wi-Fi radyo ayarlanamadi",
    )
    if failed is not None:
        return failed
    return {"ok": True, "wifi": "on" if on else "off"}


def wifi_control(action: str, profile: str = "") -> dict:
    """disconnect / connect / on / off — netsh profil veya NetAdapter radyo."""
    act = _map_act(action, _WIFI_ACT, default="disconnect")
    detail: dict[str, str] = {}

    def _disconnect() -> dict | None:
        written = _netsh(["wlan", "disconnect"])
        if not written.get("ok"):
            return written
        return None

    def _radio(on: bool) -> dict | None:
        radio = _wifi_radio_set(on)
        if not radio.get("ok"):
            return radio
        return None

    def _connect() -> dict | None:
        name = (profile or "").strip()
        if not name:
            listed = _netsh(["wlan", "show", "profiles"])
            if not listed.get("ok"):
                return listed
            names = _wifi_profiles(str(listed.get("stdout") or ""))
            if not names:
                return _host()._fail("unsupported", "Kayitli Wi-Fi profili yok")
            name = names[0]
        written = _netsh(["wlan", "connect", f"name={name}"])
        if not written.get("ok"):
            return written
        detail["profile"] = name
        return None

    handlers: dict[str, Callable[[], dict | None]] = {
        "disconnect": _disconnect,
        "on": lambda: _radio(True),
        "off": lambda: _radio(False),
        "connect": _connect,
    }

    def _apply(kind: str) -> dict | None:
        return handlers[kind]()

    return _host()._choice_radio(
        action,
        choices={
            "disconnect": "disconnect",
            "on": "on",
            "off": "off",
            "connect": "connect",
        },
        setter=_apply,
        result_key="wifi",
        invalid="Gecersiz wifi eylemi: {action}",
        prepared=act,
        extra=detail,
    )


def _safe_adapter_name(name: str) -> str | None:
    n = (name or "").strip()
    if not n or any(ch in n for ch in ";|&`$'\""):
        return None
    return n


def _device_apply(
    rows: list[dict],
    *,
    id_key: str,
    on: bool,
    cmd_on: str,
    cmd_off: str,
    cmd_arg: str,
    err: str,
) -> dict | None:
    """Aygit listesine ac veya kapa. Basari None; hata sozlugu."""
    cmdlet = cmd_on if on else cmd_off
    for row in rows:
        ident = _safe_adapter_name(str(row.get(id_key) or ""))
        if not ident:
            continue
        written = _host().run_powershell(f"{cmdlet} -{cmd_arg} '{ident}' -Confirm:$false")
        if not written.get("ok"):
            return _fail_admin(written.get("error") or written.get("stderr"), err)
    return None


def _pnp_rows(match: str, unread: str) -> dict:
    r = _host().run_powershell(
        "Get-PnpDevice | Where-Object FriendlyName -Match "
        f"'{match}' | "
        "Select-Object InstanceId,Status,FriendlyName | ConvertTo-Json"
    )
    if not r.get("ok"):
        return r
    raw = (r.get("stdout") or "").strip()
    rows: list[dict] = []
    if raw and raw not in {"null", "[]"}:
        try:
            data = json.loads(raw)
            items = data if isinstance(data, list) else [data]
            for row in items:
                if isinstance(row, dict):
                    rows.append(row)
        except json.JSONDecodeError:
            return _host()._fail("unsupported", unread)
    return {"ok": True, "rows": rows}


def _bluetooth_adapters() -> dict:
    r = _host().run_powershell(
        "Get-NetAdapter | Select-Object Name,Status,InterfaceDescription | ConvertTo-Json"
    )
    if not r.get("ok"):
        return r
    raw = (r.get("stdout") or "").strip()
    adapters: list[dict] = []
    if raw and raw not in {"null", "[]"}:
        try:
            data = json.loads(raw)
            rows = data if isinstance(data, list) else [data]
            for row in rows:
                if not isinstance(row, dict):
                    continue
                blob = f"{row.get('Name') or ''} {row.get('InterfaceDescription') or ''}"
                if "bluetooth" not in blob.lower() and "bluetooh" not in blob.lower():
                    continue
                adapters.append(
                    {
                        "name": row.get("Name") or "",
                        "status": row.get("Status") or "",
                        "description": str(row.get("InterfaceDescription") or ""),
                    }
                )
        except json.JSONDecodeError:
            return {"ok": True, "enabled": False, "adapters": [], "raw": raw[:500]}
    enabled = any(str(a.get("status") or "").lower() == "up" for a in adapters)
    return {"ok": True, "enabled": enabled, "adapters": adapters}


def bluetooth_control(action: str) -> dict:
    """on / off / toggle / get — Bluetooth ag baglantisi (NetAdapter)."""
    act = _radio_act(
        action,
        on=BT_ON,
        off=BT_OFF,
    )
    listed = _bluetooth_adapters()
    adapters = list(listed.get("adapters") or [])
    return _host()._device_radio(
        action,
        listed=listed,
        rows_key="adapters",
        id_key="name",
        enabled=bool(listed.get("enabled")),
        result_key="bluetooth",
        missing="Bluetooth baglantisi bulunamadi",
        err="Bluetooth ayarlanamadi",
        invalid="Gecersiz bluetooth eylemi: {action}",
        cmd_on="Enable-NetAdapter",
        cmd_off="Disable-NetAdapter",
        cmd_arg="Name",
        prepared=act,
        get_as_listed=True,
        extra={"adapters": adapters},
    )


_FOCUS_KEY = r"HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Notifications\Settings"


_FOCUS_NAME = "NOC_GLOBAL_SETTING_TOASTS_ENABLED"


def _focus_toasts_enabled() -> int | None:
    r = _host().run_powershell(
        f"Get-ItemProperty -Path {_FOCUS_KEY} | Select-Object {_FOCUS_NAME} | ConvertTo-Json"
    )
    if not r.get("ok"):
        return None
    raw = (r.get("stdout") or "").strip()
    if not raw or raw in {"null", "[]"}:
        return 1
    try:
        data = json.loads(raw)
        row = data[0] if isinstance(data, list) else data
        if not isinstance(row, dict):
            return 1
        val = row.get(_FOCUS_NAME)
        if val is None:
            return 1
        return 1 if int(val) else 0
    except (json.JSONDecodeError, TypeError, ValueError):
        return None


def focus_control(action: str) -> dict:
    """on / off / toggle / get — bildirim toast kapat (rahatsiz etme)."""
    act = _radio_act(action, on=FOCUS_ON, off=FOCUS_OFF)

    def _get() -> bool | None:
        toasts = _focus_toasts_enabled()
        if toasts is None:
            return None
        return toasts == 0

    def _set(on: bool) -> str | None:
        toasts = 0 if on else 1
        written = _host().run_powershell(
            f"Set-ItemProperty -Path {_FOCUS_KEY} -Name {_FOCUS_NAME} -Value {toasts}"
        )
        if not written.get("ok"):
            return written.get("error") or written.get("stderr") or "Rahatsiz etme ayarlanamadi"
        return None

    result = _host()._bool_radio(
        action,
        getter=_get,
        setter=_set,
        result_key="focus",
        unread="Bildirim durumu okunamadi",
        invalid="Gecersiz odak eylemi: {action}",
        prepared=act,
    )
    if act == "get" and result.get("ok"):
        result["read"] = True
    return result


_PRIVACY_STORES = {
    "camera": "webcam",
    "microphone": "microphone",
    "location": "location",
}


_CONSENT_ROOT = (
    r"HKCU:\Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore"
)


def _privacy_target(target: str) -> str | None:
    t = (target or "").strip().lower()
    aliases = {
        "kamera": "camera",
        "webcam": "camera",
        "cam": "camera",
        "mikrofon": "microphone",
        "mic": "microphone",
        "konum": "location",
        "gps": "location",
    }
    t = aliases.get(t, t)
    if t not in _PRIVACY_STORES:
        return None
    return t


def _privacy_paths(store: str) -> list[str]:
    root = f"{_CONSENT_ROOT}\\{store}"
    return [root, f"{root}\\NonPackaged"]


def _privacy_read(store: str) -> str | None:
    path = f"{_CONSENT_ROOT}\\{store}"
    r = _host().run_powershell(
        f"Get-ItemProperty -Path '{path}' | Select-Object Value | ConvertTo-Json"
    )
    if not r.get("ok"):
        return "Allow"
    raw = (r.get("stdout") or "").strip()
    if not raw or raw in {"null", "[]"}:
        return "Allow"
    try:
        data = json.loads(raw)
        row = data[0] if isinstance(data, list) else data
        if not isinstance(row, dict):
            return "Allow"
        val = row.get("Value")
        if val is None:
            return "Allow"
        s = str(val).strip().lower()
        if s in {"deny", "0"}:
            return "Deny"
        return "Allow"
    except (json.JSONDecodeError, TypeError, ValueError):
        return "Allow"


def _privacy_write(store: str, value: str) -> dict:
    for path in _privacy_paths(store):
        created = _host().run_powershell(f"New-Item -Path '{path}' -Force")
        if not created.get("ok"):
            return created
        r = _host().run_powershell(f"Set-ItemProperty -Path '{path}' -Name Value -Value '{value}'")
        if not r.get("ok"):
            return r
    return {"ok": True}


def privacy_control(target: str, action: str = "get") -> dict:
    """on / off / toggle / get — kamera, mikrofon, konum izni (ConsentStore)."""
    tgt = _privacy_target(target)
    if tgt is None:
        return _host()._fail("invalid_action", f"Gecersiz gizlilik hedefi: {target}")
    store = _PRIVACY_STORES[tgt]
    act = _radio_act(
        action,
        on=PRIV_ON,
        off=PRIV_OFF,
    )

    def _get() -> bool | None:
        cur = _privacy_read(store)
        if cur is None:
            return None
        return cur != "Deny"

    def _set(on: bool) -> str | None:
        written = _privacy_write(store, "Allow" if on else "Deny")
        if not written.get("ok"):
            return written.get("error") or written.get("stderr") or "Gizlilik izni ayarlanamadi"
        return None

    result = _host()._bool_radio(
        action,
        getter=_get,
        setter=_set,
        result_key="privacy",
        unread="Gizlilik izni okunamadi",
        invalid="Gecersiz gizlilik eylemi: {action}",
        target=tgt,
        prepared=act,
    )
    if act == "get" and result.get("ok"):
        result["read"] = True
    return result


def _powercfg(args: list[str]) -> dict:
    try:
        proc = _host().run_hidden(["powercfg", *args], capture_output=True, timeout=20)
    except Exception as e:
        return _host()._fail("powercfg_failed", str(e))
    enc = _host()._console_encoding()
    stdout = (proc.stdout or b"").decode(enc, errors="replace")
    stderr = (proc.stderr or b"").decode(enc, errors="replace")
    if proc.returncode != 0:
        return _host()._fail(
            "powercfg_failed",
            (stderr or stdout or f"exit {proc.returncode}").strip()[:400],
        )
    return {"ok": True, "stdout": stdout}


def _battery_saver_dc_index(raw: str) -> int | None:
    for line in (raw or "").splitlines():
        low = line.lower()
        if "dc" not in low:
            continue
        if "index" not in low and "dizin" not in low:
            continue
        m = re.search(r"0x([0-9a-f]+)", line, re.I)
        if m:
            return int(m.group(1), 16)
        m = re.search(r":\s*(\d+)\s*$", line)
        if m:
            return int(m.group(1))
    return None


def battery_saver_control(action: str) -> dict:
    """on / off / toggle / get — pil tasarrufu (powercfg, prizde degil)."""
    act = _radio_act(action, on=PLAIN_ON, off=PLAIN_OFF)
    detail: dict[str, int] = {}

    def _read() -> bool | str | None:
        q = _host()._powercfg(["/q", "SCHEME_CURRENT", "SUB_ENERGYSAVER", "ESBATTTHRESHOLD"])
        if not q.get("ok"):
            return q.get("error") or q.get("stderr") or "Pil tasarrufu okunamadi"
        idx = _battery_saver_dc_index(str(q.get("stdout") or ""))
        if idx is None:
            return None
        detail["threshold"] = idx
        return idx >= 100

    def _apply(on: bool) -> dict | None:
        threshold = 100 if on else 0
        written = _host()._powercfg(
            [
                "/setdcvalueindex",
                "SCHEME_CURRENT",
                "SUB_ENERGYSAVER",
                "ESBATTTHRESHOLD",
                str(threshold),
            ]
        )
        if not written.get("ok"):
            return written
        active = _host()._powercfg(["/setactive", "SCHEME_CURRENT"])
        if not active.get("ok"):
            return active
        detail["threshold"] = threshold
        return None

    result = _host()._bool_radio(
        action,
        getter=_read,
        setter=_apply,
        result_key="battery_saver",
        unread="Pil tasarrufu okunamadi",
        invalid="Gecersiz pil tasarrufu eylemi: {action}",
        prepared=act,
        extra=detail,
    )
    if act == "get" and result.get("ok"):
        result["read"] = True
    return result


_CDP_KEY = r"HKCU:\Software\Microsoft\Windows\CurrentVersion\CDP"


_CDP_NAMES = ("CdpSessionUserAuthzPolicy", "NearShareChannelUserAuthZPolicy")


def _nearby_level() -> int | None:
    r = _host().run_powershell(
        f"Get-ItemProperty -Path {_CDP_KEY} | "
        "Select-Object CdpSessionUserAuthzPolicy,NearShareChannelUserAuthZPolicy | ConvertTo-Json"
    )
    if not r.get("ok"):
        return 0
    raw = (r.get("stdout") or "").strip()
    if not raw or raw in {"null", "[]"}:
        return 0
    try:
        data = json.loads(raw)
        row = data[0] if isinstance(data, list) else data
        if not isinstance(row, dict):
            return 0
        vals = []
        for name in _CDP_NAMES:
            val = row.get(name)
            if val is not None:
                vals.append(int(val))
        if not vals:
            return 0
        return max(vals)
    except (json.JSONDecodeError, TypeError, ValueError):
        return 0


def nearby_share_control(action: str) -> dict:
    """on / off / toggle / get — yakindan paylas (HKCU)."""
    act = _radio_act(action, on=PLAIN_ON, off=PLAIN_OFF)

    def _get() -> bool | None:
        level = _nearby_level()
        if level is None:
            return None
        return bool(level)

    def _set(on: bool) -> str | None:
        value = 1 if on else 0
        created = _host().run_powershell(f"New-Item -Path '{_CDP_KEY}' -Force")
        if not created.get("ok"):
            return created.get("error") or created.get("stderr") or "Yakin paylasim ayarlanamadi"
        for name in _CDP_NAMES:
            written = _host().run_powershell(
                f"Set-ItemProperty -Path '{_CDP_KEY}' -Name {name} -Value {value}"
            )
            if not written.get("ok"):
                return (
                    written.get("error") or written.get("stderr") or "Yakin paylasim ayarlanamadi"
                )
        return None

    result = _host()._bool_radio(
        action,
        getter=_get,
        setter=_set,
        result_key="nearby_share",
        unread="Yakin paylasim okunamadi",
        invalid="Gecersiz yakin paylasim eylemi: {action}",
        prepared=act,
    )
    if act == "get" and result.get("ok"):
        result["read"] = True
    return result


_AIR_PATH = r"HKLM:\SYSTEM\CurrentControlSet\Control\RadioManagement\SystemRadioState"


def airplane_control(action: str) -> dict:
    """on / off / toggle / get — ucak modu (yazma yonetici ister)."""
    act = _radio_act(action, on=PLAIN_ON, off=PLAIN_OFF)

    def _get() -> bool | str:
        read = _host().run_powershell(
            f"Get-ItemProperty -Path '{_AIR_PATH}' | Select-Object '(default)' | ConvertTo-Json"
        )
        if not read.get("ok"):
            return "Ucak modu okunamadi"
        raw = (read.get("stdout") or "").strip()
        if not raw or raw in {"null", "[]"}:
            return False
        try:
            data = json.loads(raw)
            row = data[0] if isinstance(data, list) else data
            if not isinstance(row, dict):
                return False
            val = row.get("(default)")
            if val is None:
                val = next(iter(row.values()), 0)
            return bool(int(val or 0))
        except (json.JSONDecodeError, TypeError, ValueError):
            return False

    def _set(on: bool) -> str | dict | None:
        value = 1 if on else 0
        written = _host().run_powershell(
            f"Set-ItemProperty -Path '{_AIR_PATH}' -Name '(default)' -Value {value}"
        )
        if not written.get("ok"):
            return _fail_admin(
                written.get("error") or written.get("stderr"),
                "Ucak modu yazilamadi",
            )
        return None

    result = _host()._bool_radio(
        action,
        getter=_get,
        setter=_set,
        result_key="airplane",
        unread="Ucak modu okunamadi",
        invalid="Gecersiz ucak modu eylemi: {action}",
        prepared=act,
    )
    if act == "get" and result.get("ok"):
        result["read"] = True
    return result


_ADV_KEY = r"HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced"


_CLIP_KEY = r"HKCU:\Software\Microsoft\Windows\CurrentVersion\Clipboard"


_EXPLORER_TOGGLES = {
    "hidden": (_ADV_KEY, "Hidden", 1, 2),
    "extensions": (_ADV_KEY, "HideFileExt", 0, 1),
    "desktop": (_ADV_KEY, "HideIcons", 0, 1),
    "clipboard": (_CLIP_KEY, "EnableClipboardHistory", 1, 0),
    "compact": (_ADV_KEY, "UseCompactMode", 1, 0),
    "checkbox": (_ADV_KEY, "AutoCheckSelect", 1, 0),
    "launch": (_ADV_KEY, "LaunchTo", 1, 2),
    "superhidden": (_ADV_KEY, "ShowSuperHidden", 1, 0),
    "menus": (_ADV_KEY, "AlwaysShowMenus", 1, 0),
    "row": (_ADV_KEY, "FullRowSelect", 1, 0),
    "tips": (_ADV_KEY, "ShowInfoTip", 1, 0),
    "separate": (_ADV_KEY, "SeparateProcess", 1, 0),
    "compcolor": (_ADV_KEY, "ShowCompColor", 1, 0),
    "navexpand": (_ADV_KEY, "NavPaneExpandToCurrentFolder", 1, 0),
    "allfolders": (_ADV_KEY, "NavPaneShowAllFolders", 1, 0),
    "emptydrives": (_ADV_KEY, "HideDrivesWithNoMedia", 0, 1),
    "iconshadow": (_ADV_KEY, "ListviewShadow", 1, 0),
    "sharewizard": (_ADV_KEY, "SharingWizardOn", 1, 0),
    "alphasel": (_ADV_KEY, "ListviewAlphaSelect", 1, 0),
    "thumbs": (_ADV_KEY, "IconsOnly", 0, 1),
    "overlay": (_ADV_KEY, "ShowTypeOverlay", 1, 0),
    "persist": (_ADV_KEY, "PersistBrowsers", 1, 0),
}


_CONFIRM_KEY = (
    r"HKCU:\Software\Microsoft\Windows\CurrentVersion\Policies\Explorer"
)


_EXPL_ROOT = r"HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer"


_EXPLORER_OTHER = {
    "confirm": (_CONFIRM_KEY, "ConfirmFileDelete", "Silme onayi yazilamadi"),
    "recent": (_EXPL_ROOT, "ShowRecent", "Son dosyalar yazilamadi"),
    "frequent": (_EXPL_ROOT, "ShowFrequent", "Sik kullanilanlar yazilamadi"),
}


_EXPLORER_BOOL = {
    "preview": ("_preview_pane_get", "_preview_pane_set", "Onizleme okunamadi"),
}


_PREVIEW_KEY = (
    r"HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Modules"
    r"\GlobalSettings\DetailsContainer"
)


def _explorer_refresh() -> None:
    try:
        import ctypes

        shell32 = getattr(getattr(ctypes, "windll", None), "shell32", None)
        if shell32 is None:
            return
        shell32.SHChangeNotify(0x08000000, 0x1000, None, None)
    except Exception:
        return


def _explorer_target(target: str) -> str | None:
    t = (target or "").strip().lower()
    aliases = {
        "gizli": "hidden",
        "hiddenfiles": "hidden",
        "uzanti": "extensions",
        "extension": "extensions",
        "simge": "desktop",
        "icons": "desktop",
        "pano": "clipboard",
        "win+v": "clipboard",
        "kompakt": "compact",
        "compact": "compact",
        "onizleme": "preview",
        "önizleme": "preview",
        "preview": "preview",
        "checkbox": "checkbox",
        "onay": "checkbox",
        "isaret": "checkbox",
        "launch": "launch",
        "bupc": "launch",
        "thispc": "launch",
        "superhidden": "superhidden",
        "sistem": "superhidden",
        "korumali": "superhidden",
        "protected": "superhidden",
        "menus": "menus",
        "gezginmenu": "menus",
        "row": "row",
        "satir": "row",
        "fullrow": "row",
        "tips": "tips",
        "ipucu": "tips",
        "infotip": "tips",
        "confirm": "confirm",
        "silmeonay": "confirm",
        "separate": "separate",
        "ayrisurec": "separate",
        "compcolor": "compcolor",
        "sikistirilmis": "compcolor",
        "recent": "recent",
        "sondosya": "recent",
        "frequent": "frequent",
        "sikkullan": "frequent",
        "navexpand": "navexpand",
        "agac": "navexpand",
        "allfolders": "allfolders",
        "tumklasor": "allfolders",
        "emptydrives": "emptydrives",
        "bossurucu": "emptydrives",
        "iconshadow": "iconshadow",
        "simgegolge": "iconshadow",
        "sharewizard": "sharewizard",
        "paylasimsihir": "sharewizard",
        "alphasel": "alphasel",
        "yarisaydam": "alphasel",
        "thumbs": "thumbs",
        "kucukresim": "thumbs",
        "overlay": "overlay",
        "kisayoloku": "overlay",
        "persist": "persist",
        "gezginacilista": "persist",
    }
    t = aliases.get(t, t)
    if t not in _EXPLORER_TOGGLES and t != "preview" and t not in _EXPLORER_OTHER:
        return None
    return t


def _reg_dword(path: str, name: str) -> int | None:
    r = _host().run_powershell(
        f"Get-ItemProperty -Path '{path}' | Select-Object -Property '{name}' | ConvertTo-Json"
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
        val = row.get(name)
        if val is None:
            return None
        return int(val)
    except (json.JSONDecodeError, TypeError, ValueError):
        return None


def _reg_set_dword(path: str, name: str, value: int) -> dict:
    created = _host().run_powershell(f"New-Item -Path '{path}' -Force")
    if not created.get("ok"):
        return created
    return _host().run_powershell(
        f"Set-ItemProperty -Path '{path}' -Name '{name}' -Value {int(value)}"
    )


def _preview_pane_get() -> bool | None:
    r = _host().run_powershell(
        f"$b = (Get-ItemProperty -Path '{_PREVIEW_KEY}' -ErrorAction SilentlyContinue)"
        ".DetailsContainer; if ($null -eq $b) { '0' } "
        "elseif ($b -is [byte[]] -and $b.Length -ge 5) { [int]$b[4] } else { '0' }"
    )
    if not r.get("ok"):
        return None
    raw = (r.get("stdout") or "").strip()
    try:
        return int(raw) == 1
    except ValueError:
        return False


def _preview_pane_set(on: bool) -> str | None:
    blob = (
        "0x02,0x00,0x00,0x00,0x01,0x00,0x00,0x00"
        if on
        else "0x02,0x00,0x00,0x00,0x00,0x00,0x00,0x00"
    )
    created = _host().run_powershell(f"New-Item -Path '{_PREVIEW_KEY}' -Force")
    if not created.get("ok"):
        return created.get("error") or created.get("stderr") or "Onizleme yazilamadi"
    r = _host().run_powershell(
        f"Set-ItemProperty -Path '{_PREVIEW_KEY}' -Name DetailsContainer "
        f"-Type Binary -Value ([byte[]]({blob}))"
    )
    if not r.get("ok"):
        return r.get("error") or r.get("stderr") or "Onizleme yazilamadi"
    return None


def explorer_control(target: str, action: str = "get") -> dict:
    """on / off / toggle / get — gizli, uzanti, simge, pano, kompakt, onay, bu pc."""
    tgt = _explorer_target(target)
    if tgt is None:
        return _host()._fail("invalid_action", f"Gecersiz gezgin hedefi: {target}")
    act = _radio_act(
        action,
        on=EXPL_ON,
        off=EXPL_OFF,
    )
    preview = _EXPLORER_BOOL.get(tgt)
    if preview is not None:
        get_name, set_name, unread = preview
        reader = _bound_reader(get_name, set_name, unread)
        if reader is None:
            return _host()._fail("invalid_action", f"Gecersiz gezgin hedefi: {target}")
        getter, setter, _label = reader
        return _host()._bool_radio(
            action,
            getter=getter,
            setter=setter,
            result_key="explorer",
            unread=unread,
            invalid="Gecersiz gezgin eylemi: {action}",
            target=tgt,
            prepared=act,
            after=_host()._explorer_refresh,
        )
    other = _EXPLORER_OTHER.get(tgt)
    if other is not None:
        path, name, err = other
        return _host()._dword_radio(
            action,
            path=path,
            name=name,
            result_key="explorer",
            err=err,
            invalid="Gecersiz gezgin eylemi: {action}",
            read="eq",
            refresh=True,
            target=tgt,
            prepared=act,
        )
    path, name, on_val, off_val = _EXPLORER_TOGGLES[tgt]
    return _host()._dword_radio(
        action,
        path=path,
        name=name,
        result_key="explorer",
        err="Gezgin ayari yazilamadi",
        invalid="Gecersiz gezgin eylemi: {action}",
        on_value=on_val,
        off_value=off_val,
        read="eq",
        refresh=True,
        target=tgt,
        prepared=act,
    )


SPI_GETHIGHCONTRAST = 66


SPI_SETHIGHCONTRAST = 67


SPI_GETSTICKYKEYS = 58


SPI_SETSTICKYKEYS = 59


SPI_GETFILTERKEYS = 50


SPI_SETFILTERKEYS = 51


SPI_GETTOGGLEKEYS = 52


SPI_SETTOGGLEKEYS = 53


SPI_GETMOUSEKEYS = 54


SPI_SETMOUSEKEYS = 55


SPI_GETMOUSE = 3


SPI_SETMOUSE = 4


SPI_GETMOUSETRAILS = 94


SPI_SETMOUSETRAILS = 93


SPI_GETMOUSEVANISH = 0x1020


SPI_SETMOUSEVANISH = 0x1021


SPI_GETMOUSECLICKLOCK = 0x101E


SPI_SETMOUSECLICKLOCK = 0x101F


SPI_MOUSEBUTTONSWAP = 0x0021


SM_SWAPBUTTON = 23


SPI_GETMOUSESONAR = 0x101C


SPI_SETMOUSESONAR = 0x101D


SPI_GETSCREENSAVEACTIVE = 16


SPI_SETSCREENSAVEACTIVE = 17


SPI_GETKEYBOARDCUES = 0x100A


SPI_SETKEYBOARDCUES = 0x100B


SPI_GETBEEP = 1


SPI_SETBEEP = 2


SPI_GETFONTSMOOTHING = 74


SPI_SETFONTSMOOTHING = 75


SPI_SETFONTSMOOTHINGTYPE = 0x200B


FE_FONTSMOOTHINGCLEARTYPE = 2


SPI_GETACTIVEWINDOWTRACKING = 0x1000


SPI_SETACTIVEWINDOWTRACKING = 0x1001


SPI_GETDROPSHADOW = 0x1024


SPI_SETDROPSHADOW = 0x1025


SPI_GETHOTTRACKING = 0x100E


SPI_SETHOTTRACKING = 0x100F


SPI_GETCURSORSHADOW = 0x101A


SPI_SETCURSORSHADOW = 0x101B


SPI_GETMENUANIMATION = 0x1002


SPI_SETMENUANIMATION = 0x1003


SPI_GETCOMBOBOXANIMATION = 0x1004


SPI_SETCOMBOBOXANIMATION = 0x1005


SPI_GETLISTBOXSMOOTHSCROLLING = 0x1006


SPI_SETLISTBOXSMOOTHSCROLLING = 0x1007


SPI_GETSELECTIONFADE = 0x1014


SPI_SETSELECTIONFADE = 0x1015


SPI_GETTOOLTIPANIMATION = 0x1016


SPI_SETTOOLTIPANIMATION = 0x1017


SPI_GETMENUFADE = 0x1012


SPI_SETMENUFADE = 0x1013


SPI_GETTOOLTIPFADE = 0x1018


SPI_SETTOOLTIPFADE = 0x1019


SPI_GETFLATMENU = 0x1022


SPI_SETFLATMENU = 0x1023


SPI_GETSCREENSAVESECURE = 0x0076


SPI_SETSCREENSAVESECURE = 0x0077


SPI_GETSHOWSOUNDS = 56


SPI_SETSHOWSOUNDS = 57


SPI_GETCLIENTAREAANIMATION = 0x1042


SPI_SETCLIENTAREAANIMATION = 0x1043


SPIF_UPDATEINIFILE = 0x01


SPIF_SENDCHANGE = 0x02


HCF_HIGHCONTRASTON = 0x00000001


SKF_STICKYKEYSON = 0x00000001


FKF_FILTERKEYSON = 0x00000001


TKF_TOGGLEKEYSON = 0x00000001


MKF_MOUSEKEYSON = 0x00000001


_A11Y_PROCS = {
    "narrator": ("Narrator", "narrator.exe"),
    "magnifier": ("Magnify", "magnify.exe"),
}


def _a11y_proc_pair(
    tgt: str,
) -> tuple[Callable[[], bool | None], Callable[[bool], str | None]] | None:
    """Anlatici ve buyutec: surec okur, acinca baslatir, kapatinca durdurur."""
    spec = _A11Y_PROCS.get(tgt)
    if spec is None:
        return None
    proc_name, exe = spec

    def _running() -> bool | None:
        return _host()._a11y_proc_running(proc_name)

    def _proc_set(on: bool) -> str | None:
        if on:
            try:
                _host().popen_hidden([exe])
            except Exception as e:
                return str(e)
            return None
        stopped = _host().run_powershell(
            f"Stop-Process -Name {proc_name} -Force -ErrorAction SilentlyContinue"
        )
        if not stopped.get("ok"):
            return stopped.get("error") or stopped.get("stderr") or "Surec durdurulamadi"
        return None

    return _running, _proc_set


def _contrast_get() -> bool | None:
    try:
        import ctypes
        from ctypes import wintypes

        class HIGHCONTRASTW(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.UINT),
                ("dwFlags", wintypes.DWORD),
                ("lpszDefaultScheme", wintypes.LPWSTR),
            ]

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return None
        hc = HIGHCONTRASTW()
        hc.cbSize = ctypes.sizeof(hc)
        if not user32.SystemParametersInfoW(SPI_GETHIGHCONTRAST, hc.cbSize, ctypes.byref(hc), 0):
            return None
        return bool(hc.dwFlags & HCF_HIGHCONTRASTON)
    except Exception:
        return None


def _contrast_set(on: bool) -> str | None:
    try:
        import ctypes
        from ctypes import wintypes

        class HIGHCONTRASTW(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.UINT),
                ("dwFlags", wintypes.DWORD),
                ("lpszDefaultScheme", wintypes.LPWSTR),
            ]

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return "Yuksek kontrast yalnizca Windows"
        hc = HIGHCONTRASTW()
        hc.cbSize = ctypes.sizeof(hc)
        user32.SystemParametersInfoW(SPI_GETHIGHCONTRAST, hc.cbSize, ctypes.byref(hc), 0)
        if on:
            hc.dwFlags |= HCF_HIGHCONTRASTON
        else:
            hc.dwFlags &= ~HCF_HIGHCONTRASTON
        if not user32.SystemParametersInfoW(
            SPI_SETHIGHCONTRAST,
            hc.cbSize,
            ctypes.byref(hc),
            SPIF_UPDATEINIFILE | SPIF_SENDCHANGE,
        ):
            return "Yuksek kontrast ayarlanamadi"
        return None
    except Exception as e:
        return str(e)


def _sticky_get() -> bool | None:
    try:
        import ctypes
        from ctypes import wintypes

        class STICKYKEYS(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.UINT),
                ("dwFlags", wintypes.DWORD),
            ]

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return None
        sk = STICKYKEYS()
        sk.cbSize = ctypes.sizeof(sk)
        if not user32.SystemParametersInfoW(SPI_GETSTICKYKEYS, sk.cbSize, ctypes.byref(sk), 0):
            return None
        return bool(sk.dwFlags & SKF_STICKYKEYSON)
    except Exception:
        return None


def _sticky_set(on: bool) -> str | None:
    try:
        import ctypes
        from ctypes import wintypes

        class STICKYKEYS(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.UINT),
                ("dwFlags", wintypes.DWORD),
            ]

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return "Yapiskan tuslar yalnizca Windows"
        sk = STICKYKEYS()
        sk.cbSize = ctypes.sizeof(sk)
        user32.SystemParametersInfoW(SPI_GETSTICKYKEYS, sk.cbSize, ctypes.byref(sk), 0)
        if on:
            sk.dwFlags |= SKF_STICKYKEYSON
        else:
            sk.dwFlags &= ~SKF_STICKYKEYSON
        if not user32.SystemParametersInfoW(
            SPI_SETSTICKYKEYS,
            sk.cbSize,
            ctypes.byref(sk),
            SPIF_UPDATEINIFILE | SPIF_SENDCHANGE,
        ):
            return "Yapiskan tuslar ayarlanamadi"
        return None
    except Exception as e:
        return str(e)


def _filter_get() -> bool | None:
    try:
        import ctypes
        from ctypes import wintypes

        class FILTERKEYS(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.UINT),
                ("dwFlags", wintypes.DWORD),
                ("iWaitMSec", wintypes.DWORD),
                ("iDelayMSec", wintypes.DWORD),
                ("iRepeatMSec", wintypes.DWORD),
                ("iBounceMSec", wintypes.DWORD),
            ]

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return None
        fk = FILTERKEYS()
        fk.cbSize = ctypes.sizeof(fk)
        if not user32.SystemParametersInfoW(
            SPI_GETFILTERKEYS, fk.cbSize, ctypes.byref(fk), 0
        ):
            return None
        return bool(fk.dwFlags & FKF_FILTERKEYSON)
    except Exception:
        return None


def _filter_set(on: bool) -> str | None:
    try:
        import ctypes
        from ctypes import wintypes

        class FILTERKEYS(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.UINT),
                ("dwFlags", wintypes.DWORD),
                ("iWaitMSec", wintypes.DWORD),
                ("iDelayMSec", wintypes.DWORD),
                ("iRepeatMSec", wintypes.DWORD),
                ("iBounceMSec", wintypes.DWORD),
            ]

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return "Suzme tuslari yalnizca Windows"
        fk = FILTERKEYS()
        fk.cbSize = ctypes.sizeof(fk)
        user32.SystemParametersInfoW(SPI_GETFILTERKEYS, fk.cbSize, ctypes.byref(fk), 0)
        if on:
            fk.dwFlags |= FKF_FILTERKEYSON
        else:
            fk.dwFlags &= ~FKF_FILTERKEYSON
        if not user32.SystemParametersInfoW(
            SPI_SETFILTERKEYS,
            fk.cbSize,
            ctypes.byref(fk),
            SPIF_UPDATEINIFILE | SPIF_SENDCHANGE,
        ):
            return "Suzme tuslari ayarlanamadi"
        return None
    except Exception as e:
        return str(e)


def _togglekeys_get() -> bool | None:
    try:
        import ctypes
        from ctypes import wintypes

        class TOGGLEKEYS(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.UINT),
                ("dwFlags", wintypes.DWORD),
            ]

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return None
        tk = TOGGLEKEYS()
        tk.cbSize = ctypes.sizeof(tk)
        if not user32.SystemParametersInfoW(
            SPI_GETTOGGLEKEYS, tk.cbSize, ctypes.byref(tk), 0
        ):
            return None
        return bool(tk.dwFlags & TKF_TOGGLEKEYSON)
    except Exception:
        return None


def _togglekeys_set(on: bool) -> str | None:
    try:
        import ctypes
        from ctypes import wintypes

        class TOGGLEKEYS(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.UINT),
                ("dwFlags", wintypes.DWORD),
            ]

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return "Degistirme tuslari yalnizca Windows"
        tk = TOGGLEKEYS()
        tk.cbSize = ctypes.sizeof(tk)
        user32.SystemParametersInfoW(
            SPI_GETTOGGLEKEYS, tk.cbSize, ctypes.byref(tk), 0
        )
        if on:
            tk.dwFlags |= TKF_TOGGLEKEYSON
        else:
            tk.dwFlags &= ~TKF_TOGGLEKEYSON
        if not user32.SystemParametersInfoW(
            SPI_SETTOGGLEKEYS,
            tk.cbSize,
            ctypes.byref(tk),
            SPIF_UPDATEINIFILE | SPIF_SENDCHANGE,
        ):
            return "Degistirme tuslari ayarlanamadi"
        return None
    except Exception as e:
        return str(e)


def _mousekeys_get() -> bool | None:
    try:
        import ctypes
        from ctypes import wintypes

        class MOUSEKEYS(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.UINT),
                ("dwFlags", wintypes.DWORD),
                ("iMaxSpeed", wintypes.DWORD),
                ("iTimeToMaxSpeed", wintypes.DWORD),
                ("iCtrlSpeed", wintypes.DWORD),
                ("dwReserved1", wintypes.DWORD),
                ("dwReserved2", wintypes.DWORD),
            ]

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return None
        mk = MOUSEKEYS()
        mk.cbSize = ctypes.sizeof(mk)
        if not user32.SystemParametersInfoW(
            SPI_GETMOUSEKEYS, mk.cbSize, ctypes.byref(mk), 0
        ):
            return None
        return bool(mk.dwFlags & MKF_MOUSEKEYSON)
    except Exception:
        return None


def _mousekeys_set(on: bool) -> str | None:
    try:
        import ctypes
        from ctypes import wintypes

        class MOUSEKEYS(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.UINT),
                ("dwFlags", wintypes.DWORD),
                ("iMaxSpeed", wintypes.DWORD),
                ("iTimeToMaxSpeed", wintypes.DWORD),
                ("iCtrlSpeed", wintypes.DWORD),
                ("dwReserved1", wintypes.DWORD),
                ("dwReserved2", wintypes.DWORD),
            ]

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return "Fare tuslari yalnizca Windows"
        mk = MOUSEKEYS()
        mk.cbSize = ctypes.sizeof(mk)
        user32.SystemParametersInfoW(SPI_GETMOUSEKEYS, mk.cbSize, ctypes.byref(mk), 0)
        if on:
            mk.dwFlags |= MKF_MOUSEKEYSON
            if mk.iMaxSpeed == 0:
                mk.iMaxSpeed = 200
                mk.iTimeToMaxSpeed = 3000
        else:
            mk.dwFlags &= ~MKF_MOUSEKEYSON
        if not user32.SystemParametersInfoW(
            SPI_SETMOUSEKEYS,
            mk.cbSize,
            ctypes.byref(mk),
            SPIF_UPDATEINIFILE | SPIF_SENDCHANGE,
        ):
            return "Fare tuslari ayarlanamadi"
        return None
    except Exception as e:
        return str(e)


def _a11y_proc_running(name: str) -> bool | None:
    r = _host().run_powershell(
        f"Get-Process -Name {name} -ErrorAction SilentlyContinue | "
        "Select-Object Id | ConvertTo-Json"
    )
    if not r.get("ok"):
        return False
    raw = (r.get("stdout") or "").strip()
    return bool(raw and raw not in {"null", "[]"})


_NUMLOCK_KEY = r"HKCU:\Control Panel\Keyboard"


def _numlock_get() -> bool | None:
    raw = _host()._reg_dword(_NUMLOCK_KEY, "InitialKeyboardIndicators")
    if raw is None:
        return False
    return bool(raw & 2)


def _numlock_set(on: bool) -> str | None:
    created = _host().run_powershell(f"New-Item -Path '{_NUMLOCK_KEY}' -Force")
    if not created.get("ok"):
        return created.get("error") or created.get("stderr") or "NumLock yazilamadi"
    val = "2" if on else "0"
    r = _host().run_powershell(
        f"Set-ItemProperty -Path '{_NUMLOCK_KEY}' -Name InitialKeyboardIndicators "
        f"-Type String -Value '{val}'"
    )
    if not r.get("ok"):
        return r.get("error") or r.get("stderr") or "NumLock yazilamadi"
    return None


_INPUT_KEY = r"HKCU:\Software\Microsoft\Input\Settings"


_TABLET_TIP_KEY = r"HKCU:\Software\Microsoft\Tablet Tip\1.7"


def _dword_flag_get(path: str, name: str) -> bool | None:
    raw = _host()._reg_dword(path, name)
    if raw is None:
        return False
    return bool(raw)


def _dword_flag_set(path: str, name: str, on: bool, err: str) -> str | None:
    r = _host()._reg_set_dword(path, name, 1 if on else 0)
    if not r.get("ok"):
        return r.get("error") or r.get("stderr") or err
    return None


_DWORD_FLAG: dict[str, tuple[str, str, str, str]] = {
    "autocorrect": (
        _INPUT_KEY,
        "EnableHwkbAutocorrection2",
        "Otomatik duzeltme yazilamadi",
        "Otomatik duzeltme",
    ),
    "predict": (
        _INPUT_KEY,
        "EnableHwkbTextPrediction",
        "Yazi onerileri yazilamadi",
        "Yazi onerileri",
    ),
    "dblspace": (
        _TABLET_TIP_KEY,
        "EnableDoubleTapSpace",
        "Cift bosluk nokta yazilamadi",
        "Cift bosluk nokta",
    ),
}


def _bind_dword_flags() -> None:
    for key, (path, name, err, _label) in _DWORD_FLAG.items():

        def getter(_path: str = path, _name: str = name) -> bool | None:
            return _dword_flag_get(_path, _name)

        def setter(
            on: bool,
            _path: str = path,
            _name: str = name,
            _err: str = err,
        ) -> str | None:
            return _dword_flag_set(_path, _name, on, _err)

        getter.__name__ = f"_{key}_get"
        setter.__name__ = f"_{key}_set"
        globals()[getter.__name__] = getter
        globals()[setter.__name__] = setter
        setattr(_host(), getter.__name__, getter)
        setattr(_host(), setter.__name__, setter)


_bind_dword_flags()


_A11Y_LABELS: dict[str, str] = {
    "contrast": "Yuksek kontrast",
    "sticky": "Yapiskan tuslar",
    "filter": "Suzme tuslari",
    "togglekeys": "Degistirme tuslari",
    "mousekeys": "Fare tuslari",
    "colorfilter": "Renk filtresi",
    "numlock": "NumLock acilista",
}


def _bound_reader(
    get_name: str,
    set_name: str,
    label: str,
) -> tuple[Callable[[], bool | None], Callable[[bool], str | None], str] | None:
    """Okuyucuyu cagri aninda cozer; test yamasi actions ismini gorur."""
    host = _host()
    getter = getattr(host, get_name, None)
    setter = getattr(host, set_name, None)
    if not callable(getter) or not callable(setter):
        return None
    return getter, setter, label


def _a11y_reader(
    tgt: str,
) -> tuple[Callable[[], bool | None], Callable[[bool], str | None], str] | None:
    """Hedefin okuyucusunu cagri aninda cozer; test yamasi ismi gorur."""
    label = _A11Y_LABELS.get(tgt)
    if label is None and tgt == "showsounds":
        label = str(_SPI_SWITCH["showsounds"][3])
    if label is None and tgt in _DWORD_FLAG:
        label = _DWORD_FLAG[tgt][3]
    if label is None:
        return None
    return _bound_reader(f"_{tgt}_get", f"_{tgt}_set", label)


def accessibility_control(target: str, action: str = "get") -> dict:
    """on / off / toggle / get — anlatici, kontrast, yapiskan, suzme, degistir, fare tus."""
    tgt = (target or "").strip().lower()
    aliases = {
        "anlatici": "narrator",
        "kontrast": "contrast",
        "yapiskan": "sticky",
        "buyutec": "magnifier",
        "magnify": "magnifier",
        "renk": "colorfilter",
        "invert": "colorfilter",
        "filtre": "filter",
        "suzme": "filter",
        "degistir": "togglekeys",
        "togglekeys": "togglekeys",
        "mousekeys": "mousekeys",
        "faretus": "mousekeys",
        "numlock": "numlock",
        "num-lock": "numlock",
        "showsounds": "showsounds",
        "gorselses": "showsounds",
        "autocorrect": "autocorrect",
        "otoduzelt": "autocorrect",
        "predict": "predict",
        "yazioneri": "predict",
        "dblspace": "dblspace",
        "ciftbosluk": "dblspace",
    }
    tgt = aliases.get(tgt, tgt)
    act = _radio_act(
        action,
        on=A11Y_ON,
        off=A11Y_OFF,
    )
    proc = _a11y_proc_pair(tgt)
    if proc is not None:
        getter, setter = proc
        return _host()._bool_radio(
            action,
            getter=getter,
            setter=setter,
            result_key="accessibility",
            unread="Surec durumu okunamadi",
            invalid="Gecersiz erisilebilirlik eylemi: {action}",
            target=tgt,
            prepared=act,
            read_first=True,
        )
    reader = _a11y_reader(tgt)
    if reader is None:
        return _host()._fail("invalid_action", f"Gecersiz erisilebilirlik hedefi: {target}")
    getter, setter, label = reader
    return _host()._bool_radio(
        action,
        getter=getter,
        setter=setter,
        result_key="accessibility",
        unread=f"{label} okunamadi",
        invalid="Gecersiz erisilebilirlik eylemi: {action}",
        target=tgt,
        prepared=act,
    )


_COLOR_KEY = r"HKCU:\Software\Microsoft\ColorFiltering"


ABM_GETSTATE = 4


ABM_SETSTATE = 10


ABS_AUTOHIDE = 0x00000001


ABS_ALWAYSONTOP = 0x00000002


_TOUCHKB_KEY = r"HKCU:\Software\Microsoft\TabletTip\1.7"


_PEN_KEY = r"HKCU:\Software\Microsoft\Windows\CurrentVersion\PenWorkspace"


_TASKBAR_TOGGLES = {
    "widgets": ("TaskbarDa", 1, 0),
    "search": ("SearchboxTaskbarMode", 2, 0),
    "taskview": ("ShowTaskViewButton", 1, 0),
    "endtask": ("TaskbarDeveloperSettings", 1, 0),
    "copilot": ("ShowCopilotButton", 1, 0),
    "chat": ("TaskbarMn", 1, 0),
    "tbanim": ("TaskbarAnimations", 1, 0),
}


_TASKBAR_EXTRA = {
    "touchkb": (
        _TOUCHKB_KEY,
        "TipbandDesiredVisibility",
        "Dokunmatik klavye yazilamadi",
    ),
    "pen": (
        _PEN_KEY,
        "PenWorkspaceButtonDesiredVisibility",
        "Kalem dugmesi yazilamadi",
    ),
}


def _colorfilter_get() -> bool | None:
    val = _host()._reg_dword(_COLOR_KEY, "Active")
    if val is None:
        return False
    return bool(val)


def _colorfilter_apply(on: bool) -> str | None:
    try:
        import ctypes

        mag = ctypes.WinDLL("Magnification")
        mag.MagInitialize.restype = ctypes.c_bool
        mag.MagUninitialize.restype = ctypes.c_bool

        class MAGCOLOREFFECT(ctypes.Structure):
            _fields_ = [("transform", ctypes.c_float * 25)]

        mag.MagSetFullscreenColorEffect.argtypes = [ctypes.POINTER(MAGCOLOREFFECT)]
        mag.MagSetFullscreenColorEffect.restype = ctypes.c_bool
        mag.MagInitialize()
        effect = MAGCOLOREFFECT()
        if on:
            vals = (
                -1.0,
                0.0,
                0.0,
                0.0,
                0.0,
                0.0,
                -1.0,
                0.0,
                0.0,
                0.0,
                0.0,
                0.0,
                -1.0,
                0.0,
                0.0,
                0.0,
                0.0,
                0.0,
                1.0,
                0.0,
                1.0,
                1.0,
                1.0,
                0.0,
                1.0,
            )
        else:
            vals = (
                1.0,
                0.0,
                0.0,
                0.0,
                0.0,
                0.0,
                1.0,
                0.0,
                0.0,
                0.0,
                0.0,
                0.0,
                1.0,
                0.0,
                0.0,
                0.0,
                0.0,
                0.0,
                1.0,
                0.0,
                0.0,
                0.0,
                0.0,
                0.0,
                1.0,
            )
        effect.transform[:] = vals
        ok = bool(mag.MagSetFullscreenColorEffect(ctypes.byref(effect)))
        if not on:
            mag.MagUninitialize()
        if not ok:
            return "Renk filtresi ekrana uygulanamadi"
        return None
    except Exception as e:
        return str(e)


def _colorfilter_set(on: bool) -> str | None:
    created = _host().run_powershell(f"New-Item -Path '{_COLOR_KEY}' -Force")
    if not created.get("ok"):
        return created.get("error") or created.get("stderr") or "Renk filtresi yazilamadi"
    value = 1 if on else 0
    for name, val in (("HotkeyEnabled", 1), ("FilterType", 1), ("Active", value)):
        r = _host().run_powershell(
            f"Set-ItemProperty -Path '{_COLOR_KEY}' -Name {name} -Value {val}"
        )
        if not r.get("ok"):
            return r.get("error") or r.get("stderr") or "Renk filtresi yazilamadi"
    return _colorfilter_apply(on)


_STUCK_SUBKEY = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StuckRects3"


def _appbar_pair():
    import ctypes
    from ctypes import wintypes

    class APPBARDATA(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("hWnd", wintypes.HWND),
            ("uCallbackMessage", wintypes.UINT),
            ("uEdge", wintypes.UINT),
            ("rc", wintypes.RECT),
            ("lParam", wintypes.LPARAM),
        ]

    shell32 = getattr(getattr(ctypes, "windll", None), "shell32", None)
    return ctypes, APPBARDATA, shell32


def _appbar_autohide_get() -> bool | None:
    try:
        ctypes, APPBARDATA, shell32 = _appbar_pair()
        if shell32 is None:
            return None
        shell32.SHAppBarMessage.restype = ctypes.c_size_t
        abd = APPBARDATA()
        abd.cbSize = ctypes.sizeof(abd)
        state = int(shell32.SHAppBarMessage(ABM_GETSTATE, ctypes.byref(abd)))
        return bool(state & ABS_AUTOHIDE)
    except Exception:
        return None


def _appbar_autohide_set(on: bool) -> str | None:
    try:
        ctypes, APPBARDATA, shell32 = _appbar_pair()
        if shell32 is None:
            return "Gorev cubugu yalnizca Windows"
        shell32.SHAppBarMessage.restype = ctypes.c_size_t
        abd = APPBARDATA()
        abd.cbSize = ctypes.sizeof(abd)
        state = int(shell32.SHAppBarMessage(ABM_GETSTATE, ctypes.byref(abd)))
        if on:
            abd.lParam = state | ABS_AUTOHIDE
        else:
            abd.lParam = (state & ~ABS_AUTOHIDE) | ABS_ALWAYSONTOP
        shell32.SHAppBarMessage(ABM_SETSTATE, ctypes.byref(abd))
        return None
    except Exception as e:
        return str(e)


def _stuckrects_autohide_get() -> bool | None:
    try:
        import winreg

        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, _STUCK_SUBKEY)
        try:
            raw, _typ = winreg.QueryValueEx(key, "Settings")
        finally:
            key.Close()
        data = bytes(raw)
        if len(data) <= 8:
            return None
        return bool(data[8] & 0x01)
    except OSError:
        return None


def _stuckrects_autohide_set(on: bool) -> str | None:
    try:
        import winreg

        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            _STUCK_SUBKEY,
            0,
            winreg.KEY_READ | winreg.KEY_WRITE,
        )
        try:
            raw, typ = winreg.QueryValueEx(key, "Settings")
            data = bytearray(raw)
            if len(data) <= 8:
                return "Gorev cubugu kaydi kisa"
            if on:
                data[8] |= 0x01
            else:
                data[8] = (data[8] & ~0x01) | 0x02
            winreg.SetValueEx(key, "Settings", 0, typ, bytes(data))
        finally:
            key.Close()
        return None
    except OSError as e:
        return str(e)


def _taskbar_tray_refresh() -> None:
    try:
        import ctypes

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is not None:
            hwnd = user32.FindWindowW("Shell_TrayWnd", None)
            if hwnd:
                user32.SendNotifyMessageW(hwnd, 0x001A, 0, 0)
        _host()._explorer_refresh()
    except Exception:
        return


def _taskbar_autohide_get() -> bool | None:
    appbar = _appbar_autohide_get()
    if appbar:
        return True
    stuck = _stuckrects_autohide_get()
    if stuck is not None:
        return stuck
    return appbar


def _taskbar_autohide_set(on: bool) -> str | None:
    err = _appbar_autohide_set(on)
    cur = _appbar_autohide_get()
    if cur is not None and cur == on:
        return None
    stuck_err = _stuckrects_autohide_set(on)
    _host()._taskbar_tray_refresh()
    if stuck_err and err:
        return err
    return None


def _taskbar_combined_get() -> bool:
    return _host()._reg_dword(_ADV_KEY, "TaskbarGlomLevel") != 2


def _taskbar_combine_set(on: bool) -> str | None:
    pairs = (
        (("TaskbarGlomming", 1), ("TaskbarGlomLevel", 0))
        if on
        else (("TaskbarGlomLevel", 2), ("TaskbarGlomming", 0))
    )
    for name, value in pairs:
        written = _host()._reg_set_dword(_ADV_KEY, name, value)
        if not written.get("ok"):
            return written.get("error") or written.get("stderr") or "Birlestirme yazilamadi"
    return None


def _taskbar_centered_get() -> bool:
    return _host()._reg_dword(_ADV_KEY, "TaskbarAl") != 0


def _taskbar_align_set(on: bool) -> str | None:
    written = _host()._reg_set_dword(_ADV_KEY, "TaskbarAl", 1 if on else 0)
    if not written.get("ok"):
        return written.get("error") or written.get("stderr") or "Hizalama yazilamadi"
    return None


_TASKBAR_BOOL: dict[str, tuple[str, str, str, bool, str, str, bool]] = {
    "autohide": (
        "_taskbar_autohide_get",
        "_taskbar_autohide_set",
        "Gorev cubugu okunamadi",
        False,
        "on",
        "off",
        False,
    ),
    "combine": (
        "_taskbar_combined_get",
        "_taskbar_combine_set",
        "Birlestirme okunamadi",
        True,
        "on",
        "off",
        True,
    ),
    "align": (
        "_taskbar_centered_get",
        "_taskbar_align_set",
        "Hizalama okunamadi",
        True,
        "center",
        "left",
        True,
    ),
}


_ALIGN_ACT = {
    "sola": "off",
    "sol": "off",
    "left": "off",
    "off": "off",
    "orta": "on",
    "ortala": "on",
    "center": "on",
    "on": "on",
}


def taskbar_control(target: str, action: str = "get") -> dict:
    """on / off / toggle / get — gizle, widget, arama, birlestir, hizala, bitir."""
    tgt = (target or "").strip().lower()
    aliases = {
        "gizle": "autohide",
        "hide": "autohide",
        "widget": "widgets",
        "arama": "search",
        "searchbox": "search",
        "taskview": "taskview",
        "combine": "combine",
        "birlestir": "combine",
        "align": "align",
        "hizala": "align",
        "endtask": "endtask",
        "sonlandir": "endtask",
        "copilot": "copilot",
        "copilotbtn": "copilot",
        "touchkb": "touchkb",
        "touchkeyboard": "touchkb",
        "pen": "pen",
        "kalem": "pen",
        "chat": "chat",
        "sohbet": "chat",
        "tbanim": "tbanim",
        "taskbaranim": "tbanim",
    }
    tgt = aliases.get(tgt, tgt)
    act = _radio_act(
        action,
        on=TASK_ON,
        off=TASK_OFF,
    )
    if tgt == "align":
        act = _act(act, _ALIGN_ACT, default=act) or act
    bool_row = _TASKBAR_BOOL.get(tgt)
    if bool_row is not None:
        get_name, set_name, unread, read_first, on_label, off_label, refresh = bool_row
        reader = _bound_reader(get_name, set_name, unread)
        if reader is None:
            return _host()._fail("invalid_action", f"Gecersiz gorev cubugu hedefi: {target}")
        getter, setter, _label = reader
        result = _host()._bool_radio(
            action,
            getter=getter,
            setter=setter,
            result_key="taskbar",
            unread=unread,
            invalid="Gecersiz gorev cubugu eylemi: {action}",
            target=tgt,
            prepared=act,
            read_first=read_first,
            on_label=on_label,
            off_label=off_label,
            after=_host()._explorer_refresh if refresh else None,
        )
        if tgt == "align" and act == "get" and result.get("ok"):
            result["read"] = True
        return result
    extra = _TASKBAR_EXTRA.get(tgt)
    if extra is not None:
        path, name, err = extra
        return _host()._dword_radio(
            action,
            path=path,
            name=name,
            result_key="taskbar",
            err=err,
            invalid="Gecersiz gorev cubugu eylemi: {action}",
            read="eq",
            target=tgt,
            prepared=act,
            after=_host()._taskbar_tray_refresh,
        )
    spec = _TASKBAR_TOGGLES.get(tgt)
    if spec is None:
        return _host()._fail("invalid_action", f"Gecersiz gorev cubugu hedefi: {target}")
    name, on_val, off_val = spec
    return _host()._dword_radio(
        action,
        path=_ADV_KEY,
        name=name,
        result_key="taskbar",
        err="Gorev cubugu yazilamadi",
        invalid="Gecersiz gorev cubugu eylemi: {action}",
        on_value=on_val,
        off_value=off_val,
        read="eq",
        refresh=True,
        target=tgt,
        prepared=act,
    )


_DISPLAY_FLAGS = {
    "internal": "/internal",
    "clone": "/clone",
    "extend": "/extend",
    "external": "/external",
}


_DISPLAY_TOPOLOGY = {1: "internal", 2: "clone", 4: "extend", 8: "external"}


_PLAYBACK_RENDER = r"SOFTWARE\Microsoft\Windows\CurrentVersion\MMDevices\Audio\Render"


_SPEAKER_HINTS = ("speaker", "hoparlor", "hoparlör", "speakers", "realtek")


_HEADPHONE_HINTS = ("headphone", "headset", "kulaklik", "kulaklık", "earphone")


def _display_topology() -> str | None:
    """Etkin ekran duzeni. Bilinmeyen veya okunamayan topoloji None."""
    try:
        import ctypes

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        query = getattr(user32, "QueryDisplayConfig", None) if user32 is not None else None
        sizes = getattr(user32, "GetDisplayConfigBufferSizes", None) if user32 is not None else None
        if query is None or sizes is None:
            return None

        class _Luid(ctypes.Structure):
            _fields_ = [("LowPart", ctypes.c_uint32), ("HighPart", ctypes.c_int32)]

        class _Rational(ctypes.Structure):
            _fields_ = [("Numerator", ctypes.c_uint32), ("Denominator", ctypes.c_uint32)]

        class _Src(ctypes.Structure):
            _fields_ = [
                ("adapterId", _Luid),
                ("id", ctypes.c_uint32),
                ("modeInfoIdx", ctypes.c_uint32),
                ("statusFlags", ctypes.c_uint32),
            ]

        class _Tgt(ctypes.Structure):
            _fields_ = [
                ("adapterId", _Luid),
                ("id", ctypes.c_uint32),
                ("modeInfoIdx", ctypes.c_uint32),
                ("outputTechnology", ctypes.c_uint32),
                ("rotation", ctypes.c_uint32),
                ("scaling", ctypes.c_uint32),
                ("refreshRate", _Rational),
                ("scanLineOrdering", ctypes.c_uint32),
                ("targetAvailable", ctypes.c_int),
                ("statusFlags", ctypes.c_uint32),
            ]

        class _Path(ctypes.Structure):
            _fields_ = [
                ("sourceInfo", _Src),
                ("targetInfo", _Tgt),
                ("flags", ctypes.c_uint32),
            ]

        class _Mode(ctypes.Structure):
            _fields_ = [("blob", ctypes.c_byte * 64)]

        sizes.argtypes = [
            ctypes.c_uint32,
            ctypes.POINTER(ctypes.c_uint32),
            ctypes.POINTER(ctypes.c_uint32),
        ]
        sizes.restype = ctypes.c_long
        query.argtypes = [
            ctypes.c_uint32,
            ctypes.POINTER(ctypes.c_uint32),
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_uint32),
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_uint32),
        ]
        query.restype = ctypes.c_long
        flag = 4  # QDC_DATABASE_CURRENT
        for _ in range(2):
            path_n = ctypes.c_uint32()
            mode_n = ctypes.c_uint32()
            if sizes(flag, ctypes.byref(path_n), ctypes.byref(mode_n)) != 0:
                return None
            paths = (_Path * path_n.value)()
            modes = (_Mode * mode_n.value)()
            topo = ctypes.c_uint32()
            hr = query(
                flag,
                ctypes.byref(path_n),
                ctypes.cast(paths, ctypes.c_void_p),
                ctypes.byref(mode_n),
                ctypes.cast(modes, ctypes.c_void_p),
                ctypes.byref(topo),
            )
            if hr == 0:
                return _DISPLAY_TOPOLOGY.get(int(topo.value))
            if hr != 122:
                return None
        return None
    except Exception:
        return None


def display_control(mode: str) -> dict:
    """internal / clone / extend / external / get — DisplaySwitch, okuma topoloji."""
    raw = (mode or "").strip().lower()
    aliases = {
        "pc": "internal",
        "yalniz": "internal",
        "yalnız": "internal",
        "kopyala": "clone",
        "duplicate": "clone",
        "genislet": "extend",
        "genişlet": "extend",
        "ikinci": "external",
        "projektor": "external",
        "projektör": "external",
        "durum": "get",
        "status": "get",
        "read": "get",
    }
    tgt = aliases.get(raw, raw)

    def _apply(flag: str) -> dict | None:
        try:
            _host().popen_hidden(["DisplaySwitch.exe", flag])
        except Exception as e:
            return _host()._fail("unsupported", str(e))
        return None

    def _read() -> str | dict:
        found = _host()._display_topology()
        if found is None:
            return _host()._fail("unsupported", "Ekran duzeni okunamadi")
        return found

    result = _host()._choice_radio(
        mode,
        choices=_DISPLAY_FLAGS,
        setter=_apply,
        result_key="display",
        invalid="Gecersiz ekran duzeni: {action}",
        getter=_read,
        prepared=tgt,
    )
    if tgt == "get" and result.get("ok"):
        result["read"] = True
    return result


def _playback_devices() -> list[dict]:
    import winreg

    out: list[dict] = []
    try:
        root = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _PLAYBACK_RENDER)
    except OSError:
        return out
    i = 0
    while True:
        try:
            sub = winreg.EnumKey(root, i)
        except OSError:
            break
        i += 1
        try:
            k = winreg.OpenKey(root, sub)
            try:
                state, _ = winreg.QueryValueEx(k, "DeviceState")
            except OSError:
                state = 0
            name = ""
            try:
                props = winreg.OpenKey(k, "Properties")
                try:
                    for prop in (
                        "{a45c254e-df1c-4efd-8020-67d146a850e0},14",
                        "{b3f8fa53-0004-438e-9003-51a46e139bfc},6",
                        "{a45c254e-df1c-4efd-8020-67d146a850e0},2",
                    ):
                        try:
                            val, _typ = winreg.QueryValueEx(props, prop)
                        except OSError:
                            continue
                        if isinstance(val, str) and val.strip():
                            name = val.strip()
                            break
                finally:
                    props.Close()
            except OSError:
                name = ""
            k.Close()
        except OSError:
            continue
        if int(state or 0) != 1 or not name:
            continue
        out.append({"id": f"{{0.0.0.00000000}}.{{{sub.strip('{}')}}}", "name": name})
    try:
        root.Close()
    except OSError:
        pass
    _playback_stamp_default(out, _playback_default_id())
    return out


def _playback_stamp_default(rows: list[dict], default_id: str | None) -> None:
    if not default_id:
        return
    want = default_id.casefold()
    for row in rows:
        if str(row.get("id") or "").casefold() == want:
            row["default"] = True


def _playback_default_id() -> str | None:
    """Konsol rolundeki varsayilan oynatma kimligi. Okunamazsa None."""
    import ctypes

    try:
        ole32 = getattr(getattr(ctypes, "windll", None), "ole32", None)
        if ole32 is None:
            return None
        clsid = _host()._guid(
            0xBCDE0395, 0xE52F, 0x467C, (0x8E, 0x3D, 0xC4, 0x57, 0x92, 0x91, 0x69, 0x2E)
        )
        iid = _host()._guid(
            0xA95664D2, 0x9614, 0x4F35, (0xA7, 0x46, 0xDE, 0x8D, 0xB6, 0x36, 0x17, 0xE6)
        )
        ole32.CoInitialize(None)
        enumerator = ctypes.c_void_p()
        hr = ole32.CoCreateInstance(
            ctypes.byref(clsid),
            None,
            1,
            ctypes.byref(iid),
            ctypes.byref(enumerator),
        )
        if hr < 0 or not enumerator:
            return None
        device = ctypes.c_void_p()
        get_default = _host()._com_method(
            enumerator,
            4,
            ctypes.HRESULT,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.POINTER(ctypes.c_void_p),
        )
        hr = get_default(enumerator, 0, 0, ctypes.byref(device))
        if hr < 0 or not device:
            _host()._com_method(enumerator, 2, ctypes.c_ulong)(enumerator)
            return None
        wid = ctypes.c_wchar_p()
        get_id = _host()._com_method(device, 5, ctypes.HRESULT, ctypes.POINTER(ctypes.c_wchar_p))
        hr = get_id(device, ctypes.byref(wid))
        text = wid.value if hr >= 0 else None
        if text:
            ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
            ole32.CoTaskMemFree(wid)
        _host()._com_method(device, 2, ctypes.c_ulong)(device)
        _host()._com_method(enumerator, 2, ctypes.c_ulong)(enumerator)
        return text or None
    except Exception:
        return None


def _playback_kind(name: str) -> str:
    low = name.lower()
    if any(h in low for h in _HEADPHONE_HINTS):
        return "headphone"
    if any(h in low for h in _SPEAKER_HINTS):
        return "speaker"
    return "other"


def _playback_set(device_id: str) -> str | None:
    import ctypes

    try:
        ole32 = getattr(getattr(ctypes, "windll", None), "ole32", None)
        if ole32 is None:
            return "Ses cikisi yalnizca Windows"
        clsid = _host()._guid(
            0x870AF99C, 0x171D, 0x4F9E, (0xAF, 0x0D, 0xE6, 0x3D, 0xF4, 0x0C, 0x2B, 0xC9)
        )
        iid = _host()._guid(
            0xF8679F50, 0x850A, 0x41CF, (0x9C, 0x72, 0x43, 0x0F, 0x29, 0x02, 0x90, 0xC8)
        )
        ole32.CoInitialize(None)
        cfg = ctypes.c_void_p()
        hr = ole32.CoCreateInstance(
            ctypes.byref(clsid),
            None,
            1,
            ctypes.byref(iid),
            ctypes.byref(cfg),
        )
        if hr < 0 or not cfg:
            return "Ses cikisi ayarlanamadi"
        set_def = _host()._com_method(cfg, 13, ctypes.HRESULT, ctypes.c_wchar_p, ctypes.c_int)
        # eConsole=0, eMultimedia=1, eCommunications=2
        for role in (0, 1, 2):
            hr = set_def(cfg, device_id, role)
            if hr < 0:
                _host()._com_method(cfg, 2, ctypes.c_ulong)(cfg)
                return "Varsayilan oynatma yazilamadi"
        _host()._com_method(cfg, 2, ctypes.c_ulong)(cfg)
        return None
    except Exception as e:
        return str(e)


def playback_control(target: str = "get") -> dict:
    """speaker / headphone / get — varsayilan oynatma aygiti."""
    tgt = _act(target, _PLAYBACK_ACT, default="get") or "get"
    devices = _host()._playback_devices()

    def _match(row: dict, kind: str) -> bool:
        return _playback_kind(str(row.get("name") or "")) == kind

    def _set(row: dict) -> str | None:
        return _host()._playback_set(str(row.get("id") or ""))

    return _host()._pick_radio(
        target,
        rows=devices,
        result_key="playback",
        allowed=frozenset({"speaker", "headphone"}),
        match=_match,
        setter=_set,
        missing="Uygun {action} aygiti yok",
        invalid="Gecersiz ses cikisi: {action}",
        prepared=tgt,
        get_extra={"devices": devices},
    )


def _touchpad_rows() -> dict:
    return _pnp_rows("touch pad|Touchpad|dokunmatik", "Dokunmatik pad okunamadi")


def _pnp_enabled(rows: list[dict]) -> bool:
    return any(str(row.get("Status") or "").lower() == "ok" for row in rows)


def touchpad_control(action: str = "get") -> dict:
    """on / off / toggle / get — HID dokunmatik pad (yazma yonetici ister)."""
    listed = _touchpad_rows()
    rows = list(listed.get("rows") or [])
    return _host()._device_radio(
        action,
        listed=listed,
        rows_key="rows",
        id_key="InstanceId",
        enabled=_pnp_enabled(rows),
        result_key="touchpad",
        missing="Dokunmatik pad bulunamadi",
        err="Dokunmatik pad ayarlanamadi",
        invalid="Gecersiz dokunmatik eylemi: {action}",
        cmd_on="Enable-PnpDevice",
        cmd_off="Disable-PnpDevice",
        cmd_arg="InstanceId",
    )


_HOTSPOT_KEY = r"HKLM:\SYSTEM\CurrentControlSet\Services\icssvc\Settings"


def hotspot_control(action: str = "get") -> dict:
    """on / off / toggle / get — mobil hotspot (yazma yonetici ister)."""
    asked = _radio_act(action)
    result = _host()._dword_radio(
        action,
        path=_HOTSPOT_KEY,
        name="EnabledTethering",
        result_key="hotspot",
        err="Hotspot yazilamadi",
        invalid="Gecersiz hotspot eylemi: {action}",
        admin=True,
    )
    if result.get("ok") and result.get("hotspot") == "on" and asked != "get":
        _host().run_powershell("Start-Service icssvc")
    return result


_PLAN_GUIDS = {
    "balanced": "SCHEME_BALANCED",
    "saver": "SCHEME_MIN",
    "high": "SCHEME_MAX",
}


def powerplan_control(plan: str = "get") -> dict:
    """balanced / saver / high / get — powercfg aktif sema."""
    raw = (plan or "get").strip().lower()
    aliases = {
        "dengeli": "balanced",
        "tasarruf": "saver",
        "yuksek": "high",
        "performans": "high",
        "durum": "get",
        "status": "get",
    }
    tgt = aliases.get(raw, raw)

    def _read() -> str | dict:
        q = _host()._powercfg(["/getactivescheme"])
        if not q.get("ok"):
            return q
        low = str(q.get("stdout") or "").lower()
        if "scheme_min" in low or "power saver" in low or "guc tasarrufu" in low:
            return "saver"
        if "scheme_max" in low or "high performance" in low or "yuksek" in low:
            return "high"
        return "balanced"

    def _apply(guid: str) -> dict | None:
        written = _host()._powercfg(["/setactive", guid])
        if not written.get("ok"):
            return written
        return None

    result = _host()._choice_radio(
        plan,
        choices=_PLAN_GUIDS,
        getter=_read,
        setter=_apply,
        result_key="powerplan",
        invalid="Gecersiz guc plani: {action}",
        prepared=tgt,
    )
    if tgt == "get" and result.get("ok"):
        result["read"] = True
    return result


def _animation_get() -> bool | None:
    try:
        import ctypes

        class ANIMATIONINFO(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.c_uint), ("iMinAnimate", ctypes.c_int)]

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return None
        info = ANIMATIONINFO()
        info.cbSize = ctypes.sizeof(info)
        if not user32.SystemParametersInfoW(0x0048, info.cbSize, ctypes.byref(info), 0):
            return None
        return bool(info.iMinAnimate)
    except Exception:
        return None


def _animation_set(on: bool) -> str | None:
    try:
        import ctypes

        class ANIMATIONINFO(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.c_uint), ("iMinAnimate", ctypes.c_int)]

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return "Animasyon yalnizca Windows"
        info = ANIMATIONINFO()
        info.cbSize = ctypes.sizeof(info)
        info.iMinAnimate = 1 if on else 0
        if not user32.SystemParametersInfoW(0x0049, info.cbSize, ctypes.byref(info), 0x03):
            return "Animasyon yazilamadi"
        return None
    except Exception as e:
        return str(e)


def _spi_flag_get(code: int) -> bool | None:
    try:
        import ctypes

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return None
        val = ctypes.c_int(0)
        if not user32.SystemParametersInfoW(code, 0, ctypes.byref(val), 0):
            return None
        return bool(val.value)
    except Exception:
        return None


def _spi_flag_set(code: int, on: bool, err: str) -> str | None:
    try:
        import ctypes

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return err
        if not user32.SystemParametersInfoW(
            code,
            1 if on else 0,
            0,
            SPIF_UPDATEINIFILE | SPIF_SENDCHANGE,
        ):
            return err
        return None
    except Exception as e:
        return str(e)


_SPI_SWITCH: dict[str, tuple[int, int, str, str]] = {
    "screensaver": (
        SPI_GETSCREENSAVEACTIVE,
        SPI_SETSCREENSAVEACTIVE,
        "Ekran koruyucu yazilamadi",
        "Ekran koruyucu",
    ),
    "cues": (
        SPI_GETKEYBOARDCUES,
        SPI_SETKEYBOARDCUES,
        "Erisim alt cizgileri yazilamadi",
        "Erisim alt cizgileri",
    ),
    "sonar": (
        SPI_GETMOUSESONAR,
        SPI_SETMOUSESONAR,
        "Fare sonari yazilamadi",
        "Fare sonari",
    ),
    "beep": (SPI_GETBEEP, SPI_SETBEEP, "Sistem bip yazilamadi", "Sistem bip"),
    "hover": (
        SPI_GETACTIVEWINDOWTRACKING,
        SPI_SETACTIVEWINDOWTRACKING,
        "Fare ile odak yazilamadi",
        "Fare ile odak",
    ),
    "shadow": (
        SPI_GETDROPSHADOW,
        SPI_SETDROPSHADOW,
        "Pencere golgesi yazilamadi",
        "Pencere golgesi",
    ),
    "hottrack": (
        SPI_GETHOTTRACKING,
        SPI_SETHOTTRACKING,
        "Gezgin vurgu yazilamadi",
        "Gezgin vurgu",
    ),
    "cursorshadow": (
        SPI_GETCURSORSHADOW,
        SPI_SETCURSORSHADOW,
        "Imlec golgesi yazilamadi",
        "Imlec golgesi",
    ),
    "menuanim": (
        SPI_GETMENUANIMATION,
        SPI_SETMENUANIMATION,
        "Menu animasyonu yazilamadi",
        "Menu animasyonu",
    ),
    "comboanim": (
        SPI_GETCOMBOBOXANIMATION,
        SPI_SETCOMBOBOXANIMATION,
        "Combo animasyonu yazilamadi",
        "Combo animasyonu",
    ),
    "tooltipanim": (
        SPI_GETTOOLTIPANIMATION,
        SPI_SETTOOLTIPANIMATION,
        "Ipucu animasyonu yazilamadi",
        "Ipucu animasyonu",
    ),
    "selfade": (
        SPI_GETSELECTIONFADE,
        SPI_SETSELECTIONFADE,
        "Secim solmasi yazilamadi",
        "Secim solmasi",
    ),
    "smoothscroll": (
        SPI_GETLISTBOXSMOOTHSCROLLING,
        SPI_SETLISTBOXSMOOTHSCROLLING,
        "Yumusak kaydirma yazilamadi",
        "Yumusak kaydirma",
    ),
    "tooltipfade": (
        SPI_GETTOOLTIPFADE,
        SPI_SETTOOLTIPFADE,
        "Ipucu soldurma yazilamadi",
        "Ipucu soldurma",
    ),
    "menufade": (
        SPI_GETMENUFADE,
        SPI_SETMENUFADE,
        "Menu soldurma yazilamadi",
        "Menu soldurma",
    ),
    "flatmenu": (
        SPI_GETFLATMENU,
        SPI_SETFLATMENU,
        "Duz menuler yazilamadi",
        "Duz menuler",
    ),
    "sssecure": (
        SPI_GETSCREENSAVESECURE,
        SPI_SETSCREENSAVESECURE,
        "Ekran koruyucu kilidi yazilamadi",
        "Ekran koruyucu kilidi",
    ),
    "clientanim": (
        SPI_GETCLIENTAREAANIMATION,
        SPI_SETCLIENTAREAANIMATION,
        "Pencere ici animasyon yazilamadi",
        "Pencere ici animasyon",
    ),
    "showsounds": (
        SPI_GETSHOWSOUNDS,
        SPI_SETSHOWSOUNDS,
        "Gorsel ses yazilamadi",
        "Gorsel ses",
    ),
}


_APPEAR_SPI = frozenset(
    {
        "screensaver",
        "cues",
        "beep",
        "shadow",
        "hottrack",
        "menuanim",
        "comboanim",
        "tooltipanim",
        "selfade",
        "smoothscroll",
        "tooltipfade",
        "menufade",
        "flatmenu",
        "sssecure",
        "clientanim",
    }
)


def _bind_spi_switches() -> None:
    """Her kayit `_key_get` / `_key_set` uretir. Test yamalari bu isimleri bulur."""
    for key, (get_code, set_code, err, _label) in _SPI_SWITCH.items():

        def getter(_code: int = get_code) -> bool | None:
            return _spi_flag_get(_code)

        def setter(on: bool, _code: int = set_code, _err: str = err) -> str | None:
            return _spi_flag_set(_code, on, _err)

        getter.__name__ = f"_{key}_get"
        setter.__name__ = f"_{key}_set"
        globals()[getter.__name__] = getter
        globals()[setter.__name__] = setter
        setattr(_host(), getter.__name__, getter)
        setattr(_host(), setter.__name__, setter)


_bind_spi_switches()


def _cleartype_get() -> bool | None:
    return _spi_flag_get(SPI_GETFONTSMOOTHING)


def _cleartype_set(on: bool) -> str | None:
    err = _spi_flag_set(SPI_SETFONTSMOOTHING, on, "ClearType yazilamadi")
    if err or not on:
        return err
    try:
        import ctypes

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return None
        kind = ctypes.c_uint(FE_FONTSMOOTHINGCLEARTYPE)
        user32.SystemParametersInfoW(
            SPI_SETFONTSMOOTHINGTYPE,
            0,
            ctypes.byref(kind),
            SPIF_UPDATEINIFILE | SPIF_SENDCHANGE,
        )
    except Exception:
        return None
    return None


_A11Y_PANEL = r"HKCU:\Control Panel\Accessibility"


_DWM_KEY = r"HKCU:\Software\Microsoft\Windows\DWM"


_APPEAR_REG = {
    "scrollbar": (_A11Y_PANEL, "DynamicScrollbars", 0, 1, False),
    "shake": (_ADV_KEY, "DisallowShaking", 0, 1, True),
    "peek": (_ADV_KEY, "EnableAeroPeek", 1, 0, True),
    "accent": (_DWM_KEY, "ColorPrevalence", 1, 0, False),
    "drag": (r"HKCU:\Control Panel\Desktop", "DragFullWindows", 1, 0, True),
}


_APPEAR_MISSING = {
    "transparency": (_THEME_KEY, "EnableTransparency", "Seffaflik yazilamadi"),
}


_APPEAR_ALIASES = {
    "seffaflik": "transparency",
    "şeffaflık": "transparency",
    "seffaf": "transparency",
    "animasyon": "animation",
    "animasyonlar": "animation",
    "kaydirma": "scrollbar",
    "scrollbars": "scrollbar",
    "sallama": "shake",
    "aero": "shake",
    "aeropeek": "peek",
    "baslik": "accent",
    "title": "accent",
    "surukle": "drag",
    "icerik": "drag",
    "koruyucu": "screensaver",
    "saver": "screensaver",
    "altcizgi": "cues",
    "ipuclari": "cues",
    "bip": "beep",
    "yumusatma": "cleartype",
    "font": "cleartype",
    "golge": "shadow",
    "vurgu": "hottrack",
    "menuanimation": "menuanim",
    "comboanimation": "comboanim",
    "aciliranim": "comboanim",
    "ipucuanim": "tooltipanim",
    "secimsol": "selfade",
    "yumusakkaydir": "smoothscroll",
    "ipucusol": "tooltipfade",
    "menusol": "menufade",
    "duzmenu": "flatmenu",
    "saverlock": "sssecure",
    "koruyucukilit": "sssecure",
    "pencereici": "clientanim",
}


_APPEAR_BOOL_LABELS = {
    "animation": "Animasyon",
    "cleartype": "ClearType",
}


def _appear_reader(
    tgt: str,
) -> tuple[Callable[[], bool | None], Callable[[bool], str | None], str] | None:
    label: str | None
    if tgt in _APPEAR_SPI:
        label = str(_SPI_SWITCH[tgt][3])
    else:
        label = _APPEAR_BOOL_LABELS.get(tgt)
    if label is None:
        return None
    return _bound_reader(f"_{tgt}_get", f"_{tgt}_set", label)


def appearance_control(target: str, action: str = "get") -> dict:
    """transparency / animation / scrollbar / shake / peek / accent / drag."""
    raw = (target or "").strip().lower()
    tgt = _APPEAR_ALIASES.get(raw, raw)
    act = _radio_act(action)
    plain = _APPEAR_MISSING.get(tgt)
    if plain is not None:
        path, name, err = plain
        return _host()._dword_radio(
            action,
            path=path,
            name=name,
            result_key="appearance",
            err=err,
            invalid="Gecersiz gorunum eylemi: {action}",
            read="missing_on",
            target=tgt,
            prepared=act,
        )
    spec = _APPEAR_REG.get(tgt)
    if spec is not None:
        path, name, on_val, off_val, absent_on = spec
        return _host()._dword_radio(
            action,
            path=path,
            name=name,
            result_key="appearance",
            err="Gorunum yazilamadi",
            invalid="Gecersiz gorunum eylemi: {action}",
            on_value=on_val,
            off_value=off_val,
            missing_on=absent_on,
            refresh=True,
            target=tgt,
            prepared=act,
        )
    reader = _appear_reader(tgt)
    if reader is None:
        return _host()._fail("invalid_action", f"Gecersiz gorunum hedefi: {target}")
    getter, setter, label = reader
    return _host()._bool_radio(
        action,
        getter=getter,
        setter=setter,
        result_key="appearance",
        unread=f"{label} okunamadi",
        invalid="Gecersiz gorunum eylemi: {action}",
        target=tgt,
        prepared=act,
    )


_NOTIFY_KEY = r"HKCU:\Software\Microsoft\Windows\CurrentVersion\PushNotifications"


_GAMEBAR_KEY = r"HKCU:\Software\Microsoft\GameBar"


_SNIP_KEY = r"HKCU:\Control Panel\Keyboard"


_IDLE_DEFAULT_SEC = 600


_IDLE_SETTINGS = {
    "display": ("SUB_VIDEO", "VIDEOIDLE"),
    "sleep": ("SUB_SLEEP", "STANDBYIDLE"),
}


def notification_control(action: str = "get") -> dict:
    """on / off / toggle / get — Windows toast (ToastEnabled). rahatsiz etme ayri."""
    return _host()._dword_radio(
        action,
        path=_NOTIFY_KEY,
        name="ToastEnabled",
        result_key="notifications",
        err="Bildirimler yazilamadi",
        invalid="Gecersiz bildirim eylemi: {action}",
        read="missing_on",
    )


def _idle_seconds(subgroup: str, setting: str) -> int | None:
    q = _host()._powercfg(["/q", "SCHEME_CURRENT", subgroup, setting])
    if not q.get("ok"):
        return None
    vals: list[int] = []
    for line in str(q.get("stdout") or "").splitlines():
        low = line.lower()
        if "index" not in low and "dizin" not in low:
            continue
        m = re.search(r"0x([0-9a-f]+)", line, re.I)
        if m:
            vals.append(int(m.group(1), 16))
    if vals:
        return vals[0]
    return None


def _idle_apply(subgroup: str, setting: str, seconds: int) -> dict:
    ac = _host()._powercfg(
        ["/setacvalueindex", "SCHEME_CURRENT", subgroup, setting, str(seconds)]
    )
    if not ac.get("ok"):
        return ac
    dc = _host()._powercfg(
        ["/setdcvalueindex", "SCHEME_CURRENT", subgroup, setting, str(seconds)]
    )
    if not dc.get("ok"):
        return dc
    return _host()._powercfg(["/setactive", "SCHEME_CURRENT"])


def idle_control(target: str = "display", action: str = "get") -> dict:
    """never / default / get — ekran veya uyku zaman asimi (powercfg)."""
    tgt = (target or "display").strip().lower()
    aliases = {
        "ekran": "display",
        "monitor": "display",
        "monitör": "display",
        "video": "display",
        "uyku": "sleep",
        "bekleme": "sleep",
    }
    tgt = aliases.get(tgt, tgt)
    pair = _IDLE_SETTINGS.get(tgt)
    if pair is None:
        return _host()._fail("invalid_action", f"Gecersiz zaman asimi hedefi: {target}")
    subgroup, setting = pair
    act = _radio_act(
        action,
        on=IDLE_NEVER_WORDS,
        off=IDLE_DEFAULT_WORDS,
    )
    if act not in {"get", "on", "off"}:
        return _host()._fail("invalid_action", f"Gecersiz zaman asimi eylemi: {action}")
    detail: dict[str, int] = {}

    def _read() -> bool | None:
        sec = _idle_seconds(subgroup, setting)
        if sec is None:
            return None
        detail["seconds"] = sec
        return sec == 0

    def _apply(on: bool) -> str | None:
        seconds = 0 if on else _IDLE_DEFAULT_SEC
        written = _host()._idle_apply(subgroup, setting, seconds)
        if not written.get("ok"):
            return written.get("error") or written.get("stderr") or "Zaman asimi yazilamadi"
        detail["seconds"] = seconds
        return None

    result = _host()._bool_radio(
        action,
        getter=_read,
        setter=_apply,
        result_key="idle",
        unread="Zaman asimi okunamadi",
        invalid="Gecersiz zaman asimi eylemi: {action}",
        target=tgt,
        prepared=act,
        extra=detail,
        on_label="never",
        off_label="timed",
    )
    if act == "get" and result.get("ok"):
        result["read"] = True
    return result


def gamemode_control(action: str = "get") -> dict:
    """on / off / toggle / get — Windows oyun modu (GameBar)."""
    return _host()._dword_radio(
        action,
        path=_GAMEBAR_KEY,
        name="AutoGameModeEnabled",
        write_name="AllowAutoGameMode",
        fallback=(_GAMEBAR_KEY, "AllowAutoGameMode"),
        also=((_GAMEBAR_KEY, "AutoGameModeEnabled"),),
        also_must_ok=True,
        read="missing_on",
        result_key="gamemode",
        err="Oyun modu yazilamadi",
        invalid="Gecersiz oyun modu eylemi: {action}",
    )


def snippingkey_control(action: str = "get") -> dict:
    """on / off / toggle / get — Print Screen kesme aracini acar."""
    return _host()._dword_radio(
        action,
        path=_SNIP_KEY,
        name="PrintScreenKey",
        result_key="snippingkey",
        err="Print Screen yazilamadi",
        invalid="Gecersiz print screen eylemi: {action}",
    )


_STORAGE_KEY = (
    r"HKCU:\Software\Microsoft\Windows\CurrentVersion\StorageSense"
    r"\Parameters\StoragePolicy"
)


_ROT_KEY = r"HKCU:\Software\Microsoft\Windows\CurrentVersion\AutoRotation"


def storage_sense_control(action: str = "get") -> dict:
    """on / off / toggle / get — depolama algisi (HKCU 01). depolama sayfa kalir."""
    return _host()._dword_radio(
        action,
        path=_STORAGE_KEY,
        name="01",
        result_key="storage_sense",
        err="Depolama algisi yazilamadi",
        invalid="Gecersiz depolama algisi eylemi: {action}",
    )


def _rotation_lock_get() -> bool | None:
    try:
        import ctypes

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is not None:
            val = ctypes.c_int(0)
            user32.GetDisplayAutoRotationPreferences.argtypes = [
                ctypes.POINTER(ctypes.c_int)
            ]
            user32.GetDisplayAutoRotationPreferences.restype = ctypes.c_bool
            if user32.GetDisplayAutoRotationPreferences(ctypes.byref(val)):
                return int(val.value) != 0
    except Exception:
        pass
    cur = _host()._reg_dword(_ROT_KEY, "Enable")
    if cur is None:
        return False
    return cur == 0


def _rotation_lock_set(lock: bool) -> str | None:
    try:
        import ctypes

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is not None:
            user32.SetDisplayAutoRotationPreferences.argtypes = [ctypes.c_int]
            user32.SetDisplayAutoRotationPreferences.restype = ctypes.c_bool
            if lock:
                w = int(user32.GetSystemMetrics(0))
                h = int(user32.GetSystemMetrics(1))
                pref = 2 if h > w else 1
            else:
                pref = 0
            if user32.SetDisplayAutoRotationPreferences(pref):
                return None
    except Exception:
        pass
    r = _host()._reg_set_dword(_ROT_KEY, "Enable", 0 if lock else 1)
    if not r.get("ok"):
        return r.get("error") or r.get("stderr") or "Dondurme kilidi yazilamadi"
    return None


def rotation_control(action: str = "get") -> dict:
    """on / off / toggle / get — dondurme kilidi (kilit acik = donmez)."""
    return _host()._bool_radio(
        action,
        getter=_host()._rotation_lock_get,
        setter=_host()._rotation_lock_set,
        result_key="rotation",
        unread="Dondurme kilidi okunamadi",
        invalid="Gecersiz dondurme kilidi eylemi: {action}",
    )


_METER_KEY = (
    r"HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\NetworkList\DefaultMediaCost"
)


_SNAP_DESK = r"HKCU:\Control Panel\Desktop"


_GAMEDVR_KEY = r"HKCU:\Software\Microsoft\Windows\CurrentVersion\GameDVR"


_GAMECFG_KEY = r"HKCU:\System\GameConfigStore"


def metered_control(action: str = "get") -> dict:
    """on / off / toggle / get — Wi-Fi DefaultMediaCost (2=kota, yazma yonetici ister)."""
    return _host()._dword_radio(
        action,
        path=_METER_KEY,
        name="WiFi",
        result_key="metered",
        err="Kota Wi-Fi yazilamadi",
        invalid="Gecersiz kota eylemi: {action}",
        on_value=2,
        off_value=1,
        read="eq",
        admin=True,
    )


def snap_control(action: str = "get") -> dict:
    """on / off / toggle / get — pencere yapistirma (Snap). pencere duzeni Win+Z."""
    return _host()._dword_radio(
        action,
        path=_SNAP_DESK,
        name="WindowArrangementActive",
        result_key="snap",
        err="Pencere yapistirma yazilamadi",
        invalid="Gecersiz snap eylemi: {action}",
        read="missing_on",
        also=((_ADV_KEY, "SnapAssist"),),
    )


def clockseconds_control(action: str = "get") -> dict:
    """on / off / toggle / get — sistem saatinde saniye."""
    return _host()._dword_radio(
        action,
        path=_ADV_KEY,
        name="ShowSecondsInSystemClock",
        result_key="clockseconds",
        err="Saat saniyesi yazilamadi",
        invalid="Gecersiz saat saniyesi eylemi: {action}",
        refresh=True,
    )


def _touchscreen_rows() -> dict:
    return _pnp_rows(
        "touch screen|Touchscreen|dokunmatik ekran",
        "Dokunmatik ekran okunamadi",
    )


def touchscreen_control(action: str = "get") -> dict:
    """on / off / toggle / get — HID dokunmatik ekran. pad ayri."""
    listed = _touchscreen_rows()
    rows = list(listed.get("rows") or [])
    return _host()._device_radio(
        action,
        listed=listed,
        rows_key="rows",
        id_key="InstanceId",
        enabled=_pnp_enabled(rows),
        result_key="touchscreen",
        missing="Dokunmatik ekran bulunamadi",
        err="Dokunmatik ekran ayarlanamadi",
        invalid="Gecersiz dokunmatik ekran eylemi: {action}",
        cmd_on="Enable-PnpDevice",
        cmd_off="Disable-PnpDevice",
        cmd_arg="InstanceId",
    )


def capture_control(action: str = "get") -> dict:
    """on / off / toggle / get — Game DVR AppCapture. ekran kaydi Win+Alt+R."""
    return _host()._dword_radio(
        action,
        path=_GAMEDVR_KEY,
        name="AppCaptureEnabled",
        fallback=(_GAMECFG_KEY, "GameDVR_Enabled"),
        also=((_GAMECFG_KEY, "GameDVR_Enabled"),),
        result_key="capture",
        err="Oyun kaydi yazilamadi",
        invalid="Gecersiz oyun kaydi eylemi: {action}",
    )


def _mouseacc_get() -> bool | None:
    try:
        import ctypes

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return None
        arr = (ctypes.c_int * 3)()
        if not user32.SystemParametersInfoW(SPI_GETMOUSE, 0, arr, 0):
            return None
        return bool(arr[2])
    except Exception:
        return None


def _mouseacc_set(on: bool) -> str | None:
    try:
        import ctypes

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return "Fare ivmesi yalnizca Windows"
        arr = (ctypes.c_int * 3)()
        user32.SystemParametersInfoW(SPI_GETMOUSE, 0, arr, 0)
        if on:
            if arr[2] == 0:
                arr[0] = 6
                arr[1] = 10
                arr[2] = 1
        else:
            arr[0] = 0
            arr[1] = 0
            arr[2] = 0
        if not user32.SystemParametersInfoW(
            SPI_SETMOUSE,
            0,
            arr,
            SPIF_UPDATEINIFILE | SPIF_SENDCHANGE,
        ):
            return "Fare ivmesi yazilamadi"
        return None
    except Exception as e:
        return str(e)


def mouseacc_control(action: str = "get") -> dict:
    """on / off / toggle / get — fare ivmesi (SPI). fare ayarlari sayfa."""
    return _host()._bool_radio(
        action,
        getter=_host()._mouseacc_get,
        setter=_host()._mouseacc_set,
        result_key="mouseacc",
        unread="Fare ivmesi okunamadi",
        invalid="Gecersiz fare ivmesi eylemi: {action}",
    )


def _vanish_get() -> bool | None:
    try:
        import ctypes

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return None
        val = ctypes.c_int(0)
        if not user32.SystemParametersInfoW(SPI_GETMOUSEVANISH, 0, ctypes.byref(val), 0):
            return None
        return bool(val.value)
    except Exception:
        return None


def _vanish_set(on: bool) -> str | None:
    try:
        import ctypes

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return "Yazarken imlec yalnizca Windows"
        if not user32.SystemParametersInfoW(
            SPI_SETMOUSEVANISH,
            0,
            1 if on else 0,
            SPIF_UPDATEINIFILE | SPIF_SENDCHANGE,
        ):
            return "Yazarken imlec yazilamadi"
        return None
    except Exception as e:
        return str(e)


def _trails_get() -> bool | None:
    try:
        import ctypes

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return None
        val = ctypes.c_int(0)
        if not user32.SystemParametersInfoW(SPI_GETMOUSETRAILS, 0, ctypes.byref(val), 0):
            return None
        return val.value >= 2
    except Exception:
        return None


def _trails_set(on: bool) -> str | None:
    try:
        import ctypes

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return "Fare izi yalnizca Windows"
        n = 7 if on else 0
        if not user32.SystemParametersInfoW(
            SPI_SETMOUSETRAILS,
            n,
            0,
            SPIF_UPDATEINIFILE | SPIF_SENDCHANGE,
        ):
            return "Fare izi yazilamadi"
        return None
    except Exception as e:
        return str(e)


def _clicklock_get() -> bool | None:
    try:
        import ctypes

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return None
        val = ctypes.c_int(0)
        if not user32.SystemParametersInfoW(
            SPI_GETMOUSECLICKLOCK, 0, ctypes.byref(val), 0
        ):
            return None
        return bool(val.value)
    except Exception:
        return None


def _clicklock_set(on: bool) -> str | None:
    try:
        import ctypes

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return "Tiklama kilidi yalnizca Windows"
        if not user32.SystemParametersInfoW(
            SPI_SETMOUSECLICKLOCK,
            1 if on else 0,
            0,
            SPIF_UPDATEINIFILE | SPIF_SENDCHANGE,
        ):
            return "Tiklama kilidi yazilamadi"
        return None
    except Exception as e:
        return str(e)


def _swap_get() -> bool | None:
    try:
        import ctypes

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return None
        val = ctypes.c_int(0)
        if user32.SystemParametersInfoW(SPI_MOUSEBUTTONSWAP, 0, ctypes.byref(val), 0):
            return bool(val.value)
        return bool(user32.GetSystemMetrics(SM_SWAPBUTTON))
    except Exception:
        return None


def _swap_set(on: bool) -> str | None:
    try:
        import ctypes

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return "Solak fare yalnizca Windows"
        if not user32.SystemParametersInfoW(
            SPI_MOUSEBUTTONSWAP,
            1 if on else 0,
            0,
            SPIF_UPDATEINIFILE | SPIF_SENDCHANGE,
        ):
            return "Solak fare yazilamadi"
        return None
    except Exception as e:
        return str(e)


_POINTER_ALIASES = {
    "imlec": "vanish",
    "yazarken": "vanish",
    "izi": "trails",
    "iz": "trails",
    "wheel": "inactive",
    "arka": "inactive",
    "tiklama": "clicklock",
    "solak": "swap",
    "buttons": "swap",
    "ters": "reverse",
    "dogal": "reverse",
    "imlecbul": "sonar",
    "odak": "hover",
    "xmouse": "hover",
    "imlecgolge": "cursorshadow",
}


_POINTER_LABELS = {
    "vanish": "Yazarken imlec",
    "trails": "Fare izi",
    "clicklock": "Tiklama kilidi",
    "swap": "Solak fare",
}


_POINTER_SPI = frozenset({"sonar", "hover", "cursorshadow"})


_POINTER_DWORD: dict[str, tuple[str, str, int, int, str, bool | None]] = {
    "inactive": (
        "MouseWheelRouting",
        "Arka pencere kaydirma yazilamadi",
        2,
        0,
        "bool",
        True,
    ),
    "reverse": ("FlipFlopWheel", "Dogal kaydirma yazilamadi", 1, 0, "eq", None),
}


def _pointer_reader(
    tgt: str,
) -> tuple[Callable[[], bool | None], Callable[[bool], str | None], str] | None:
    label = _POINTER_LABELS.get(tgt)
    if label is None and tgt in _POINTER_SPI:
        label = str(_SPI_SWITCH[tgt][3])
    if label is None:
        return None
    return _bound_reader(f"_{tgt}_get", f"_{tgt}_set", label)


def pointerfx_control(target: str, action: str = "get") -> dict:
    """vanish / trails / inactive / clicklock / swap / reverse / sonar."""
    raw = (target or "").strip().lower()
    tgt = _POINTER_ALIASES.get(raw, raw)
    act = _radio_act(action)
    dword = _POINTER_DWORD.get(tgt)
    if dword is not None:
        name, err, on_val, off_val, read, missing = dword
        return _host()._dword_radio(
            action,
            path=_SNAP_DESK,
            name=name,
            result_key="pointerfx",
            err=err,
            invalid="Gecersiz imlec eylemi: {action}",
            on_value=on_val,
            off_value=off_val,
            read=read,
            missing_on=missing,
            target=tgt,
            prepared=act,
        )
    reader = _pointer_reader(tgt)
    if reader is None:
        return _host()._fail("invalid_action", f"Gecersiz imlec hedefi: {target}")
    getter, setter, label = reader
    return _host()._bool_radio(
        action,
        getter=getter,
        setter=setter,
        result_key="pointerfx",
        unread=f"{label} okunamadi",
        invalid="Gecersiz imlec eylemi: {action}",
        target=tgt,
        prepared=act,
    )


_AUTOPLAY_KEY = (
    r"HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\AutoplayHandlers"
)


def autoplay_control(action: str = "get") -> dict:
    """on / off / toggle / get — otomatik oynatma. oynat = bosluk."""
    return _host()._dword_radio(
        action,
        path=_AUTOPLAY_KEY,
        name="DisableAutoplay",
        result_key="autoplay",
        err="Otomatik oynatma yazilamadi",
        invalid="Gecersiz otomatik oynatma eylemi: {action}",
        on_value=0,
        off_value=1,
        read="neq_off",
    )


_MONO_KEY = r"HKCU:\Software\Microsoft\Multimedia\Audio"


def mono_control(action: str = "get") -> dict:
    """on / off / toggle / get — mono ses. sesi kapat mute kalir."""
    return _host()._dword_radio(
        action,
        path=_MONO_KEY,
        name="AccessibilityMonoMixState",
        result_key="mono",
        err="Mono ses yazilamadi",
        invalid="Gecersiz mono ses eylemi: {action}",
        read="eq",
    )


def _gamma_ramps(blue: float, green: float):
    import ctypes

    ramp_t = (ctypes.c_ushort * 256) * 3
    ramp = ramp_t()
    for i in range(256):
        v = i * 257
        ramp[0][i] = v
        ramp[1][i] = min(65535, int(v * green))
        ramp[2][i] = min(65535, int(v * blue))
    return ramp


def _gamma_set(blue: float, green: float) -> str | None:
    try:
        import ctypes

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        gdi32 = getattr(getattr(ctypes, "windll", None), "gdi32", None)
        if user32 is None or gdi32 is None:
            return "Gece isigi yalnizca Windows"
        hdc = user32.GetDC(0)
        if not hdc:
            return "Ekran baglami alinamadi"
        try:
            ramp = _gamma_ramps(blue, green)
            if not gdi32.SetDeviceGammaRamp(hdc, ctypes.byref(ramp)):
                return "Renk sicakligi ayarlanamadi"
        finally:
            user32.ReleaseDC(0, hdc)
        return None
    except Exception as e:
        return str(e)


_NIGHTLIGHT_STATE = (
    r"Software\Microsoft\Windows\CurrentVersion\CloudStore\Store\DefaultAccount\Current"
    r"\default$windows.data.bluelightreduction.bluelightreductionstate"
    r"\windows.data.bluelightreduction.bluelightreductionstate"
)


_NIGHTLIGHT_OFF = bytes.fromhex("434201000a0201002a2a000000")


def _nightlight_from_blob(data: bytes) -> bool | None:
    """0x15 acik, 0x13 veya fabrika blogu kapali. Diger duzenler None."""
    if data == _NIGHTLIGHT_OFF:
        return False
    if len(data) > 18:
        mark = data[18]
        if mark == 0x15:
            return True
        if mark == 0x13:
            return False
    return None


def _nightlight_blob() -> bytes | None:
    import winreg

    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, _NIGHTLIGHT_STATE)
    except OSError:
        return None
    try:
        raw, _typ = winreg.QueryValueEx(key, "Data")
    except OSError:
        return None
    finally:
        key.Close()
    if not isinstance(raw, (bytes, bytearray)):
        return None
    return bytes(raw)


def _nightlight_enabled() -> bool | None:
    raw = _nightlight_blob()
    if raw is None:
        return None
    return _nightlight_from_blob(raw)


def _nightlight_can_write(data: bytes) -> bool:
    return len(data) >= 24 and data[18] in (0x13, 0x15)


def _nightlight_bump(buf: bytearray) -> None:
    for index in range(10, 15):
        if index >= len(buf):
            return
        if buf[index] != 0xFF:
            buf[index] = (buf[index] + 1) & 0xFF
            return


def _nightlight_apply(data: bytes, on: bool) -> bytes | None:
    """Bilinen uzun kayitta 0x13/0x15 cevirir. Fabrika blogu None."""
    if not _nightlight_can_write(data):
        return None
    want = 0x15 if on else 0x13
    if data[18] == want:
        return bytes(data)
    buf = bytearray(data)
    _nightlight_bump(buf)
    buf[18] = want
    if on:
        buf[23:23] = b"\x10\x00"
    elif len(buf) >= 25:
        del buf[23:25]
    return bytes(buf)


def _nightlight_write(on: bool) -> str | None:
    import winreg

    current = _host()._nightlight_blob()
    if current is None:
        return "Gece isigi kaydi yok"
    updated = _nightlight_apply(current, on)
    if updated is None:
        return "Gece isigi kaydi yazilamadi"
    try:
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            _NIGHTLIGHT_STATE,
            0,
            winreg.KEY_SET_VALUE,
        )
    except OSError:
        return "Gece isigi kaydi yazilamadi"
    try:
        winreg.SetValueEx(key, "Data", 0, winreg.REG_BINARY, updated)
    except OSError:
        return "Gece isigi kaydi yazilamadi"
    finally:
        key.Close()
    return None


def _gamma_is_night() -> bool | None:
    try:
        import ctypes

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        gdi32 = getattr(getattr(ctypes, "windll", None), "gdi32", None)
        if user32 is None or gdi32 is None:
            return None
        hdc = user32.GetDC(0)
        if not hdc:
            return None
        try:
            ramp_t = (ctypes.c_ushort * 256) * 3
            ramp = ramp_t()
            if not gdi32.GetDeviceGammaRamp(hdc, ctypes.byref(ramp)):
                return None
            red = int(ramp[0][255])
            blue = int(ramp[2][255])
            if red <= 0:
                return False
            return blue < int(red * 0.75)
        finally:
            user32.ReleaseDC(0, hdc)
    except Exception:
        return None


def nightlight_control(action: str) -> dict:
    """on / off / toggle. Bilinen kayit Windows gece isigini yazar; kisa kayit gama."""
    act = _radio_act(action, on=PLAIN_ON, off=PLAIN_OFF)
    if act == "get":
        state = _host()._nightlight_enabled()
        if state is None:
            return _host()._fail("unsupported", "Gece isigi okunamadi")
        return {
            "ok": True,
            "nightlight": "on" if state else "off",
            "record": True,
        }

    blob = _host()._nightlight_blob()
    if blob is not None and _nightlight_can_write(blob):

        def _reg_get() -> bool | None:
            raw = _host()._nightlight_blob()
            if raw is None:
                return None
            return _nightlight_from_blob(raw)

        def _reg_set(on: bool) -> str | None:
            return _host()._nightlight_write(on)

        return _host()._bool_radio(
            action,
            getter=_reg_get,
            setter=_reg_set,
            result_key="nightlight",
            unread="Gece isigi okunamadi",
            invalid="Gecersiz gece isigi eylemi: {action}",
            prepared=act,
        )

    detail: dict[str, bool] = {}

    def _set(on: bool) -> str | None:
        detail["gamma"] = True
        return _host()._gamma_set(0.55, 0.82) if on else _host()._gamma_set(1.0, 1.0)

    return _host()._bool_radio(
        action,
        getter=_host()._gamma_is_night,
        setter=_set,
        result_key="nightlight",
        unread="Gece isigi okunamadi",
        invalid="Gecersiz gece isigi eylemi: {action}",
        prepared=act,
        extra=detail,
    )
