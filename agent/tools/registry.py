from __future__ import annotations

from collections.abc import Callable
from typing import Any

from agent.tool_schemas import TOOL_SCHEMAS
from agent.tools import actions, desktop, screen
from agent.tools import web as web_actions

__all__ = ["TOOL_MAP", "TOOL_SCHEMAS"]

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
    "screen_capture": screen.screen_capture,
    "screen_read_text": screen.screen_read_text,
    "find_on_screen": screen.find_on_screen,
    "click_text": screen.click_text,
    "get_screen_size": desktop.get_screen_size,
    "get_mouse_position": desktop.get_mouse_position,
    "mouse_move": desktop.mouse_move,
    "mouse_click": desktop.mouse_click,
    "mouse_scroll": desktop.mouse_scroll,
    "type_text": desktop.type_text,
    "press_keys": desktop.press_keys,
    "list_windows": desktop.list_windows,
    "activate_window": desktop.activate_window,
    "move_window": desktop.move_window,
    "resize_window": desktop.resize_window,
    "window_action": desktop.window_action,
    "minimize_all_windows": desktop.minimize_all_windows,
    "lock_workstation": actions.lock_workstation,
    "empty_recycle_bin": actions.empty_recycle_bin,
    "zip_path": actions.zip_path,
    "unzip_path": actions.unzip_path,
    "battery_status": actions.battery_status,
    "volume_control": actions.volume_control,
    "wifi_status": actions.wifi_status,
    "rename_path": actions.rename_path,
    "duplicate_path": actions.duplicate_path,
    "reveal_in_explorer": actions.reveal_in_explorer,
    "copy_path_clipboard": actions.copy_path_clipboard,
    "sleep_workstation": actions.sleep_workstation,
    "monitor_off": actions.monitor_off,
    "open_with": actions.open_with,
    "print_path": actions.print_path,
    "file_info": actions.file_info,
    "save_clipboard_image": actions.save_clipboard_image,
    "create_shortcut": actions.create_shortcut,
    "empty_temp": actions.empty_temp,
}
