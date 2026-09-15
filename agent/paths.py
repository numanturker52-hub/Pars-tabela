from __future__ import annotations

import os
import re
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_config_aliases: dict[str, str] = {}
_dynamic_aliases: dict[str, str] = {}

# LLM gurultusu: "ADIM-1: D:\resim", "Step 2) C:\foo"
_STEP_PREFIX_RE = re.compile(
    r"^(?:ad[iı]m|step)\s*[-_]?\s*\d+\s*[:.\-)]\s*",
    re.IGNORECASE,
)
_WIN_PATH_RE = re.compile(r"[A-Za-z]:[\\/][^\s\"'`<>|]*")
_UNC_PATH_RE = re.compile(r"\\\\[^\s\"'`<>|]+")


def project_root() -> Path:
    return _PROJECT_ROOT


def project_parent_root() -> str | None:
    """Proje kokunun ust klasoru; surucu koku (D:\\) degilse."""
    parent = _PROJECT_ROOT.parent
    try:
        if parent.resolve() == Path(parent.anchor).resolve():
            return None
    except (OSError, ValueError):
        return None
    return str(parent)


def _expand(path: str) -> str:
    return os.path.expandvars(os.path.expanduser(path.strip().strip("\"'`")))


def _first_existing(candidates: list[str], fallback: str) -> str:
    for raw in candidates:
        try:
            p = Path(_expand(raw))
            if p.exists():
                return str(p)
        except (OSError, ValueError):
            continue
    return fallback


def resolve_pas_dir() -> str:
    home = Path.home()
    return _first_existing(
        [
            r"E:\PAS",
            r"D:\PAS",
            r"C:\PAS",
            str(home / "PAS"),
            str(_PROJECT_ROOT.parent / "PAS"),
        ],
        r"E:\PAS",
    )


def resolve_agent_dir() -> str:
    return _first_existing(
        [str(_PROJECT_ROOT), r"E:\Agent", r"D:\Agent"],
        str(_PROJECT_ROOT),
    )


def builtin_aliases() -> dict[str, str]:
    pas = resolve_pas_dir()
    agent_dir = resolve_agent_dir()
    home_downloads = r"%USERPROFILE%\Downloads"
    home_desktop = r"%USERPROFILE%\Desktop"
    home_docs = r"%USERPROFILE%\Documents"
    home = Path.home()
    shots = _first_existing(
        [
            str(home / "Pictures" / "Screenshots"),
            str(home / "Pictures" / "Ekran Görüntüleri"),
            str(home / "OneDrive" / "Pictures" / "Screenshots"),
            str(home / "OneDrive" / "Pictures" / "Ekran Görüntüleri"),
            r"%USERPROFILE%\Pictures\Screenshots",
        ],
        r"%USERPROFILE%\Pictures\Screenshots",
    )
    pics = _first_existing(
        [
            str(home / "Pictures"),
            str(home / "OneDrive" / "Pictures"),
            r"%USERPROFILE%\Pictures",
        ],
        r"%USERPROFILE%\Pictures",
    )
    vids = _first_existing(
        [
            str(home / "Videos"),
            str(home / "OneDrive" / "Videos"),
            r"%USERPROFILE%\Videos",
        ],
        r"%USERPROFILE%\Videos",
    )
    mus = _first_existing(
        [
            str(home / "Music"),
            str(home / "OneDrive" / "Music"),
            r"%USERPROFILE%\Music",
        ],
        r"%USERPROFILE%\Music",
    )
    temp_dir = (
        os.environ.get("TEMP")
        or os.environ.get("TMP")
        or str(home / "AppData" / "Local" / "Temp")
    )
    appdata = os.environ.get("APPDATA") or str(home / "AppData" / "Roaming")
    return {
        "pas": pas,
        "c pas": pas,
        "c:\\pas": pas,
        "c:/pas": pas,
        "agent": agent_dir,
        "indirilenler": home_downloads,
        "downloads": home_downloads,
        "masaustu": home_desktop,
        "desktop": home_desktop,
        "belgeler": home_docs,
        "documents": home_docs,
        "ekran_goruntuleri": shots,
        "screenshots": shots,
        "resimler": pics,
        "pictures": pics,
        "videolar": vids,
        "videos": vids,
        "muzik": mus,
        "müzik": mus,
        "music": mus,
        "temp": temp_dir,
        "gecici": temp_dir,
        "geçici": temp_dir,
        "appdata": appdata,
    }


ALIASES: dict[str, str] = builtin_aliases()


def set_config_aliases(aliases: dict[str, str]) -> None:
    global _config_aliases
    _config_aliases = {k.lower(): v for k, v in aliases.items()}


def set_dynamic_aliases(aliases: dict[str, str]) -> None:
    global _dynamic_aliases
    _dynamic_aliases = {k.lower(): v for k, v in aliases.items()}


def _all_aliases() -> dict[str, str]:
    merged = dict(builtin_aliases())
    merged.update(_config_aliases)
    merged.update(_dynamic_aliases)
    global ALIASES
    ALIASES = merged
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
    # "d:\ pas" -> "d:\pas" (surucu ile klasor arasindaki bosluk)
    if looks_like_drive:
        text = re.sub(r"^([A-Za-z]:[\\/])\s+", r"\1", text)
        looks_like_drive = len(text) >= 2 and text[1] == ":"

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
    try:
        if text and Path(text).exists():
            return text
    except (OSError, ValueError):
        pass
    for alias, target in aliases.items():
        ak = alias.replace("\\", "/")
        if key == ak or key.endswith("/" + ak):
            return _expand(target)
    return text


_SKIP_LATEST = frozenset({"desktop.ini", "thumbs.db", ".ds_store"})


def latest_file(folder: str, suffixes: set[str] | None = None) -> str | None:
    """Klasordeki en yeni dosya; yoksa None."""
    try:
        root = Path(resolve_path(folder))
        if not root.is_dir():
            return None
    except (OSError, ValueError):
        return None
    want = {s.lower() if s.startswith(".") else f".{s.lower()}" for s in (suffixes or ())}
    newest: Path | None = None
    newest_mtime = -1.0
    try:
        for p in root.iterdir():
            if not p.is_file() or p.name.lower() in _SKIP_LATEST:
                continue
            if want and p.suffix.lower() not in want:
                continue
            try:
                mtime = p.stat().st_mtime
            except OSError:
                continue
            if mtime >= newest_mtime:
                newest = p
                newest_mtime = mtime
    except OSError:
        return None
    return str(newest) if newest is not None else None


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
