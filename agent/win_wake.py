"""Uyku/hazirda icin Windows Task Scheduler uyandirma (tam kapali S5 degil)."""

from __future__ import annotations

import logging
import sys
import tempfile
from pathlib import Path
from xml.sax.saxutils import escape

from agent.paths import project_root
from agent.subprocess_win import run_hidden

logger = logging.getLogger("pc_agent.wake")

TASK_PREFIX = "PC-Agent-wake-"
_WAKE_TIMERS_TRIED = False


def wake_task_name(task_id: int) -> str:
    return f"{TASK_PREFIX}{int(task_id)}"


def start_boundary(next_run_at: str) -> str:
    raw = (next_run_at or "").strip().replace(" ", "T", 1)
    if len(raw) == 16:
        raw += ":00"
    return raw[:19]


def _pythonw() -> Path:
    exe = Path(sys.executable)
    pyw = exe.with_name("pythonw.exe")
    return pyw if pyw.exists() else exe


def build_wake_xml(task_id: int, next_run_at: str) -> str:
    """WakeToRun = true; eylem ajanin vakti gelen gorevlerini bir kez calistirir."""
    bound = escape(start_boundary(next_run_at))
    root = project_root()
    cli = root / "agent" / "cli.py"
    cmd = escape(str(_pythonw()))
    args = escape(f'"{cli}" --run-due')
    work = escape(str(root))
    desc = escape(f"PC Agent gorev #{int(task_id)} uyandirma")
    uri = escape(f"\\{wake_task_name(task_id)}")
    return (
        '<?xml version="1.0" encoding="UTF-16"?>\n'
        '<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">\n'
        "  <RegistrationInfo>\n"
        f"    <Description>{desc}</Description>\n"
        f"    <URI>{uri}</URI>\n"
        "  </RegistrationInfo>\n"
        "  <Triggers>\n"
        "    <TimeTrigger>\n"
        f"      <StartBoundary>{bound}</StartBoundary>\n"
        "      <Enabled>true</Enabled>\n"
        "    </TimeTrigger>\n"
        "  </Triggers>\n"
        "  <Principals>\n"
        '    <Principal id="Author">\n'
        "      <LogonType>InteractiveToken</LogonType>\n"
        "      <RunLevel>LeastPrivilege</RunLevel>\n"
        "    </Principal>\n"
        "  </Principals>\n"
        "  <Settings>\n"
        "    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>\n"
        "    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>\n"
        "    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>\n"
        "    <AllowHardTerminate>true</AllowHardTerminate>\n"
        "    <StartWhenAvailable>true</StartWhenAvailable>\n"
        "    <RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>\n"
        "    <IdleSettings>\n"
        "      <StopOnIdleEnd>false</StopOnIdleEnd>\n"
        "      <RestartOnIdle>false</RestartOnIdle>\n"
        "    </IdleSettings>\n"
        "    <AllowStartOnDemand>true</AllowStartOnDemand>\n"
        "    <Enabled>true</Enabled>\n"
        "    <Hidden>true</Hidden>\n"
        "    <RunOnlyIfIdle>false</RunOnlyIfIdle>\n"
        "    <WakeToRun>true</WakeToRun>\n"
        "    <ExecutionTimeLimit>PT3M</ExecutionTimeLimit>\n"
        "    <Priority>7</Priority>\n"
        "  </Settings>\n"
        '  <Actions Context="Author">\n'
        "    <Exec>\n"
        f"      <Command>{cmd}</Command>\n"
        f"      <Arguments>{args}</Arguments>\n"
        f"      <WorkingDirectory>{work}</WorkingDirectory>\n"
        "    </Exec>\n"
        "  </Actions>\n"
        "</Task>\n"
    )


def ensure_wake_timers() -> dict:
    """Guc ayarlarinda 'uyandirma zamanlayicilarina izin ver' (yönetici gerekebilir)."""
    global _WAKE_TIMERS_TRIED
    if _WAKE_TIMERS_TRIED or sys.platform != "win32":
        return {"ok": True, "skipped": True}
    _WAKE_TIMERS_TRIED = True
    try:
        for args in (
            ["/setacvalueindex", "SCHEME_CURRENT", "SUB_SLEEP", "RTCWAKE", "1"],
            ["/setdcvalueindex", "SCHEME_CURRENT", "SUB_SLEEP", "RTCWAKE", "1"],
        ):
            run_hidden(["powercfg", *args], capture_output=True, timeout=20)
        run_hidden(
            ["powercfg", "/setactive", "SCHEME_CURRENT"],
            capture_output=True,
            timeout=20,
        )
    except Exception as exc:
        logger.info("Uyandirma zamanlayicisi acilamadi: %s", exc)
        return {"ok": False, "error": str(exc)}
    return {"ok": True}


def register_wake_task(task_id: int, next_run_at: str) -> dict:
    if sys.platform != "win32":
        return {"ok": False, "skipped": True, "reason": "not windows"}
    bound = start_boundary(next_run_at)
    if len(bound) < 19:
        return {"ok": False, "error": "gecersiz next_run_at"}
    ensure_wake_timers()
    xml = build_wake_xml(task_id, bound)
    tmp_path = ""
    try:
        with tempfile.NamedTemporaryFile(
            suffix=".xml",
            prefix="pc-agent-wake-",
            delete=False,
        ) as fh:
            tmp_path = fh.name
        Path(tmp_path).write_text(xml, encoding="utf-16")
        proc = run_hidden(
            [
                "schtasks",
                "/Create",
                "/TN",
                wake_task_name(task_id),
                "/XML",
                tmp_path,
                "/F",
            ],
            capture_output=True,
            timeout=30,
            text=True,
        )
        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout or "").strip()[:400]
            logger.warning("schtasks create #%s: %s", task_id, err)
            return {"ok": False, "error": err or f"schtasks {proc.returncode}"}
        return {"ok": True, "name": wake_task_name(task_id), "start": bound}
    except Exception as exc:
        logger.warning("Uyandirma gorevi yazilamadi #%s: %s", task_id, exc)
        return {"ok": False, "error": str(exc)}
    finally:
        if tmp_path:
            Path(tmp_path).unlink(missing_ok=True)


def unregister_wake_task(task_id: int) -> dict:
    if sys.platform != "win32":
        return {"ok": False, "skipped": True, "reason": "not windows"}
    try:
        proc = run_hidden(
            ["schtasks", "/Delete", "/TN", wake_task_name(task_id), "/F"],
            capture_output=True,
            timeout=20,
            text=True,
        )
        if proc.returncode != 0:
            return {"ok": True, "removed": False}
        return {"ok": True, "removed": True, "name": wake_task_name(task_id)}
    except Exception as exc:
        logger.info("Uyandirma gorevi silinemedi #%s: %s", task_id, exc)
        return {"ok": False, "error": str(exc)}


_MUTEX_HANDLE = None


def claim_scheduler_mutex() -> bool:
    """Ayni oturumda tek zamanlayici. True = bu surec sahip (veya zaten sahipti)."""
    global _MUTEX_HANDLE
    if sys.platform != "win32":
        return True
    if _MUTEX_HANDLE:
        return True
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        handle = kernel32.CreateMutexW(None, False, "Local\\PC-Agent-scheduler")
        if not handle:
            return True
        if kernel32.GetLastError() == 183:
            kernel32.CloseHandle(handle)
            return False
        _MUTEX_HANDLE = handle
        return True
    except Exception:
        return True
