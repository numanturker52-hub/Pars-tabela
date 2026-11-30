from __future__ import annotations

from pathlib import Path

from agent.paths import resolve_path

PATH_ARG_KEYS = frozenset({"path", "source", "root", "destination", "target", "cwd"})
UNRESTRICTED_ROOT = "*"
# Listelemek yikici degil; kullanicinin yazdigi klasor gunluk kullanimda acilsin.
PATH_GUARD_SKIP_TOOLS = frozenset({"list_dir"})


def _looks_like_path(raw: str) -> bool:
    s = raw.strip()
    return bool(s) and (":" in s or s.startswith("\\\\") or s.startswith("/"))


def is_unrestricted(cfg: dict) -> bool:
    """Yalnizca acik ['*'] kacisi tum yollari serbest birakir. Bos liste serbest degildir."""
    roots = cfg.get("allowed_roots") or []
    return any(str(r).strip() == UNRESTRICTED_ROOT for r in roots)


def _root_strings(cfg: dict) -> list[str]:
    if is_unrestricted(cfg):
        return []
    roots = cfg.get("allowed_roots")
    if roots is None or roots == []:
        from agent.config import default_allowed_roots

        return default_allowed_roots()
    return [str(r) for r in roots if r is not None and str(r).strip()]


def _allowed_roots(cfg: dict) -> list[Path]:
    resolved: list[Path] = []
    for r in _root_strings(cfg):
        if not r or str(r).strip() == UNRESTRICTED_ROOT:
            continue
        resolved.append(Path(resolve_path(str(r))).resolve())
    return resolved


def is_path_allowed(raw_path: str, cfg: dict) -> bool:
    """Opsiyonel allowed_roots ile path traversal sinirlamasi."""
    if is_unrestricted(cfg):
        return True
    roots = _allowed_roots(cfg)
    if not roots:
        return False
    try:
        target = Path(resolve_path(raw_path)).resolve()
    except (OSError, ValueError):
        return False
    for root in roots:
        try:
            target.relative_to(root)
            return True
        except ValueError:
            continue
    return False


def validate_paths_in_args(tool_name: str, args: dict, cfg: dict) -> str | None:
    if is_unrestricted(cfg):
        return None
    if tool_name in PATH_GUARD_SKIP_TOOLS:
        return None
    for key in PATH_ARG_KEYS:
        val = args.get(key)
        if not val or not isinstance(val, str):
            continue
        if key == "target" and not _looks_like_path(val):
            continue
        if tool_name == "open_app":
            try:
                if Path(resolve_path(val)).is_dir():
                    continue
            except (OSError, ValueError):
                pass
        if str(val).strip().lower().startswith("shell:"):
            continue
        if str(val).strip().lower() == "clipboard":
            continue
        if not is_path_allowed(val, cfg):
            return f"Izin verilmeyen yol ({key}): {val}"
    return None
