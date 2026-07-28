from __future__ import annotations


def clamp_int(value, default: int, *, lo: int = 1, hi: int = 100) -> int:
    """LLM tool-call argumanlarini guvenli int'e cevirir."""
    if value is None:
        return max(lo, min(default, hi))
    try:
        n = int(value)
    except (TypeError, ValueError):
        n = default
    return max(lo, min(n, hi))
