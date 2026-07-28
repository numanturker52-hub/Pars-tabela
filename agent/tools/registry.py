from __future__ import annotations

from collections.abc import Callable
from typing import Any

from agent.tools import actions
from agent.tools import web as web_actions

TOOL_SCHEMAS: list[dict] = [
    {
        "type": "function",
        "function": {
            "name": "list_dir",
            "description": "Klasor icerigini listele",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Klasor yolu"},
                    "pattern": {"type": "string", "description": "Glob deseni, varsayilan *"},
                    "recursive": {
                        "type": "boolean",
                        "description": "Alt klasorleri de tara (varsayilan false)",
                    },
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Metin dosyasi oku",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "max_chars": {"type": "integer"},
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Dosyaya yazi yaz",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "content": {"type": "string"},
                    "append": {"type": "boolean"},
                },
                "required": ["path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "copy_path",
            "description": "Dosya veya klasor kopyala",
            "parameters": {
                "type": "object",
                "properties": {
                    "source": {"type": "string"},
                    "destination": {"type": "string"},
                },
                "required": ["source", "destination"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "move_path",
            "description": "Dosya veya klasor tasi",
            "parameters": {
                "type": "object",
                "properties": {
                    "source": {"type": "string"},
                    "destination": {"type": "string"},
                },
                "required": ["source", "destination"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "delete_path",
            "description": "Dosya veya klasor sil",
            "parameters": {
                "type": "object",
                "properties": {"path": {"type": "string"}},
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_dir",
            "description": "Klasor olustur",
            "parameters": {
                "type": "object",
                "properties": {"path": {"type": "string"}},
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_files",
            "description": "Dosya adinda arama yap",
            "parameters": {
                "type": "object",
                "properties": {
                    "root": {"type": "string"},
                    "query": {"type": "string"},
                    "max_results": {"type": "integer"},
                },
                "required": ["root", "query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_powershell",
            "description": "PowerShell komutu calistir",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {"type": "string"},
                    "timeout": {"type": "integer"},
                },
                "required": ["command"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_cmd",
            "description": "Windows cmd komutu calistir",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {"type": "string"},
                    "timeout": {"type": "integer"},
                },
                "required": ["command"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "open_app",
            "description": "Program veya dosya ac",
            "parameters": {
                "type": "object",
                "properties": {"target": {"type": "string"}},
                "required": ["target"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "system_info",
            "description": "Windows sistem bilgisi",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_processes",
            "description": "En cok CPU kullanan surecleri listele",
            "parameters": {
                "type": "object",
                "properties": {"top": {"type": "integer"}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "kill_process",
            "description": "Sureci PID ile sonlandir",
            "parameters": {
                "type": "object",
                "properties": {"pid": {"type": "integer"}},
                "required": ["pid"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "clipboard_read",
            "description": "Panodaki metni oku",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "clipboard_write",
            "description": "Panoya metin yaz",
            "parameters": {
                "type": "object",
                "properties": {"text": {"type": "string"}},
                "required": ["text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "remember",
            "description": "Kullanici tercihini kalici hafizaya kaydet",
            "parameters": {
                "type": "object",
                "properties": {
                    "key": {"type": "string"},
                    "value": {"type": "string"},
                },
                "required": ["key", "value"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "schedule_task",
            "description": "Talimati belirli saatte/tekrarla SQL gorev tablosuna kaydet",
            "parameters": {
                "type": "object",
                "properties": {
                    "instruction": {"type": "string", "description": "Calistirilacak talimat"},
                    "schedule_type": {
                        "type": "string",
                        "enum": ["once", "daily", "weekly", "interval"],
                    },
                    "schedule_value": {
                        "type": "string",
                        "description": (
                            "once: YYYY-MM-DD HH:MM:SS | daily: HH:MM | "
                            "weekly: mon,HH:MM | interval: saniye"
                        ),
                    },
                    "name": {"type": "string"},
                },
                "required": ["instruction", "schedule_type", "schedule_value"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_scheduled_tasks",
            "description": "Zamanlanmis gorevleri listele",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "cancel_scheduled_task",
            "description": "Zamanlanmis gorevi sil",
            "parameters": {
                "type": "object",
                "properties": {"task_id": {"type": "integer"}},
                "required": ["task_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "enable_scheduled_task",
            "description": "Gorevi aktif et",
            "parameters": {
                "type": "object",
                "properties": {"task_id": {"type": "integer"}},
                "required": ["task_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "disable_scheduled_task",
            "description": "Gorevi durdur",
            "parameters": {
                "type": "object",
                "properties": {"task_id": {"type": "integer"}},
                "required": ["task_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "Internet aramasi yap (DuckDuckGo)",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "max_results": {"type": "integer"},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "web_fetch",
            "description": "Web sayfasinin metin icerigini oku",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string"},
                    "max_chars": {"type": "integer"},
                },
                "required": ["url"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "web_research",
            "description": "Internet arastirmasi: ara + ilk sayfalari oku",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "max_results": {"type": "integer"},
                    "fetch_top": {"type": "integer"},
                },
                "required": ["query"],
            },
        },
    },
]

TOOL_MAP: dict[str, Callable[..., dict[str, Any]]] = {
    "list_dir": actions.list_dir,
    "read_file": actions.read_file,
    "write_file": actions.write_file,
    "copy_path": actions.copy_path,
    "move_path": actions.move_path,
    "delete_path": actions.delete_path,
    "create_dir": actions.create_dir,
    "search_files": actions.search_files,
    "run_powershell": actions.run_powershell,
    "run_cmd": actions.run_cmd,
    "open_app": actions.open_app,
    "system_info": actions.system_info,
    "get_processes": actions.get_processes,
    "kill_process": actions.kill_process,
    "clipboard_read": actions.clipboard_read,
    "clipboard_write": actions.clipboard_write,
    "web_search": web_actions.web_search,
    "web_fetch": web_actions.web_fetch,
    "web_research": web_actions.web_research,
}
