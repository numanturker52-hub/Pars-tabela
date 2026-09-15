"""agent.log'dan turetilen regresyon testleri — ayni bug tekrar etmemeli."""

from unittest.mock import patch

from agent.tool_schemas import validate_tool_args


class TestWebResearchTypeRegression:
    """Log: max_results='4' => int/str comparison error."""

    def test_string_max_results_coerced(self):
        args, err = validate_tool_args(
            "web_research",
            {
                "query": "yapay zeka",
                "max_results": "4",
                "fetch_top": "1",
            },
        )
        assert err is None
        assert args["max_results"] == 4
        assert args["fetch_top"] == 1

    def test_none_max_results_defaults(self):
        args, err = validate_tool_args(
            "web_search",
            {
                "query": "test",
                "max_results": None,
            },
        )
        assert err is None
        assert args["max_results"] == 5

    @patch("agent.tools.web._run_search")
    def test_web_research_end_to_end_mocked(self, mock_search):
        mock_search.return_value = [{"title": "T", "url": "http://x", "snippet": "s"}]
        from agent.tools.web import web_research

        result = web_research("test", max_results="10", fetch_top="2")
        assert result["ok"] is True
        mock_search.assert_called_once()


class TestPathAliasRegression:
    """Log: list_dir path='C:\\pas' => Klasor yok (alias uygulanmadi)."""

    def test_llm_path_resolves_via_execute_tool(self, agent):
        result = agent._execute_tool("list_dir", {"path": r"C:\pas"})
        blob = str(result.get("path") or result.get("error") or "")
        assert "PAS" in blob.upper()


class TestPydanticRejectsBadInput:
    def test_empty_query_rejected(self):
        _, err = validate_tool_args("web_search", {"query": ""})
        assert err is not None

    def test_invalid_schedule_type(self):
        _, err = validate_tool_args(
            "schedule_task",
            {
                "instruction": "x",
                "schedule_type": "hourly",
                "schedule_value": "08:00",
            },
        )
        assert err is not None
