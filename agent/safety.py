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


def is_readonly_shell(command: str, *, powershell: bool = True) -> bool:
    """Allowlist: yalnizca tanili salt okunur komutlar otomatik gecer."""
    cmd = command.strip()
    if not cmd:
        return False
    patterns = READONLY_PS_PATTERNS if powershell else READONLY_CMD_PATTERNS
    return any(p.search(cmd) for p in patterns)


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


def check_tool(tool_name: str, args: dict, cfg: dict) -> SafetyDecision:
    if tool_name in (
        "read_file",
        "list_dir",
        "search_files",
        "system_info",
        "get_processes",
        "clipboard_read",
        "web_search",
        "web_fetch",
        "web_research",
    ):
        return SafetyDecision(True, False)

    if tool_name in ("write_file", "copy_path", "move_path", "create_dir", "clipboard_write"):
        auto = cfg.get("auto_confirm_write", False)
        return SafetyDecision(True, not auto, "Dosya/yazma islemi")

    if tool_name == "delete_path":
        auto = cfg.get("auto_confirm_delete", False)
        return SafetyDecision(True, not auto, "Silme islemi")

    if tool_name in ("run_powershell", "run_cmd"):
        command = args.get("command", "")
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

    if tool_name == "open_app":
        err = validate_shell_target(args.get("target", ""))
        if err:
            return SafetyDecision(False, False, err)
        return SafetyDecision(True, False)

    if tool_name == "run_python":
        return check_python_run(args.get("code", ""), cfg)

    if tool_name == "kill_process":
        auto = cfg.get("auto_confirm_exec", False)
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
