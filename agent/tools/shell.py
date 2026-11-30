"""Kabuk, program acma ve sistem sorgulari. Yamali isimler actions modulunden okunur."""

from __future__ import annotations

import json
import locale
import os
import re
import shutil
import subprocess
from pathlib import Path

from agent.coerce import clamp_int
from agent.paths import resolve_path
from agent.safety import (
    is_protected_pid,
    is_protected_process_name,
    validate_powershell_command,
    validate_shell_target,
)


def _host():
    import agent.tools.actions as actions

    return actions


def _console_encoding() -> str:
    return locale.getpreferredencoding(False) or "utf-8"


def _run_powershell_proc(command: str, timeout: int) -> subprocess.CompletedProcess[bytes]:
    ps_cmd = "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; " + command
    return _host().run_hidden(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_cmd],
        capture_output=True,
        timeout=timeout,
    )


def run_powershell(command: str, timeout: int = 120) -> dict:
    err = validate_powershell_command(command)
    if err:
        return {"ok": False, "error": err}
    timeout = clamp_int(timeout, default=120, lo=5, hi=600)
    enc = _console_encoding()
    try:
        proc = _host()._run_powershell_proc(command, timeout)
    except subprocess.TimeoutExpired as e:
        stdout = (e.stdout or b"").decode(enc, errors="replace")
        stderr = (e.stderr or b"").decode(enc, errors="replace")
        return {
            "ok": False,
            "exit_code": -1,
            "stdout": stdout[-8000:],
            "stderr": (stderr + "\nZaman asimi")[-4000:],
        }
    stdout = proc.stdout.decode(enc, errors="replace")
    stderr = proc.stderr.decode(enc, errors="replace")
    return {
        "ok": proc.returncode == 0,
        "exit_code": proc.returncode,
        "stdout": stdout[-8000:],
        "stderr": stderr[-4000:],
    }


def run_cmd(command: str, timeout: int = 120, cwd: str = "") -> dict:
    err = validate_shell_target(command)
    if err:
        return {"ok": False, "error": err}
    timeout = clamp_int(timeout, default=120, lo=5, hi=600)
    workdir = ""
    if (cwd or "").strip():
        folder = _host()._expand(cwd)
        if not folder.is_dir():
            return _host()._fail("cwd_missing", f"Klasor yok: {folder}")
        workdir = str(folder)
    enc = _console_encoding()
    # shell=False: cmd.exe dogrudan; meta-karakterler validate_shell_target ile engelli
    proc = _host().run_hidden(
        ["cmd", "/d", "/s", "/c", command],
        shell=False,
        capture_output=True,
        timeout=timeout,
        cwd=workdir or None,
    )
    stdout = proc.stdout.decode(enc, errors="replace")
    stderr = proc.stderr.decode(enc, errors="replace")
    return {
        "ok": proc.returncode == 0,
        "exit_code": proc.returncode,
        "stdout": stdout[-8000:],
        "stderr": stderr[-4000:],
    }


def open_app(target: str) -> dict:
    requested = (target or "").strip()
    target = resolve_open_target(requested)
    if not target:
        return _host()._fail("empty_target", "Acilacak program veya dosya yok")
    err = validate_shell_target(target)
    if err:
        return {"ok": False, "error": err}
    low = target.lower()
    if "://" in target or low.startswith("ms-") or target.endswith(":"):
        try:
            os.startfile(target)  # type: ignore[attr-defined]
            return {"ok": True, "opened": target}
        except Exception as e:
            return {"ok": False, "error": str(e)}
    exe = _host().locate_app_executable(target)
    if not exe:
        return _host()._fail(
            "app_not_found",
            f"Program bulunamadi: {target}. Chrome icin tam kurulum yolu gerekir.",
        )
    try:
        os.startfile(exe)  # type: ignore[attr-defined]
        out: dict = {"ok": True, "opened": exe}
        if requested and requested != exe:
            out["requested"] = requested
        return out
    except Exception as e:
        return {"ok": False, "error": str(e)}


_APP_ALIASES: dict[str, str] = {
    "notepad": "notepad.exe",
    "not defteri": "notepad.exe",
    "notdefteri": "notepad.exe",
    "paint": "mspaint.exe",
    "word": "winword.exe",
    "excel": "excel.exe",
    "chrome": "chrome.exe",
    "chorme": "chrome.exe",
    "crome": "chrome.exe",
    "google chrome": "chrome.exe",
    "googlechrome": "chrome.exe",
    "edge": "msedge.exe",
    "code": "code",
    "vscode": "code",
}

_CLOCK_LEAD_RE = re.compile(
    r"^\d{1,2}[:.]\d{2}\s*[''`´\u2018\u2019]?(?:te|ta|de|da)\s+",
    re.IGNORECASE,
)
_EMBEDDED_APPS: list[tuple[str, str]] = [
    (r"(?i)google\s*chrome", "chrome.exe"),
    (r"(?i)\bchorme\b|\bcrome\b|\bchrome\b", "chrome.exe"),
    (r"(?i)not\s*defteri|\bnotepad\b", "notepad.exe"),
    (r"(?i)\bedge\b", "msedge.exe"),
    (r"(?i)\bfirefox\b", "firefox.exe"),
]

_APP_INSTALL_PATHS: dict[str, list[str]] = {
    "chrome.exe": [
        r"%ProgramFiles%\Google\Chrome\Application\chrome.exe",
        r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe",
        r"%LocalAppData%\Google\Chrome\Application\chrome.exe",
    ],
    "msedge.exe": [
        r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe",
        r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe",
    ],
    "firefox.exe": [
        r"%ProgramFiles%\Mozilla Firefox\firefox.exe",
        r"%ProgramFiles(x86)%\Mozilla Firefox\firefox.exe",
    ],
    "notepad.exe": [
        r"%SystemRoot%\System32\notepad.exe",
        r"%WINDIR%\notepad.exe",
    ],
}


def locate_app_executable(exe_name: str) -> str | None:
    """PATH veya bilinen kurulum klasorunde exe arar."""
    raw = (exe_name or "").strip().strip('"')
    if not raw:
        return None
    direct = Path(raw)
    try:
        if direct.is_file():
            return str(direct)
    except OSError:
        pass
    which = shutil.which(raw) or shutil.which(Path(raw).name)
    if which:
        return which
    key = Path(raw).name.lower()
    if not key.endswith(".exe"):
        key = f"{key}.exe"
    for cand in _APP_INSTALL_PATHS.get(key, []):
        exp = os.path.expandvars(cand)
        try:
            if Path(exp).is_file():
                return exp
        except OSError:
            continue
    return None


def resolve_open_target(target: str) -> str:
    """Saat oneki ve 'Google Chrome' gibi adlari gercek acma hedefine cevirir."""
    t = _CLOCK_LEAD_RE.sub("", (target or "").strip(), count=1).strip()
    t = re.sub(r"\s+", " ", t)
    if not t:
        return ""
    try:
        if Path(t).exists():
            return t
        resolved = Path(resolve_path(t))
        if resolved.exists():
            return str(resolved)
    except Exception:
        pass
    low = t.lower()
    if low in _APP_ALIASES:
        return _APP_ALIASES[low]
    compact = low.replace(" ", "")
    for key, exe in _APP_ALIASES.items():
        if key.replace(" ", "") == compact:
            return exe
    for pat, exe in _EMBEDDED_APPS:
        if re.search(pat, t):
            return exe
    return t


def empty_recycle_bin() -> dict:
    """Geri donusum kutusunu bosalt (onay gerektirir)."""
    r = _host().run_powershell("Clear-RecycleBin -Force -ErrorAction SilentlyContinue")
    if r.get("ok"):
        r["emptied"] = True
    return r


def battery_status() -> dict:
    """Dizustu pil yuzdesi; masaustunde pil yok."""
    r = _host().run_powershell(
        "Get-CimInstance Win32_Battery | "
        "Select-Object EstimatedChargeRemaining,BatteryStatus,Name | ConvertTo-Json"
    )
    if not r.get("ok"):
        return r
    raw = (r.get("stdout") or "").strip()
    if not raw or raw in {"null", "[]"}:
        return {"ok": True, "present": False, "percent": None}
    try:
        data = json.loads(raw)
        if isinstance(data, list):
            data = data[0] if data else {}
        if not data:
            return {"ok": True, "present": False, "percent": None}
        pct = data.get("EstimatedChargeRemaining")
        return {
            "ok": True,
            "present": True,
            "percent": pct,
            "status": data.get("BatteryStatus"),
            "name": data.get("Name") or "",
        }
    except json.JSONDecodeError:
        return {"ok": True, "present": True, "raw": raw[:500]}


def system_info() -> dict:
    return _host().run_powershell(
        "Get-CimInstance Win32_OperatingSystem | "
        "Select-Object Caption,Version,LastBootUpTime,"
        "TotalVisibleMemorySize,FreePhysicalMemory | "
        "ConvertTo-Json"
    )


def get_processes(top: int = 15) -> dict:
    top = clamp_int(top, default=15, lo=1, hi=100)
    cmd = (
        f"Get-Process | Sort-Object CPU -Descending | Select-Object -First {top} "
        "ProcessName,Id,CPU,WorkingSet | ConvertTo-Json"
    )
    return _host().run_powershell(cmd)


def kill_process(pid: int) -> dict:
    pid_i = int(pid)
    if is_protected_pid(pid_i):
        return _host()._fail("protected_process", f"Korunan sistem sureci: PID {pid_i}")
    info = _host().run_powershell(
        f"(Get-Process -Id {pid_i} -ErrorAction SilentlyContinue).ProcessName"
    )
    name = (info.get("stdout") or "").strip()
    if is_protected_process_name(name):
        return _host()._fail(
            "protected_process",
            f"Korunan surec: {name.strip()} (PID {pid_i})",
        )
    return _host().run_powershell(f"Stop-Process -Id {pid_i} -Force")
