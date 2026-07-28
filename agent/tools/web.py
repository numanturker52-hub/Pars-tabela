from __future__ import annotations

import re
from html.parser import HTMLParser
from typing import Any

from agent.coerce import clamp_int

_req: Any = None
try:
    import requests as _req
except ImportError:
    pass

_DDG = False
_DDG_IMPL = None
DDGS: Any = None

try:
    from ddgs import DDGS as _DDGS

    DDGS = _DDGS
    _DDG = True
    _DDG_IMPL = "ddgs"
except ImportError:
    try:
        from duckduckgo_search import DDGS as _DDGS_LEGACY

        DDGS = _DDGS_LEGACY
        _DDG = True
        _DDG_IMPL = "legacy"
    except ImportError:
        pass


class _TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self._chunks: list[str] = []
        self._skip = False

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript"):
            self._skip = True

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript"):
            self._skip = False
        if tag in ("p", "br", "div", "li", "h1", "h2", "h3"):
            self._chunks.append("\n")

    def handle_data(self, data):
        if not self._skip:
            t = data.strip()
            if t:
                self._chunks.append(t + " ")

    def text(self) -> str:
        return re.sub(r"\n{3,}", "\n\n", "".join(self._chunks).strip())


def _run_search(query: str, max_results: int) -> list[dict]:
    if not _DDG:
        return []
    limit = clamp_int(max_results, default=5, lo=1, hi=10)
    with DDGS() as ddgs:
        hits = list(ddgs.text(query, max_results=limit))
    results = []
    for h in hits:
        results.append(
            {
                "title": h.get("title", ""),
                "url": h.get("href", h.get("link", "")),
                "snippet": h.get("body", h.get("snippet", "")),
            }
        )
    return results


def web_search(query: str, max_results: int = 5) -> dict:
    if not _DDG:
        return {"ok": False, "error": "ddgs kurulu degil: pip install ddgs"}
    query = query.strip()
    if not query:
        return {"ok": False, "error": "Bos arama sorgusu"}
    max_results = clamp_int(max_results, default=5, lo=1, hi=10)
    try:
        results = _run_search(query, max_results)
        return {"ok": True, "query": query, "count": len(results), "results": results}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def web_fetch(url: str, max_chars: int = 8000) -> dict:
    if not _req:
        return {"ok": False, "error": "requests paketi yok"}
    max_chars = clamp_int(max_chars, default=8000, lo=500, hi=50000)
    url = url.strip()
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    try:
        r = _req.get(
            url,
            timeout=20,
            headers={"User-Agent": "PC-Agent/1.0 (local research bot)"},
        )
        r.raise_for_status()
        ctype = r.headers.get("content-type", "")
        if "html" not in ctype.lower():
            return {
                "ok": True,
                "url": url,
                "content_type": ctype,
                "content": r.text[:max_chars],
            }
        parser = _TextExtractor()
        parser.feed(r.text[:200_000])
        text = parser.text()[:max_chars]
        return {"ok": True, "url": url, "content": text, "truncated": len(text) >= max_chars}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def web_research(query: str, max_results: int = 4, fetch_top: int = 2) -> dict:
    """Arama yap ve ilk N sonucun icerigini ozetle."""
    max_results = clamp_int(max_results, default=4, lo=1, hi=10)
    fetch_top = clamp_int(fetch_top, default=2, lo=0, hi=5)
    search = web_search(query, max_results=max_results)
    if not search.get("ok"):
        return search
    details = []
    for item in search.get("results", [])[:fetch_top]:
        url = item.get("url", "")
        if not url:
            continue
        page = web_fetch(url, max_chars=2500)
        details.append(
            {
                "title": item.get("title"),
                "url": url,
                "snippet": item.get("snippet"),
                "page_excerpt": page.get("content", "")[:1500]
                if page.get("ok")
                else page.get("error"),
            }
        )
    return {
        "ok": True,
        "query": query,
        "count": search.get("count", 0),
        "results": search.get("results", []),
        "details": details,
    }
