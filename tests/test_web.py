from agent.tools.web import web_fetch, web_research, web_search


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
