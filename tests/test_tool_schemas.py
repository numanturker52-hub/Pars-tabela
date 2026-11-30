from agent.tool_schemas import (
    TOOL_ARG_MODELS,
    TOOL_SCHEMAS,
    ensure_control_schemas,
    validate_tool_args,
)
from agent.tools.registry import SETTING_TOOLS, TOOL_MAP


def test_schema_names_match_pydantic_models():
    schema_names = {s["function"]["name"] for s in TOOL_SCHEMAS}
    assert schema_names == set(TOOL_ARG_MODELS)
    assert set(TOOL_MAP).issubset(schema_names)
    assert SETTING_TOOLS == {name for name in TOOL_MAP if name.endswith("_control")}


def test_registered_control_without_model_validates(monkeypatch):
    from agent.tools import registry

    monkeypatch.setattr(
        registry,
        "SETTING_TOOLS",
        SETTING_TOOLS | {"zz_only_map_control"},
    )
    args, err = validate_tool_args("zz_only_map_control", {"action": "on"})
    assert err is None
    assert args is not None
    assert args["action"] == "on"


def test_unmodeled_control_gets_radio_schema():
    name = "zz_test_control"
    assert name not in TOOL_ARG_MODELS
    before = len(TOOL_SCHEMAS)
    ensure_control_schemas(frozenset({name}))
    try:
        assert TOOL_ARG_MODELS[name].__name__ == "RadioToggleArgs"
        assert len(TOOL_SCHEMAS) == before + 1
        args, err = validate_tool_args(name, {"action": "off"})
        assert err is None
        assert args is not None
        assert args["action"] == "off"
    finally:
        TOOL_ARG_MODELS.pop(name, None)
        if TOOL_SCHEMAS and TOOL_SCHEMAS[-1]["function"]["name"] == name:
            TOOL_SCHEMAS.pop()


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
