from __future__ import annotations

import os
import re
from pathlib import Path

ALIASES: dict[str, str] = {
    "pas": r"E:\PAS",
    "c pas": r"E:\PAS",
    "c:\\pas": r"E:\PAS",
    "c:/pas": r"E:\PAS",
    "agent": r"E:\Agent",
    "indirilenler": r"%USERPROFILE%\Downloads",
    "downloads": r"%USERPROFILE%\Downloads",
    "masaustu": r"%USERPROFILE%\Desktop",
    "desktop": r"%USERPROFILE%\Desktop",
    "belgeler": r"%USERPROFILE%\Documents",
    "documents": r"%USERPROFILE%\Documents",
}

_dynamic_aliases: dict[str, str] = {}

# LLM gurultusu: "ADIM-1: D:\resim", "Step 2) C:\foo"
_STEP_PREFIX_RE = re.compile(
    r"^(?:ad[iı]m|step)\s*[-_]?\s*\d+\s*[:.\-)]\s*",
    re.IGNORECASE,
)
_WIN_PATH_RE = re.compile(r"[A-Za-z]:[\\/][^\s\"'`<>|]*")
_UNC_PATH_RE = re.compile(r"\\\\[^\s\"'`<>|]+")


def set_dynamic_aliases(aliases: dict[str, str]) -> None:
    global _dynamic_aliases
    _dynamic_aliases = {k.lower(): v for k, v in aliases.items()}


def _expand(path: str) -> str:
    return os.path.expandvars(os.path.expanduser(path.strip().strip("\"'`")))


def _all_aliases() -> dict[str, str]:
    merged = dict(ALIASES)
    merged.update(_dynamic_aliases)
    return merged


def sanitize_path_input(raw: str) -> str:
    """LLM'nin path argumanina ekledigi on ek / gurultuyu temizler."""
    text = (raw or "").strip().strip("\"'`")
    if not text:
        return text

    cleaned = _STEP_PREFIX_RE.sub("", text).strip().strip("\"'`")
    if cleaned:
        text = cleaned

    # Yol basinda degilse icinden Windows/UNC path cikar
    looks_like_drive = len(text) >= 2 and text[1] == ":"
    looks_like_unc = text.startswith("\\\\")
    if not looks_like_drive and not looks_like_unc:
        m = _WIN_PATH_RE.search(text)
        if m:
            text = m.group(0).rstrip(".,;:")
        else:
            m = _UNC_PATH_RE.search(text)
            if m:
                text = m.group(0).rstrip(".,;:")

    looks_like_drive = len(text) >= 2 and text[1] == ":"
    looks_like_unc = text.startswith("\\\\")
    # "E:\Agent bu klasor..." -> var olan en uzun token oneki
    if " " in text and (looks_like_drive or looks_like_unc):
        parts = text.split()
        while len(parts) > 1:
            candidate = " ".join(parts).rstrip(".,;:")
            try:
                if Path(_expand(candidate)).exists():
                    return candidate
            except (OSError, ValueError):
                pass
            parts = parts[:-1]
        text = parts[0].rstrip(".,;:") if parts else text

    return text


def resolve_path(raw: str) -> str:
    text = sanitize_path_input(raw)
    text = _expand(text)
    key = text.lower().replace("\\", "/").strip("/")
    aliases = _all_aliases()
    if key in aliases:
        return _expand(aliases[key])
    if len(key) == 1 and key.isalpha():
        return f"{key.upper()}:\\"
    for alias, target in aliases.items():
        ak = alias.replace("\\", "/")
        if key == ak or key.endswith("/" + ak):
            return _expand(target)
    return text


def find_existing_path(candidates: list[str]) -> str | None:
    seen: set[str] = set()
    for c in candidates:
        p = resolve_path(c)
        if p in seen:
            continue
        seen.add(p)
        if Path(p).exists():
            return p
    return None
