from __future__ import annotations

import ipaddress
import re
import socket
from collections.abc import Iterator
from contextlib import contextmanager
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urlparse

from agent.coerce import clamp_int

_BLOCKED_HOSTS = frozenset(
    {
        "localhost",
        "metadata.google.internal",
        "metadata.google.com",
    }
)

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


def _host_is_blocked(host: str) -> bool:
    h = (host or "").strip().strip("[]").lower()
    if not h:
        return True
    if h in _BLOCKED_HOSTS or h.endswith(".localhost") or h.endswith(".internal"):
        return True
    try:
        ip = ipaddress.ip_address(h)
        return not ip.is_global
    except ValueError:
        pass
    try:
        infos = socket.getaddrinfo(h, None)
    except socket.gaierror:
        return True
    for info in infos:
        addr = info[4][0]
        try:
            ip = ipaddress.ip_address(addr)
        except ValueError:
            continue
        if not ip.is_global:
            return True
    return False


def blocked_url_reason(url: str) -> str | None:
    """SSRF: loopback, link-local, ozel IP ve metadata hostlari engelle."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        return "Yalnizca http/https adreslerine izin verilir"
    host = parsed.hostname
    if not host:
        return "Gecersiz URL"
    if _host_is_blocked(host):
        return f"Ic ag / yerel adres engellendi: {host}"
    return None


def _ssrf_response_hook(resp: Any, *_args: Any, **_kwargs: Any) -> None:
    err = blocked_url_reason(getattr(resp, "url", "") or "")
    if err:
        try:
            resp.close()
        except Exception:
            pass
        raise ValueError(err)


@contextmanager
def _dns_guard() -> Iterator[None]:
    """DNS-rebinding/TOCTOU savunmasi: baglanti anindaki her cozumlemeyi dogrula.

    `getaddrinfo` gecici olarak sarilir; istek/yonlendirme sirasinda bir host
    global olmayan bir IP'ye cozulurse baglanti kurulmadan hata firlatilir.
    Onceki cozumleyiciye devrederek ic ice kullanima ve is parcaciklarina uyumludur.
    """
    prev = socket.getaddrinfo

    def guarded(host: Any, *args: Any, **kwargs: Any) -> Any:
        infos = prev(host, *args, **kwargs)
        for info in infos:
            addr = info[4][0]
            try:
                ip = ipaddress.ip_address(addr)
            except ValueError:
                continue
            if not ip.is_global:
                raise ValueError(f"Ic ag / yerel adres engellendi: {host} -> {addr}")
        return infos

    socket.getaddrinfo = guarded  # type: ignore[assignment]
    try:
        yield
    finally:
        socket.getaddrinfo = prev  # type: ignore[assignment]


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
    blocked = blocked_url_reason(url)
    if blocked:
        return {"ok": False, "error": blocked, "error_code": "ssrf_blocked"}
    try:
        with _dns_guard():
            r = _req.get(
                url,
                timeout=20,
                headers={"User-Agent": "PC-Agent/1.0 (local research bot)"},
                hooks={"response": _ssrf_response_hook},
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
