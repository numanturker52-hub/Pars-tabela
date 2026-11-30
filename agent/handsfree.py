from __future__ import annotations

import re

_START_RE = re.compile(
    r"(?i)^(?:eller\s+serbest(?:\s+ac|\s+aç|\s+mod[uü])?|"
    r"dinlemeyi\s+(?:baslat|başlat)|sesli\s+kontrol(?:[uü]\s+ac|\s+aç)?)$"
)
_STOP_RE = re.compile(
    r"(?i)^(?:eller\s+serbest\s+(?:kapat|durdur|iptal)|"
    r"dinlemeyi\s+(?:durdur|kapat)|sesli\s+kontrol[uü]?\s+kapat|"
    r"sus|yeter)$"
)
_YES_RE = re.compile(
    r"(?i)^(?:evet|yes|tamam|onayla|devam|olur|tabii|tabi|e|y)(?:\s|$)"
)
_NO_RE = re.compile(
    r"(?i)^(?:hayır|hayir|iptal|vazgeç|vazgec|olmaz|dur|no|h|n)(?:\s|$)"
)
_WAKE_STRIP = re.compile(r"(?i)^(?:hey\s+|hi\s+)?(?:ajan|agent|asistan|ajen|acan|pc\s*agent)\s+")
_HIDE_RE = re.compile(
    r"(?i)^(?:beni\s+gizle|aray[uü]z[uü]\s+k[uü]c[uü]lt|pencereyi\s+gizle|"
    r"aray[uü]z[uü]\s+kucult|tepsiye\s+(?:at|gizle)|sistem\s+tepsisine)$"
)
_SHOW_RE = re.compile(
    r"(?i)^(?:beni\s+goster|beni\s+göster|aray[uü]z[uü]\s+ac|aray[uü]z[uü]\s+aç)$"
)
_DICTATE_START_RE = re.compile(
    r"(?i)^(?:dikte(?:yi)?\s+(?:baslat|başlat|ac|aç)|yazmaya\s+basla|yazmaya\s+başla|dikte)$"
)
_DICTATE_STOP_RE = re.compile(
    r"(?i)^(?:dikte(?:yi)?\s+(?:bitir|durdur|kapat)|yazmay[iı]\s+durdur)$"
)
_PAUSE_RE = re.compile(
    r"(?i)^(?:bekle(?:\s+biraz)?|biraz\s+bekle|"
    r"dinlemeyi\s+duraklat|beklemeye\s+al)$"
)
_RESUME_RE = re.compile(
    r"(?i)^(?:devam(?:\s+et)?|dinlemeye\s+devam|"
    r"dinlemeyi\s+(?:surdur|sürdür)|uyan)$"
)


def wake_words(cfg: dict | None = None) -> list[str]:
    raw = (cfg or {}).get("wake_word", "ajan,asistan,ajen,acan")
    parts = [p.strip() for p in str(raw).split(",") if p.strip()]
    return parts


def parse_handsfree_cmd(instruction: str) -> str | None:
    """start / stop — wake oneki olsa da."""
    t = instruction.strip().rstrip("?.!")
    if not t:
        return None
    stripped = _WAKE_STRIP.sub("", t).strip() or t
    for cand in (t, stripped):
        if _STOP_RE.match(cand):
            return "stop"
        if _START_RE.match(cand):
            return "start"
    return None


def extract_command(
    text: str,
    words: list[str] | None = None,
    primed: bool = False,
) -> str | None:
    """Wake kelimesini ayiklar. None=yok say, ''=sadece uyandirma."""
    t = (text or "").strip()
    if not t:
        return None
    if primed or not words:
        return t
    low = t.lower()
    for w in words:
        wl = w.lower().strip()
        if not wl:
            continue
        for prefix in (f"hey {wl}", f"hi {wl}", wl):
            if low == prefix:
                return ""
            token = prefix + " "
            if low.startswith(token):
                return t[len(token) :].strip()
            token_c = prefix + ","
            if low.startswith(token_c):
                return t[len(token_c) :].strip()
    return None


def parse_confirm_speech(text: str) -> bool | None:
    t = (text or "").strip()
    if not t:
        return None
    if _YES_RE.match(t):
        return True
    if _NO_RE.match(t):
        return False
    low = t.lower()
    if "evet" in low and "hayir" not in low and "hayır" not in low:
        return True
    if "hayir" in low or "hayır" in low or "iptal" in low:
        return False
    return None


def parse_ui_window_cmd(instruction: str) -> str | None:
    t = instruction.strip().rstrip("?.!")
    if not t:
        return None
    stripped = _WAKE_STRIP.sub("", t).strip() or t
    for cand in (t, stripped):
        if _HIDE_RE.match(cand):
            return "hide"
        if _SHOW_RE.match(cand):
            return "show"
    return None


def parse_dictation_cmd(instruction: str) -> str | None:
    t = instruction.strip().rstrip("?.!")
    if not t:
        return None
    stripped = _WAKE_STRIP.sub("", t).strip() or t
    for cand in (t, stripped):
        if _DICTATE_STOP_RE.match(cand):
            return "stop"
        if _DICTATE_START_RE.match(cand):
            return "start"
    return None


def parse_pause_cmd(instruction: str) -> str | None:
    t = instruction.strip().rstrip("?.!")
    if not t:
        return None
    stripped = _WAKE_STRIP.sub("", t).strip() or t
    for cand in (t, stripped):
        if _PAUSE_RE.match(cand):
            return "pause"
        if _RESUME_RE.match(cand):
            return "resume"
    return None
