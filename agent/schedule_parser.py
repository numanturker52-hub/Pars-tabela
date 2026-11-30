from __future__ import annotations

import re
from datetime import datetime, timedelta

from agent.fallback import normalize_instruction

# ASCII + Turkce tipografik kesme: 10:00'da / 10:00’da
_APOS = r"[''`´\u2018\u2019]"
_DA_DE = rf"{_APOS}?(?:d[ae]|t[ae])"


def _parse_time(h: str, m: str) -> tuple[int, int]:
    return int(h), int(m)


def _at_on(base: datetime, hour: int, minute: int) -> datetime:
    """Verilen referans gununde saat/dakika uretir (datetime.now kullanmaz)."""
    return base.replace(hour=hour, minute=minute, second=0, microsecond=0)


def _next_clock(clock: datetime, hour: int, minute: int) -> datetime:
    """Bugun bu saat gecmediyse bugun, gectiyse yarin."""
    dt = _at_on(clock, hour, minute)
    if dt <= clock:
        dt += timedelta(days=1)
    return dt


def _once_at(clock: datetime, hour: int, minute: int, instruction: str) -> dict | None:
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None
    dt = _next_clock(clock, hour, minute)
    return {
        "schedule_type": "once",
        "schedule_value": dt.strftime("%Y-%m-%d %H:%M:%S"),
        "instruction": instruction,
    }


def _daily_at(hour: int, minute: int, instruction: str) -> dict | None:
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None
    return {
        "schedule_type": "daily",
        "schedule_value": f"{hour:02d}:{minute:02d}",
        "instruction": instruction,
    }


def _ask_body(hour: int, minute: int, repeat: str = "once") -> dict:
    return {
        "action": "ask_schedule_body",
        "hour": hour,
        "minute": minute,
        "repeat": repeat,
    }


def compute_next_run(
    schedule_type: str,
    schedule_value: str,
    after: datetime | None = None,
) -> datetime | None:
    """schedule_value formatlari:
    once:   2026-07-08 14:30:00
    daily:  08:30
    weekly: mon,08:30  (mon tue wed thu fri sat sun)
    interval: 300  (saniye)
    """
    base = after or datetime.now()
    st = schedule_type.lower().strip()
    sv = schedule_value.strip()

    if st == "once":
        sv_norm = sv.replace("T", " ", 1)
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
            try:
                dt = datetime.strptime(sv_norm, fmt)
                return dt if dt > base else None
            except ValueError:
                continue
        return None

    if st == "daily":
        m = re.match(r"^(\d{1,2})[:.](\d{2})$", sv)
        if not m:
            return None
        hour, minute = _parse_time(m.group(1), m.group(2))
        candidate = _at_on(base, hour, minute)
        if candidate <= base:
            candidate += timedelta(days=1)
        return candidate

    if st == "weekly":
        m = re.match(r"^([a-z]{3})\s*,?\s*(\d{1,2})[:.](\d{2})$", sv.lower())
        if not m:
            return None
        day_map = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}
        target_dow = day_map.get(m.group(1))
        if target_dow is None:
            return None
        hour, minute = _parse_time(m.group(2), m.group(3))
        candidate = _at_on(base, hour, minute)
        days_ahead = (target_dow - candidate.weekday()) % 7
        if days_ahead == 0 and candidate <= base:
            days_ahead = 7
        return candidate + timedelta(days=days_ahead)

    if st == "interval":
        try:
            seconds = int(sv)
            if seconds < 10:
                seconds = 10
            return base + timedelta(seconds=seconds)
        except ValueError:
            return None

    return None


_COMMANDISH_RE = re.compile(
    r"(?i)^(bildirim|notify|listele|list\b|oku\b|sil\b|planla|zamanla|"
    r"ps:|cmd:|ac\s+|aç\s+|open\s+|indeksle|izle\s+|ekran)"
)


def is_notify_instruction(instruction: str) -> bool:
    low = (instruction or "").strip().lower()
    return bool(re.match(r"(?:bildirim\s+g[oö]ster|notify)\b", low))


def reminder_instruction(body: str) -> str:
    """Serbest hatirlatma metnini bildirim komutuna cevirir."""
    text = (body or "").strip()
    text = re.sub(r"(?i)^(hatirlat|hatırlat|remind(?:\s+me)?(?:\s+to)?)\s+", "", text).strip()
    text = re.sub(r"(?i)^(icin|için|:|-)\s+", "", text).strip()
    if not text:
        text = "Hatirlatma"
    if _COMMANDISH_RE.match(text):
        return text
    return f"bildirim goster {text}"


def _unit_to_minutes(count: int, unit: str) -> int:
    u = (unit or "").lower()
    if u.startswith("saat") or u.startswith("hour"):
        return max(1, count * 60)
    return max(1, count)


def build_reminder(
    message: str,
    minutes: int = 0,
    hours: int = 0,
    at: str = "",
    now: datetime | None = None,
) -> dict:
    """Once tipinde hatirlatma gorevi uretir."""
    clock = now or datetime.now()
    instr = reminder_instruction(message)
    at_raw = (at or "").strip()
    if at_raw:
        m = re.match(r"^(\d{1,2})[:.](\d{2})$", at_raw)
        if not m:
            return {"ok": False, "error": "at HH:MM olmali"}
        hh, mm = int(m.group(1)), int(m.group(2))
        if hh > 23 or mm > 59:
            return {"ok": False, "error": "gecersiz saat"}
        dt = clock.replace(hour=hh, minute=mm, second=0, microsecond=0)
        if dt <= clock:
            dt += timedelta(days=1)
    else:
        total = max(0, int(hours or 0)) * 60 + max(0, int(minutes or 0))
        if total <= 0:
            total = 5
        dt = clock + timedelta(minutes=total)
    return {
        "ok": True,
        "schedule_type": "once",
        "schedule_value": dt.strftime("%Y-%m-%d %H:%M:%S"),
        "instruction": instr,
        "name": "hatirlatma",
    }


def complete_pending_schedule(
    pending: dict,
    body: str,
    now: datetime | None = None,
) -> dict | None:
    """ask_schedule_body sonrasindaki komutu kayitli saatle birlestirir."""
    text = (body or "").strip()
    if not text or pending.get("hour") is None:
        return None
    try:
        hh = int(pending["hour"])
        mm = int(pending.get("minute") or 0)
    except (TypeError, ValueError):
        return None
    if not (0 <= hh <= 23 and 0 <= mm <= 59):
        return None
    clock = now or datetime.now()
    if (pending.get("repeat") or "once") == "daily":
        return _daily_at(hh, mm, text)
    return _once_at(clock, hh, mm, text)


def parse_schedule_instruction(text: str, now: datetime | None = None) -> dict | None:
    """Turkce zamanlama talimatini SQL gorev kaydina cevirir."""
    t = normalize_instruction(text)
    low = t.lower()
    clock = now or datetime.now()

    # planla her gun 08:30 listele C:\Users
    m = re.match(
        rf"(?i)(?:planla|zamanla|zamanlı|zamanli)\s+"
        rf"(?:her\s*g[üu]n|hergun)\s+"
        rf"(?:saat\s+)?(\d{{1,2}})[:.](\d{{2}})\s*"
        rf"(?:{_DA_DE})?\s*(.*)$",
        t,
    )
    if m:
        hh, mm, instr = int(m.group(1)), int(m.group(2)), m.group(3).strip()
        if not instr:
            return _ask_body(hh, mm, "daily")
        return _daily_at(hh, mm, instr)

    # her gun 08:00 … — planla oneki olmadan
    m = re.match(
        rf"(?i)^(?:her\s*g[üu]n|hergun)\s+"
        rf"(?:saat\s+)?(\d{{1,2}})[:.](\d{{2}})\s*"
        rf"(?:{_DA_DE})?\s*(.*)$",
        t,
    )
    if m:
        hh, mm, instr = int(m.group(1)), int(m.group(2)), m.group(3).strip()
        if not instr:
            return _ask_body(hh, mm, "daily")
        return _daily_at(hh, mm, instr)

    # planla saat 18:00'de ... / planla 10:00 da ... — tek sefer (sonraki olusum)
    m = re.match(
        rf"(?i)(?:planla|zamanla)\s+"
        rf"(?:saat\s+)?(\d{{1,2}})[:.](\d{{2}})\s*"
        rf"(?:{_DA_DE})?\s*(.*)$",
        t,
    )
    if m:
        hh, mm, instr = int(m.group(1)), int(m.group(2)), m.group(3).strip()
        if not instr:
            return _ask_body(hh, mm, "once")
        return _once_at(clock, hh, mm, instr)

    # planla yarin 14:30 ...
    m = re.match(
        r"(?i)(?:planla|zamanla)\s+yar[ıi]n\s+"
        r"(?:saat\s+)?(\d{1,2})[:.](\d{2})\s*(.+)",
        t,
    )
    if m:
        hh, mm, instr = int(m.group(1)), int(m.group(2)), m.group(3).strip()
        dt = (clock + timedelta(days=1)).replace(
            hour=hh,
            minute=mm,
            second=0,
            microsecond=0,
        )
        return {
            "schedule_type": "once",
            "schedule_value": dt.strftime("%Y-%m-%d %H:%M:%S"),
            "instruction": instr,
        }

    # hatirlat 5 dakika sonra ...
    m = re.match(
        r"(?i)^(?:hatirlat|hatırlat|remind(?:\s+me)?)\s+"
        r"(\d+)\s*(dakika|dk|minutes?|mins?|saat|hours?)\s+sonra\s+(?:to\s+)?(.+)$",
        t,
    )
    if m:
        mins = _unit_to_minutes(int(m.group(1)), m.group(2))
        return build_reminder(m.group(3), minutes=mins, now=clock)

    # hatirlat 18:30 ...
    m = re.match(
        rf"(?i)^(?:hatirlat|hatırlat)\s+(?:saat\s+)?(\d{{1,2}})[:.](\d{{2}})\s*"
        rf"(?:{_DA_DE})?\s+(.+)$",
        t,
    )
    if m:
        return build_reminder(m.group(3), at=f"{int(m.group(1)):02d}:{m.group(2)}", now=clock)

    # 5 dakika sonra [hatirlat] ...
    m = re.match(
        r"(?i)^(?:(?:planla|zamanla)\s+)?"
        r"(\d+)\s*(dakika|dk|minutes?|mins?|saat|hours?)\s+sonra"
        r"(?:\s+(?:hatirlat|hatırlat|remind(?:\s+me)?(?:\s+to)?))?"
        r"\s*(?:icin|için|:)?\s*(.+)$",
        t,
    )
    if m:
        mins = _unit_to_minutes(int(m.group(1)), m.group(2))
        return build_reminder(m.group(3), minutes=mins, now=clock)

    # in 5 minutes ...
    m = re.match(
        r"(?i)^(?:remind(?:\s+me)?(?:\s+to)?\s+)?in\s+(\d+)\s+"
        r"(minutes?|hours?|mins?)\s+(?:to\s+)?(.+)$",
        t,
    )
    if m:
        mins = _unit_to_minutes(int(m.group(1)), m.group(2))
        return build_reminder(m.group(3), minutes=mins, now=clock)

    # planla 5 dakikada bir ...
    m = re.match(
        r"(?i)(?:planla|zamanla)\s+(\d+)\s+dakikada\s+bir\s+(.+)",
        t,
    )
    if m:
        minutes = int(m.group(1))
        return {
            "schedule_type": "interval",
            "schedule_value": str(max(10, minutes * 60)),
            "instruction": m.group(2).strip(),
        }

    # planla 2026-07-08 14:30 ...
    m = re.match(
        r"(?i)(?:planla|zamanla)\s+"
        r"(\d{4}-\d{2}-\d{2}\s+\d{1,2}[:.]\d{2})\s+(.+)",
        t,
    )
    if m:
        raw_dt = m.group(1).replace(".", ":")
        if len(raw_dt.split(":")) == 2:
            raw_dt += ":00"
        parts = raw_dt.split(" ")
        time_parts = parts[1].split(":")
        second = time_parts[2] if len(time_parts) > 2 else "00"
        parts[1] = f"{int(time_parts[0]):02d}:{time_parts[1]}:{second}"
        return {
            "schedule_type": "once",
            "schedule_value": f"{parts[0]} {parts[1]}",
            "instruction": m.group(2).strip(),
        }

    # pazartesi 09:00 ...
    m = re.match(
        r"(?i)(?:planla|zamanla)\s+"
        r"(pazartesi|sal[ıi]|carsamba|çar[sş]amba|per[sş]embe|cuma|cumartesi|pazar|"
        r"monday|tuesday|wednesday|thursday|friday|saturday|sunday|mon|tue|wed|thu|fri|sat|sun)\s+"
        r"(?:saat\s+)?(\d{1,2})[:.](\d{2})\s*(.+)",
        t,
    )
    if m:
        day_tr = {
            "pazartesi": "mon",
            "sali": "tue",
            "salı": "tue",
            "carsamba": "wed",
            "çarsamba": "wed",
            "carşamba": "wed",
            "persembe": "thu",
            "perşembe": "thu",
            "cuma": "fri",
            "cumartesi": "sat",
            "pazar": "sun",
            "monday": "mon",
            "tuesday": "tue",
            "wednesday": "wed",
            "thursday": "thu",
            "friday": "fri",
            "saturday": "sat",
            "sunday": "sun",
        }
        day_raw = m.group(1).lower().replace("ş", "s").replace("ı", "i").replace("ç", "c")
        dow = day_tr.get(day_raw, day_raw[:3])
        hh_s, mm_s, instr = m.group(2), m.group(3), m.group(4).strip()
        return {
            "schedule_type": "weekly",
            "schedule_value": f"{dow},{int(hh_s):02d}:{mm_s}",
            "instruction": instr,
        }

    if low in (
        "gorevler",
        "zamanlanmis gorevler",
        "zamanlanmış görevler",
        "planlar",
        "tasks",
        "gorevler listele",
    ) or (
        re.search(
            r"(?i)(zamanlanm|zamnalanm|zimmetl)\w*\s+g[oö]rev",
            t,
        )
        and re.search(r"(?i)(h?gaz[iı]r|haz[iı]r|liste|var\s*m[iı]|neler)", t)
        and not re.search(r"(?i)(iptal|durdur|sil|baslat|aktif)", t)
    ):
        return {"action": "list_tasks"}

    m = re.search(
        rf"(?i)(?:her\s*g[üu]n\s+)?saat\s*(\d{{1,2}})[:.](\d{{2}}).{{0,40}}g[oö]rev\s+verece",
        t,
    )
    if m:
        repeat = "daily" if re.search(r"(?i)her\s*g[üu]n", t) else "once"
        return _ask_body(int(m.group(1)), int(m.group(2)), repeat)

    if re.search(
        r"(?i)(neden|ni[cç]in|niye).{0,30}(zimmet|zamanl[iı]|planlan)",
        t,
    ):
        return {"action": "explain_schedule"}

    # saat 10:00'da … / saat10:00 da … — planla oneki olmadan, tek sefer
    m = re.match(
        rf"(?i)^(?:(?:planla|zamanla)\s+)?"
        rf"saat\s*(\d{{1,2}})[:.](\d{{2}})\s*"
        rf"(?:{_DA_DE})\s+"
        rf"(?!(?:bir\s+)?g[oö]rev\s+verece)"
        rf"(.+)$",
        t,
    )
    if m:
        hh, mm, instr = int(m.group(1)), int(m.group(2)), m.group(3).strip()
        if instr:
            return _once_at(clock, hh, mm, instr)

    # 13:35 de google chrome ac — "saat" / "planla" olmadan tek sefer
    m = re.match(
        rf"(?i)^(\d{{1,2}})[:.](\d{{2}})\s*"
        rf"(?:{_DA_DE})\s+"
        rf"(?!(?:bir\s+)?g[oö]rev\s+verece)"
        rf"(.+)$",
        t,
    )
    if m:
        hh, mm, instr = int(m.group(1)), int(m.group(2)), m.group(3).strip()
        if instr:
            return _once_at(clock, hh, mm, instr)

    m = re.match(r"(?i)(?:gorev iptal|iptal gorev|görev iptal|task cancel)\s+#?(\d+)", t)
    if m:
        return {"action": "cancel_task", "task_id": int(m.group(1))}

    m = re.match(r"(?i)(?:gorev durdur|gorev devre disi|task disable)\s+#?(\d+)", t)
    if m:
        return {"action": "disable_task", "task_id": int(m.group(1))}

    m = re.match(r"(?i)(?:gorev baslat|gorev aktif|task enable)\s+#?(\d+)", t)
    if m:
        return {"action": "enable_task", "task_id": int(m.group(1))}

    return None
