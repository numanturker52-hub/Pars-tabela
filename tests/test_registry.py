from agent.tool_schemas import TOOL_ARG_MODELS, TOOL_SCHEMAS
from agent.tools.registry import TOOL_MAP

# Orchestrator'da ozel ele alinan (TOOL_MAP'te olmayan) araclar
_SPECIAL = {
    "remember",
    "schedule_task",
    "list_scheduled_tasks",
    "cancel_scheduled_task",
    "enable_scheduled_task",
    "disable_scheduled_task",
    "screen_describe",
    "watch_folder",
    "watch_clipboard",
    "list_watches",
    "cancel_watch",
    "enable_watch",
    "disable_watch",
    "index_documents",
    "search_documents",
    "clear_index",
    "index_status",
    "notify",
    "remind",
    "enable_startup",
    "disable_startup",
    "startup_status",
    "clipboard_history",
    "clipboard_restore",
    "clipboard_clear_history",
}


def test_every_tool_map_entry_has_schema():
    for name in TOOL_MAP:
        assert name in TOOL_ARG_MODELS, f"{name} icin arg modeli yok"


def test_every_schema_is_callable_or_special():
    for name in TOOL_ARG_MODELS:
        assert name in TOOL_MAP or name in _SPECIAL, f"{name} ne TOOL_MAP'te ne ozel"


def test_tool_schemas_generated_for_all():
    names = {s["function"]["name"] for s in TOOL_SCHEMAS}
    assert names == set(TOOL_ARG_MODELS)


def test_new_capability_tools_present():
    for name in ("screen_capture", "mouse_click", "activate_window", "type_text", "click_text"):
        assert name in TOOL_MAP
    assert "screen_describe" in TOOL_ARG_MODELS
    assert "watch_clipboard" in TOOL_ARG_MODELS
