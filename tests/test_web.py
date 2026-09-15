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
