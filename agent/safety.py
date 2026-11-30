from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum


class RiskLevel(str, Enum):
    READ = "read"
    WRITE = "write"
    EXEC = "exec"
    DELETE = "delete"


@dataclass
class SafetyDecision:
    allowed: bool
    needs_confirm: bool
    reason: str = ""


DANGEROUS_PATTERNS = [
    r"\brm\s+-rf\b",
    r"\bformat\b",
    r"\bdel\s+/[sfq]",
    r"\bRemove-Item\s+.*-Recurse\s+-Force",
    r"\bshutdown\b",
    r"\brestart-computer\b",
    r"\bStop-Computer\b",
    r"\breg\s+delete\b",
    r"\bRemove-ItemProperty\b",
    r"\bSet-MpPreference\b",
    r"\bnetsh\s+advfirewall\b",
    r"\bbcdedit\b",
    r"\bdiskpart\b",
    r"\bcipher\s+/w\b",
]

# Salt okunur komut on ekleri — allowlist (onay gerektirmez)
READONLY_PS_PATTERNS = [
    re.compile(r"^\s*Get-[A-Za-z]", re.I),
    re.compile(r"^\s*Select-Object\b", re.I),
    re.compile(r"^\s*Sort-Object\b", re.I),
    re.compile(r"^\s*Where-Object\b", re.I),
    re.compile(r"^\s*Format-(List|Table|Wide)\b", re.I),
    re.compile(r"^\s*Test-Path\b", re.I),
    re.compile(r"^\s*Resolve-Path\b", re.I),
    re.compile(r"^\s*ConvertTo-Json\b", re.I),
    re.compile(r"^\s*Measure-Object\b", re.I),
    re.compile(r"^\s*Get-Date\b", re.I),
]

READONLY_CMD_PATTERNS = [
    re.compile(r"^\s*dir\b", re.I),
    re.compile(r"^\s*type\b", re.I),
    re.compile(r"^\s*echo\b", re.I),
    re.compile(r"^\s*where\b", re.I),
    re.compile(r"^\s*cd\b", re.I),
    re.compile(r"^\s*ver\b", re.I),
]

SHELL_METACHAR = re.compile(r'[&|^><;\n\r"]')
# PowerShell: boru serbest; ifade ayirici / cagri operatoru yasak
PS_UNSAFE = re.compile(r"[;&\n\r`]|&&|\|\|")
PS_BLOCKED_CMD = re.compile(r"(?i)\b(Invoke-Expression|iex|Invoke-Command|icm)\b")
PS_ENCODED = re.compile(r"(?i)(?:^|[\s-])-e(?:nc|ncodedcommand)\b")
PROTECTED_PROCESS_NAMES = frozenset(
    {
        "csrss",
        "wininit",
        "winlogon",
        "services",
        "lsass",
        "smss",
        "system",
        "registry",
        "idle",
        "memcompression",
        "secure system",
    }
)

PYTHON_DANGER_PATTERNS = [
    (r"\bsubprocess\b", "subprocess"),
    (r"\bos\.system\b", "os.system"),
    (r"\bshutil\.rmtree\b", "shutil.rmtree"),
    (r"\bsocket\b", "socket"),
    (r"\beval\s*\(", "eval"),
    (r"\bexec\s*\(", "exec"),
    (r"__import__\s*\(", "__import__"),
]


def scan_python_code(code: str) -> list[str]:
    """Uretilen Python kodunda riskli yapilari tarar."""
    found: list[str] = []
    for pattern, label in PYTHON_DANGER_PATTERNS:
        if re.search(pattern, code):
            found.append(label)
    return found


def check_python_run(code: str, cfg: dict) -> SafetyDecision:
    warnings = scan_python_code(code)
    auto = cfg.get("auto_confirm_exec", False) or cfg.get("_scheduled_auto_confirm", False)
    reason = "Python kodu calistirma"
    if warnings:
        reason += f" (uyari: {', '.join(warnings[:4])})"
    return SafetyDecision(True, not auto, reason)


def validate_shell_target(target: str) -> str | None:
    """open_app / shell hedeflerinde meta karakter kontrolu."""
    if SHELL_METACHAR.search(target):
        return "Gecersiz karakter: shell meta-karakterlerine izin verilmez"
    return None


def validate_powershell_command(command: str) -> str | None:
    """PowerShell komutunda zincir/ayirici ve tehlikeli cmdlet kontrolu."""
    cmd = command.strip()
    if not cmd:
        return "Bos PowerShell komutu"
    if PS_UNSAFE.search(cmd):
        return "Gecersiz karakter: PowerShell zincir/ayirici yasak (; & ` && ||)"
    if PS_BLOCKED_CMD.search(cmd):
        return "Engellenen komut: Invoke-Expression / Invoke-Command"
    if PS_ENCODED.search(cmd):
        return "Engellenen parametre: EncodedCommand"
    return None


def is_protected_pid(pid: int) -> bool:
    """Sistem PID araligi (Idle/System)."""
    try:
        return int(pid) <= 4
    except (TypeError, ValueError):
        return True


def is_protected_process_name(name: str) -> bool:
    return (name or "").strip().strip("[]\"'").lower() in PROTECTED_PROCESS_NAMES


def is_readonly_shell(command: str, *, powershell: bool = True) -> bool:
    """Allowlist: her boru segmentinin ilk komutu salt okunur olmali."""
    cmd = command.strip()
    if not cmd:
        return False
    if re.search(r"[<>;\n\r`]", cmd):
        return False
    if not powershell and SHELL_METACHAR.search(cmd):
        return False
    if powershell and (
        PS_UNSAFE.search(cmd) or PS_BLOCKED_CMD.search(cmd) or PS_ENCODED.search(cmd)
    ):
        return False
    patterns = READONLY_PS_PATTERNS if powershell else READONLY_CMD_PATTERNS
    segments = [s.strip() for s in cmd.split("|")]
    if not segments or any(not s for s in segments):
        return False
    return all(any(p.search(seg) for p in patterns) for seg in segments)


def classify_shell(command: str) -> RiskLevel:
    if any(re.search(p, command, re.I) for p in DANGEROUS_PATTERNS):
        return RiskLevel.DELETE
    cmd = command.strip().lower()
    write_hints = (
        "set-content",
        "add-content",
        "move-item",
        "copy-item",
        "rename-item",
        "new-item",
        "mkdir",
        "ni ",
        "mv ",
        "cp ",
    )
    if any(h in cmd for h in write_hints):
        return RiskLevel.WRITE
    if cmd.startswith("del ") or cmd.startswith("remove-item") or "rmdir" in cmd:
        return RiskLevel.DELETE
    return RiskLevel.EXEC


_READ_SETTING_VALUES = frozenset({"get", "status", "read", "durum"})


def setting_tools() -> frozenset[str]:
    """TOOL_MAP icinde adi _control ile biten araclar. Liste elle tutulmaz."""
    from agent.tools.registry import SETTING_TOOLS

    return SETTING_TOOLS


def _is_setting_read(tool_name: str, args: dict) -> bool:
    """Durum okuma onay istemez. action/mode/plan yoksa arac get varsayar."""
    if tool_name not in setting_tools():
        return False
    for key in ("action", "mode", "plan"):
        raw = args.get(key)
        if raw is None or str(raw).strip() == "":
            continue
        val = str(raw).strip().lower()
        if val in _READ_SETTING_VALUES:
            return True
        return False
    if tool_name == "playback_control":
        target = str(args.get("target") or "get").strip().lower()
        return target in _READ_SETTING_VALUES
    return True


def check_tool(tool_name: str, args: dict, cfg: dict) -> SafetyDecision:
    if tool_name in setting_tools():
        if _is_setting_read(tool_name, args or {}):
            return SafetyDecision(True, False)
        auto = bool(cfg.get("auto_confirm_exec") or cfg.get("_scheduled_auto_confirm"))
        reason = "Sistem ayari (eller serbest)" if cfg.get("hands_free") else "Sistem ayari"
        return SafetyDecision(True, not auto, reason)

    if tool_name in (
        "read_file",
        "list_dir",
        "search_files",
        "system_info",
        "get_processes",
        "clipboard_read",
        "read_selection",
        "clipboard_history",
        "clipboard_restore",
        "clipboard_clear_history",
        "web_search",
        "web_fetch",
        "web_research",
        "screen_capture",
        "screen_read_text",
        "screen_describe",
        "find_on_screen",
        "get_screen_size",
        "get_mouse_position",
        "list_windows",
        "notify",
        "remind",
        "startup_status",
        "lock_workstation",
        "battery_status",
        "wifi_status",
        "copy_path_clipboard",
        "monitor_off",
        "file_info",
        "disk_usage",
        "abort_shutdown",
    ):
        return SafetyDecision(True, False)

    if tool_name in (
        "mouse_move",
        "mouse_click",
        "mouse_scroll",
        "type_text",
        "press_keys",
        "start_menu_search",
        "click_text",
        "activate_window",
        "move_window",
        "resize_window",
        "window_action",
        "minimize_all_windows",
    ):
        auto = cfg.get("auto_confirm_gui", False) or cfg.get("auto_confirm_exec", False)
        auto = auto or cfg.get("_scheduled_auto_confirm", False)
        return SafetyDecision(True, not auto, "GUI otomasyon islemi (fare/klavye/pencere)")

    if tool_name in (
        "write_file",
        "copy_path",
        "move_path",
        "create_dir",
        "clipboard_write",
        "zip_path",
        "unzip_path",
        "rename_path",
        "duplicate_path",
        "save_clipboard_image",
        "create_shortcut",
        "copy_text_clipboard",
    ):
        auto = cfg.get("auto_confirm_write", False)
        return SafetyDecision(True, not auto, "Dosya/yazma islemi")

    if tool_name == "delete_path":
        auto = cfg.get("auto_confirm_delete", False)
        return SafetyDecision(True, not auto, "Silme islemi")
    if tool_name == "empty_recycle_bin":
        auto = cfg.get("auto_confirm_delete", False)
        return SafetyDecision(True, not auto, "Geri donusum kutusunu bosalt")
    if tool_name == "empty_temp":
        auto = cfg.get("auto_confirm_delete", False)
        return SafetyDecision(True, not auto, "Gecici klasoru temizle")
    if tool_name == "sleep_workstation":
        auto = cfg.get("auto_confirm_exec", False) or cfg.get("_scheduled_auto_confirm", False)
        return SafetyDecision(True, not auto, "Bilgisayari uykuya al")
    if tool_name == "hibernate_workstation":
        auto = cfg.get("auto_confirm_exec", False) or cfg.get("_scheduled_auto_confirm", False)
        return SafetyDecision(True, not auto, "Bilgisayari hazirda beklet")
    if tool_name in ("shutdown_workstation", "restart_workstation"):
        auto = cfg.get("auto_confirm_exec", False) or cfg.get("_scheduled_auto_confirm", False)
        reason = (
            "Bilgisayari yeniden baslat"
            if tool_name == "restart_workstation"
            else "Bilgisayari kapat"
        )
        return SafetyDecision(True, not auto, reason)
    if tool_name == "reveal_in_explorer":
        auto = cfg.get("auto_confirm_exec", False) or cfg.get("_scheduled_auto_confirm", False)
        return SafetyDecision(True, not auto, "Explorer'da goster")
    if tool_name in ("open_with", "print_path"):
        auto = cfg.get("auto_confirm_exec", False) or cfg.get("_scheduled_auto_confirm", False)
        return SafetyDecision(True, not auto, "Program acma/yazdirma")

    if tool_name in ("run_powershell", "run_cmd"):
        command = args.get("command", "")
        if tool_name == "run_cmd":
            err = validate_shell_target(command)
            if err:
                return SafetyDecision(False, False, err)
        else:
            err = validate_powershell_command(command)
            if err:
                return SafetyDecision(False, False, err)
        if is_readonly_shell(command, powershell=(tool_name == "run_powershell")):
            return SafetyDecision(True, False)
        risk = classify_shell(command)
        sched = cfg.get("_scheduled_auto_confirm", False)
        if risk == RiskLevel.DELETE:
            auto = cfg.get("auto_confirm_delete", False) or sched
            return SafetyDecision(True, not auto, "Tehlikeli shell komutu")
        if risk == RiskLevel.WRITE:
            auto = cfg.get("auto_confirm_write", False) or sched
            return SafetyDecision(True, not auto, "Yazma shell komutu")
        auto = cfg.get("auto_confirm_exec", False) or sched
        return SafetyDecision(True, not auto, "Shell komutu")

    if tool_name in ("enable_startup", "disable_startup"):
        auto = cfg.get("auto_confirm_exec", False) or cfg.get("_scheduled_auto_confirm", False)
        return SafetyDecision(True, not auto, "Windows baslangic ayari")

    if tool_name == "open_app":
        err = validate_shell_target(args.get("target", ""))
        if err:
            return SafetyDecision(False, False, err)
        auto = cfg.get("auto_confirm_exec", False) or cfg.get("_scheduled_auto_confirm", False)
        return SafetyDecision(True, not auto, "Uygulama/dosya acma")

    if tool_name == "run_python":
        return check_python_run(args.get("code", ""), cfg)

    if tool_name == "kill_process":
        pid = args.get("pid", -1)
        if is_protected_pid(pid):
            return SafetyDecision(False, False, f"Korunan sistem sureci: PID {pid}")
        auto = cfg.get("auto_confirm_exec", False) or cfg.get("_scheduled_auto_confirm", False)
        return SafetyDecision(True, not auto, "Surec sonlandirma")

    return SafetyDecision(True, True, f"Bilinmeyen arac: {tool_name}")


_confirm_hook = None


def set_confirm_hook(hook) -> None:
    global _confirm_hook
    _confirm_hook = hook


def confirm_action(description: str, auto_yes: bool = False) -> bool:
    if auto_yes:
        return True
    if _confirm_hook is not None:
        return bool(_confirm_hook(description))
    print(f"\n[ONAY] {description}")
    answer = input("Devam? (e/h): ").strip().lower()
    return answer in ("e", "evet", "y", "yes")
