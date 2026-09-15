import socket

import pytest
from agent.tools import web
from agent.tools.web import blocked_url_reason, web_fetch, web_research, web_search


def test_web_search_string_max_results():
    result = web_search("python programming", max_results="4")
    assert result["ok"] is True


def test_web_search_none_max_results():
    result = web_search("python programming", max_results=None)
    assert result["ok"] is True


def test_web_research_mixed_types():
    result = web_research("python", max_results="4", fetch_top=None)
    assert result["ok"] is True


def test_web_fetch_max_chars_string():
    result = web_fetch("https://example.com", max_chars="1000")
    assert result["ok"] is True


def test_ssrf_blocks_loopback_and_private():
    assert blocked_url_reason("http://127.0.0.1/secret") is not None
    assert blocked_url_reason("http://localhost:11434/api") is not None
    assert blocked_url_reason("http://192.168.1.1/") is not None
    assert blocked_url_reason("http://169.254.169.254/latest") is not None
    assert blocked_url_reason("file:///etc/passwd") is not None


def test_web_fetch_localhost_blocked():
    result = web_fetch("http://127.0.0.1/")
    assert result["ok"] is False
    assert result.get("error_code") == "ssrf_blocked"


def _fake_getaddrinfo(addr):
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (addr, 80))]


def test_dns_guard_blocks_private_resolution(monkeypatch):
    # Baglanti aninda ic IP'ye cozulen host reddedilmeli (DNS-rebinding).
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: _fake_getaddrinfo("169.254.169.254"))
    with pytest.raises(ValueError, match="engellendi"):
        with web._dns_guard():
            socket.getaddrinfo("evil.example.com", 80)


def test_dns_guard_allows_public_resolution(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: _fake_getaddrinfo("93.184.216.34"))
    with web._dns_guard():
        infos = socket.getaddrinfo("example.com", 80)
    assert infos[0][4][0] == "93.184.216.34"


def test_dns_guard_restores_resolver(monkeypatch):
    sentinel = lambda *a, **k: _fake_getaddrinfo("93.184.216.34")  # noqa: E731
    monkeypatch.setattr(socket, "getaddrinfo", sentinel)
    with web._dns_guard():
        pass
    assert socket.getaddrinfo is sentinel


def test_web_fetch_rebinding_blocked(monkeypatch):
    # Upfront kontrol gecen ama baglanti aninda ic IP'ye cozulen host.
    monkeypatch.setattr(web, "blocked_url_reason", lambda url: None)
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: _fake_getaddrinfo("10.0.0.5"))
    result = web_fetch("http://rebind.example.com/")
    assert result["ok"] is False
    assert "engellendi" in result["error"]
