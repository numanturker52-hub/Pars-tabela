from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator


def _coerce_int(v: Any, default: int) -> int:
    if v is None:
        return default
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)


class EmptyArgs(_StrictModel):
    pass


class PathArgs(_StrictModel):
    path: str


class ListDirArgs(_StrictModel):
    path: str = "."
    pattern: str = "*"
    recursive: bool = False


class ReadFileArgs(_StrictModel):
    path: str
    max_chars: int = Field(default=12000, ge=100, le=100_000)

    @field_validator("max_chars", mode="before")
    @classmethod
    def _max_chars(cls, v: Any) -> int:
        return _coerce_int(v, 12000)


class WriteFileArgs(_StrictModel):
    path: str
    content: str
    append: bool = False


class CopyMoveArgs(_StrictModel):
    source: str
    destination: str


class SearchFilesArgs(_StrictModel):
    root: str
    query: str
    max_results: int = Field(default=100, ge=1, le=500)

    @field_validator("max_results", mode="before")
    @classmethod
    def _max_results(cls, v: Any) -> int:
        return _coerce_int(v, 100)


class ShellArgs(_StrictModel):
    command: str
    timeout: int = Field(default=120, ge=5, le=600)

    @field_validator("timeout", mode="before")
    @classmethod
    def _timeout(cls, v: Any) -> int:
        return _coerce_int(v, 120)


class OpenAppArgs(_StrictModel):
    target: str


class GetProcessesArgs(_StrictModel):
    top: int = Field(default=15, ge=1, le=100)

    @field_validator("top", mode="before")
    @classmethod
    def _top(cls, v: Any) -> int:
        return _coerce_int(v, 15)


class KillProcessArgs(_StrictModel):
    pid: int

    @field_validator("pid", mode="before")
    @classmethod
    def _pid(cls, v: Any) -> int:
        return int(v)


class ClipboardWriteArgs(_StrictModel):
    text: str


class WebSearchArgs(_StrictModel):
    query: str = Field(min_length=1)
    max_results: int = Field(default=5, ge=1, le=10)

    @field_validator("max_results", mode="before")
    @classmethod
    def _max_results(cls, v: Any) -> int:
        return _coerce_int(v, 5)


class WebFetchArgs(_StrictModel):
    url: str = Field(min_length=1)
    max_chars: int = Field(default=8000, ge=500, le=50_000)

    @field_validator("max_chars", mode="before")
    @classmethod
    def _max_chars(cls, v: Any) -> int:
        return _coerce_int(v, 8000)


class WebResearchArgs(_StrictModel):
    query: str = Field(min_length=1)
    max_results: int = Field(default=4, ge=1, le=10)
    fetch_top: int = Field(default=2, ge=0, le=5)

    @field_validator("max_results", mode="before")
    @classmethod
    def _max_results(cls, v: Any) -> int:
        return _coerce_int(v, 4)

    @field_validator("fetch_top", mode="before")
    @classmethod
    def _fetch_top(cls, v: Any) -> int:
        return _coerce_int(v, 2)


class RememberArgs(_StrictModel):
    key: str
    value: str


class ScheduleTaskArgs(_StrictModel):
    instruction: str
    schedule_type: Literal["once", "daily", "weekly", "interval"]
    schedule_value: str
    name: str = ""


class TaskIdArgs(_StrictModel):
    task_id: int

    @field_validator("task_id", mode="before")
    @classmethod
    def _task_id(cls, v: Any) -> int:
        return int(v)


TOOL_ARG_MODELS: dict[str, type[BaseModel]] = {
    "list_dir": ListDirArgs,
    "read_file": ReadFileArgs,
    "write_file": WriteFileArgs,
    "copy_path": CopyMoveArgs,
    "move_path": CopyMoveArgs,
    "delete_path": PathArgs,
    "create_dir": PathArgs,
    "search_files": SearchFilesArgs,
    "run_powershell": ShellArgs,
    "run_cmd": ShellArgs,
    "open_app": OpenAppArgs,
    "system_info": EmptyArgs,
    "get_processes": GetProcessesArgs,
    "kill_process": KillProcessArgs,
    "clipboard_read": EmptyArgs,
    "clipboard_write": ClipboardWriteArgs,
    "remember": RememberArgs,
    "schedule_task": ScheduleTaskArgs,
    "list_scheduled_tasks": EmptyArgs,
    "cancel_scheduled_task": TaskIdArgs,
    "enable_scheduled_task": TaskIdArgs,
    "disable_scheduled_task": TaskIdArgs,
    "web_search": WebSearchArgs,
    "web_fetch": WebFetchArgs,
    "web_research": WebResearchArgs,
}


def validate_tool_args(tool_name: str, args: dict) -> tuple[dict | None, str | None]:
    """LLM argumanlarini Pydantic ile dogrular ve normalize eder."""
    model_cls = TOOL_ARG_MODELS.get(tool_name)
    if model_cls is None:
        return None, f"Bilinmeyen arac: {tool_name}"
    try:
        validated = model_cls.model_validate(args or {})
        return validated.model_dump(), None
    except ValidationError as exc:
        first = exc.errors()[0]
        loc = ".".join(str(x) for x in first.get("loc", ()))
        msg = first.get("msg", "gecersiz deger")
        return None, f"Parametre hatasi ({loc}): {msg}"
