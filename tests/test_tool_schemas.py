from agent.tool_schemas import TOOL_ARG_MODELS, TOOL_SCHEMAS, validate_tool_args
from agent.tools.registry import TOOL_MAP


def test_schema_names_match_pydantic_models():
    schema_names = {s["function"]["name"] for s in TOOL_SCHEMAS}
    assert schema_names == set(TOOL_ARG_MODELS)
    assert set(TOOL_MAP).issubset(schema_names)


class TestWebSearchSchema:
    def test_string_coercion(self):
        args, err = validate_tool_args("web_search", {"query": "q", "max_results": "4"})
        assert err is None
        assert args["max_results"] == 4

    def test_bounds_rejected(self):
        _, err = validate_tool_args("web_search", {"query": "q", "max_results": 999})
        assert err is not None


class TestWebResearchSchema:
    def test_mixed_types(self):
        args, err = validate_tool_args(
            "web_research",
            {
                "query": "python",
                "max_results": None,
                "fetch_top": "3",
            },
        )
        assert err is None
        assert args["max_results"] == 4
        assert args["fetch_top"] == 3


class TestShellSchema:
    def test_timeout_string(self):
        args, err = validate_tool_args(
            "run_powershell",
            {
                "command": "Get-Date",
                "timeout": "60",
            },
        )
        assert err is None
        assert args["timeout"] == 60


class TestDeletePathSchema:
    def test_permanent_default_false(self):
        args, err = validate_tool_args("delete_path", {"path": "x.txt"})
        assert err is None
        assert args["permanent"] is False

    def test_permanent_coerced(self):
        args, err = validate_tool_args("delete_path", {"path": "x.txt", "permanent": True})
        assert err is None
        assert args["permanent"] is True


class TestTaskSchema:
    def test_task_id_string(self):
        args, err = validate_tool_args("cancel_scheduled_task", {"task_id": "42"})
        assert err is None
        assert args["task_id"] == 42


class TestNotifyStartupSchema:
    def test_notify_requires_message(self):
        _, err = validate_tool_args("notify", {"title": "x"})
        assert err is not None

    def test_startup_mode_coerced(self):
        args, err = validate_tool_args("enable_startup", {"mode": "DAEMON"})
        assert err is None
        assert args["mode"] == "daemon"
        args2, err2 = validate_tool_args("enable_startup", {})
        assert err2 is None
        assert args2["mode"] == "ui"

    def test_remind_minutes_coerced(self):
        args, err = validate_tool_args("remind", {"message": "kahve", "minutes": "7"})
        assert err is None
        assert args["minutes"] == 7
        assert args["hours"] == 0

    def test_clipboard_restore_index(self):
        args, err = validate_tool_args("clipboard_restore", {"index": "2"})
        assert err is None
        assert args["index"] == 2
