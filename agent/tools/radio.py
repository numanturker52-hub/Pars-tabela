"""Ac-kapa yazicilari. Yamali isimler cagri aninda actions modulunden okunur."""

from __future__ import annotations

from collections.abc import Callable
from typing import TypeVar

from agent.act_words import _radio_act
from agent.coerce import clamp_int

_ChoiceT = TypeVar("_ChoiceT")


def _mod():
    import agent.tools.actions as actions

    return actions


def _dword_on(cur: int | None, read: str, on_value: int, off_value: int) -> bool:
    if read == "missing_on":
        return True if cur is None else bool(cur)
    if read == "eq":
        return cur == on_value
    if read == "neq_off":
        return cur != off_value
    return bool(cur)


def _device_radio(
    action: str,
    *,
    listed: dict,
    rows_key: str,
    id_key: str,
    enabled: bool,
    result_key: str,
    missing: str,
    err: str,
    invalid: str,
    cmd_on: str,
    cmd_off: str,
    cmd_arg: str,
    prepared: str | None = None,
    get_as_listed: bool = False,
    extra: dict | None = None,
) -> dict:
    """Listelenmis aygit ac-kapa. Yeni aygit bu cagriya bir satir."""
    host = _mod()
    act = prepared if prepared is not None else _radio_act(action)
    if not listed.get("ok"):
        return listed
    rows = list(listed.get(rows_key) or [])
    if act == "get" and get_as_listed:
        return listed
    if not rows:
        return host._fail("unsupported", missing)
    if act == "get":
        return {"ok": True, result_key: "on" if enabled else "off", "read": True}
    if act == "toggle":
        act = "off" if enabled else "on"
    if act not in {"on", "off"}:
        return host._fail("invalid_action", invalid.format(action=action))
    failed = host._device_apply(
        rows,
        id_key=id_key,
        on=act == "on",
        cmd_on=cmd_on,
        cmd_off=cmd_off,
        cmd_arg=cmd_arg,
        err=err,
    )
    if failed is not None:
        return failed
    out = {"ok": True, result_key: act}
    if extra:
        out.update(extra)
    return out


def _dword_radio(
    action: str,
    *,
    path: str,
    name: str,
    result_key: str,
    err: str,
    invalid: str,
    on_value: int = 1,
    off_value: int = 0,
    read: str = "bool",
    refresh: bool = False,
    admin: bool = False,
    fallback: tuple[str, str] | None = None,
    write_name: str | None = None,
    also: tuple[tuple[str, str], ...] = (),
    also_must_ok: bool = False,
    target: str | None = None,
    prepared: str | None = None,
    missing_on: bool | None = None,
    after: Callable[[], None] | None = None,
) -> dict:
    """HKCU/HKLM DWORD ac-kapa. Yeni anahtar bu cagriya bir satir."""
    host = _mod()
    act = prepared if prepared is not None else _radio_act(action)

    def _row(state: str, *, status: bool = False) -> dict:
        out = {"ok": True, result_key: state}
        if target is not None:
            out["target"] = target
        if status:
            out["read"] = True
        return out

    cur = host._reg_dword(path, name)
    if cur is None and fallback is not None:
        cur = host._reg_dword(fallback[0], fallback[1])
    if missing_on is None:
        on = _dword_on(cur, read, on_value, off_value)
    else:
        on = missing_on if cur is None else cur == on_value
    if act == "get":
        return _row("on" if on else "off", status=True)
    if act == "toggle":
        act = "off" if on else "on"
    if act not in {"on", "off"}:
        return host._fail("invalid_action", invalid.format(action=action))
    value = on_value if act == "on" else off_value

    def _store(reg_path: str, reg_name: str) -> dict | None:
        written = host._reg_set_dword(reg_path, reg_name, value)
        if written.get("ok"):
            return None
        raw = written.get("error") or written.get("stderr")
        if admin:
            return host._fail_admin(raw, err)
        return host._fail("unsupported", raw or err)

    failed = _store(path, write_name or name)
    if failed is not None:
        return failed
    for extra_path, extra_name in also:
        extra_failed = _store(extra_path, extra_name)
        if also_must_ok and extra_failed is not None:
            return extra_failed
    if refresh:
        host._explorer_refresh()
    if after is not None:
        after()
    return _row(act)


def _bool_radio(
    action: str,
    *,
    getter: Callable[[], bool | str | None],
    setter: Callable[[bool], str | dict | None],
    result_key: str,
    unread: str,
    invalid: str,
    target: str | None = None,
    prepared: str | None = None,
    after: Callable[[], None] | None = None,
    read_first: bool = False,
    extra: dict | None = None,
    on_label: str = "on",
    off_label: str = "off",
    skip_same: bool = False,
) -> dict:
    """Bool ac-kapa. Okuma None veya hata metni ise durur; yazma hata metni doner."""
    host = _mod()
    act = prepared if prepared is not None else _radio_act(action)

    def _named(state: str) -> str:
        if state == "on":
            return on_label
        if state == "off":
            return off_label
        return state

    def _row(state: str, *, status: bool = False) -> dict:
        out = {"ok": True, result_key: _named(state)}
        if target is not None:
            out["target"] = target
        if extra:
            out.update(extra)
        if status:
            out["read"] = True
        return out

    current: bool | None = None
    if read_first or skip_same or act in {"get", "toggle"}:
        got = getter()
        if isinstance(got, str):
            return host._fail("unsupported", got)
        if got is None:
            return host._fail("unsupported", unread)
        current = got
        if act == "get":
            return _row("on" if current else "off", status=True)
        if act == "toggle":
            act = "off" if current else "on"
    if act not in {"on", "off"}:
        return host._fail("invalid_action", invalid.format(action=action))
    if skip_same and current is not None and current == (act == "on"):
        return _row(act)
    err = setter(act == "on")
    if isinstance(err, dict):
        return err
    if err:
        return host._fail("unsupported", err)
    if after is not None:
        after()
    return _row(act)


def _level_radio(
    action: str,
    *,
    getter: Callable[[], int | None],
    setter: Callable[[int], str | None],
    result_key: str,
    unread: str,
    invalid: str,
    lo: int = 0,
    hi: int = 100,
    step: int = 10,
    missing: int | None = None,
    set_value: int = 50,
    prepared: str | None = None,
) -> dict:
    """Sayi seviyesi. get okur; up/down adimlar; set sinira ceker."""
    host = _mod()
    act = prepared if prepared is not None else (action or "get").strip().lower()
    if act == "get":
        cur = getter()
        if cur is None:
            return host._fail("unsupported", unread)
        return {"ok": True, result_key: cur}
    if act in {"up", "down"}:
        cur = getter()
        if cur is None:
            if missing is None:
                return host._fail("unsupported", unread)
            cur = missing
        target = min(hi, cur + step) if act == "up" else max(lo, cur - step)
    elif act == "set":
        target = clamp_int(set_value, default=(lo + hi) // 2, lo=lo, hi=hi)
    else:
        return host._fail("invalid_action", invalid.format(action=action))
    err = setter(target)
    if err:
        return host._fail("unsupported", err)
    return {"ok": True, result_key: target}


def _choice_radio(
    action: str,
    *,
    choices: dict[str, _ChoiceT],
    setter: Callable[[_ChoiceT], dict | None],
    result_key: str,
    invalid: str,
    getter: Callable[[], str | dict] | None = None,
    prepared: str | None = None,
    extra: dict | None = None,
    repeat: int = 1,
) -> dict:
    """Adlandirilmis secim. Okuma varsa get metin doner; yazma hatayi birakir."""
    host = _mod()
    act = prepared if prepared is not None else (action or "get").strip().lower()
    if act == "get" and getter is not None:
        cur = getter()
        if isinstance(cur, dict):
            return cur
        return {"ok": True, result_key: cur}
    value = choices.get(act)
    if value is None:
        return host._fail("invalid_action", invalid.format(action=action))
    for _ in range(repeat):
        err = setter(value)
        if err is not None:
            return err
    out = {"ok": True, result_key: act}
    if extra:
        out.update(extra)
    return out


def _pick_radio(
    action: str,
    *,
    rows: list[dict],
    result_key: str,
    allowed: frozenset[str],
    match: Callable[[dict, str], bool],
    setter: Callable[[dict], str | None],
    missing: str,
    invalid: str,
    prepared: str | None = None,
    get_extra: dict | None = None,
    chosen_key: str = "device",
    name_key: str = "name",
) -> dict:
    """Listeden bir satir secer. get listeyi birakir; yoksa hedef adini soyler."""
    host = _mod()
    act = prepared if prepared is not None else (action or "get").strip().lower()
    if act == "get":
        out: dict = {"ok": True, result_key: "get"}
        if get_extra:
            out.update(get_extra)
        return out
    if act not in allowed:
        return host._fail("invalid_action", invalid.format(action=action))
    chosen = next((row for row in rows if match(row, act)), None)
    if chosen is None:
        return host._fail("unsupported", missing.format(action=act))
    err = setter(chosen)
    if err:
        return host._fail("unsupported", err)
    return {"ok": True, result_key: act, chosen_key: str(chosen.get(name_key) or "")}
