"""Tek sozcuk cevirisi. Sema ve kontrol ayni kumeyi okur."""

from __future__ import annotations

from collections.abc import Collection, Mapping


def _to(words: Collection[str], label: str) -> dict[str, str]:
    return {word: label for word in words}


def _act(
    action: str,
    words: Mapping[str, str] | None = None,
    *,
    default: str = "get",
    on: Collection[str] | None = None,
    off: Collection[str] | None = None,
    radio: bool = False,
    allow: Collection[str] | None = None,
) -> str | None:
    """Sozcukten sonuc uretir. allow disindaki ham sozcuk None doner."""
    raw = (action or default).strip().lower()
    if allow is not None and raw not in allow:
        return None
    table: dict[str, str] = {}
    if radio:
        table.update({"status": "get", "read": "get", "durum": "get"})
        on_words = {"ac", "aç", "enable"} if on is None else on
        off_words = {"kapat", "disable"} if off is None else off
        for word in on_words:
            table[word] = "on"
        for word in off_words:
            table[word] = "off"
    if words:
        table.update(words)
    return table.get(raw, raw)


def _map_act(action: str, aliases: Mapping[str, str], *, default: str) -> str:
    """Bos eylemi varsayilana ceker, sonra sozlukten cevirir."""
    found = _act(action, aliases, default=default)
    return default if found is None else found


def _radio_act(
    action: str,
    *,
    on: Collection[str] | None = None,
    off: Collection[str] | None = None,
) -> str:
    """Durum, ac ve kapat sozcuklerini cevirir. on/off verilirse o kume gecerli."""
    found = _act(action, radio=True, on=on, off=off, default="get")
    return "get" if found is None else found


def take(
    value: object,
    words: Mapping[str, str] | None = None,
    *,
    default: str,
    radio: bool = False,
    on: Collection[str] | None = None,
    off: Collection[str] | None = None,
) -> str:
    """Sema dogrulayicisi. Bilinmeyen sozcuk oldugu gibi kalir."""
    raw = default if value is None or value == "" else str(value)
    found = _act(raw, words, default=default, radio=radio, on=on, off=off)
    return default if found is None else found


_GET = ("status", "read", "durum")
_GET_SHORT = ("status", "read")

PLAIN_ON = frozenset({"ac", "enable"})
PLAIN_OFF = frozenset({"kapat", "disable"})
BT_ON = frozenset({"ac", "baglan", "connect", "enable"})
BT_OFF = frozenset({"kapat", "kes", "disconnect", "disable"})
FOCUS_ON = frozenset({"ac", "enable", "dnd"})
FOCUS_OFF = PLAIN_OFF
PRIV_ON = frozenset({"ac", "enable", "allow", "izin"})
PRIV_OFF = frozenset({"kapat", "disable", "deny", "kes"})
EXPL_ON = frozenset({"ac", "enable", "goster", "göster", "show"})
EXPL_OFF = frozenset({"kapat", "disable", "gizle", "hide"})
A11Y_ON = frozenset({"ac", "enable", "goster", "göster"})
A11Y_OFF = frozenset({"kapat", "disable", "durdur", "gizle"})
TASK_ON = frozenset({"ac", "enable", "goster", "göster"})
TASK_OFF = EXPL_OFF
IDLE_NEVER_WORDS = frozenset({"never", "on", "ac", "aç", "none", "0"})
IDLE_DEFAULT_WORDS = frozenset({"default", "off", "kapat", "timed"})

_VOLUME_ACT = {
    "kapat": "mute",
    "kes": "mute",
    "sustur": "mute",
    "off": "mute",
    "sessiz": "mute",
    "ac": "unmute",
    "aç": "unmute",
    "on": "unmute",
    "status": "get",
    "read": "get",
    "durum": "get",
}
_MEDIA_ACT = {"pause": "play", "toggle": "play"}
_BRIGHT_ACT = _to(_GET_SHORT, "get")
_THEME_DARK = ("dark", "night", "karanlik")
_THEME_LIGHT = ("light", "aydinlik")
_THEME_ACT = {
    **_to(_GET_SHORT, "get"),
    **_to(_THEME_DARK, "off"),
    **_to(_THEME_LIGHT, "on"),
}
_THEME_SCHEMA = {
    **_to(_GET_SHORT, "get"),
    **_to(_THEME_DARK, "dark"),
    **_to(_THEME_LIGHT, "light"),
}
_THEME_ALLOW = frozenset(_THEME_ACT) | {"get", "toggle"}
_PLAYBACK_ACT = {
    "hoparlor": "speaker",
    "hoparlör": "speaker",
    "speaker": "speaker",
    "speakers": "speaker",
    "kulaklik": "headphone",
    "kulaklık": "headphone",
    "headphone": "headphone",
    "headset": "headphone",
    "durum": "get",
    "status": "get",
}
_WIFI_ACT = {
    "kes": "disconnect",
    "disconnect": "disconnect",
    "kapat": "off",
    "disable": "off",
    "off": "off",
    "baglan": "connect",
    "connect": "connect",
    "ac": "on",
    "aç": "on",
    "enable": "on",
    "on": "on",
}
_RADIO_SCHEMA = {
    **_to(_GET, "get"),
    **_to(BT_ON | FOCUS_ON | PLAIN_ON, "on"),
    **_to(BT_OFF | FOCUS_OFF | PLAIN_OFF, "off"),
}
_PRIV_SCHEMA = {**_to(_GET, "get"), **_to(PRIV_ON, "on"), **_to(PRIV_OFF, "off")}
_EXPL_SCHEMA = {**_to(_GET, "get"), **_to(EXPL_ON, "on"), **_to(EXPL_OFF, "off")}
_A11Y_SCHEMA = {**_to(_GET, "get"), **_to(A11Y_ON, "on"), **_to(A11Y_OFF, "off")}
_TASK_SCHEMA = {
    **_to(_GET, "get"),
    **_to(TASK_ON, "on"),
    **_to(TASK_OFF, "off"),
    **_to(("sola", "sol", "left"), "left"),
    **_to(("orta", "ortala", "center"), "center"),
}
_IDLE_SCHEMA = {
    **_to(_GET, "get"),
    **_to(IDLE_NEVER_WORDS, "never"),
    **_to(IDLE_DEFAULT_WORDS, "default"),
}
