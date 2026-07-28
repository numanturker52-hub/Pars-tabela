from __future__ import annotations

import logging
import os
import shutil
import subprocess
import time
from pathlib import Path
from subprocess import Popen

from agent.brain import ollama_available
from agent.subprocess_win import popen_hidden

logger = logging.getLogger("pc_agent.ollama")

_MANAGED: OllamaLifecycle | None = None


def find_ollama_exe() -> Path | None:
    """Windows'ta ollama.exe yolunu bulur."""
    candidates: list[Path] = []
    local = os.environ.get("LOCALAPPDATA", "")
    if local:
        candidates.append(Path(local) / "Programs" / "Ollama" / "ollama.exe")
    pf = os.environ.get("ProgramFiles", "")
    if pf:
        candidates.append(Path(pf) / "Ollama" / "ollama.exe")
    pf86 = os.environ.get("ProgramFiles(x86)", "")
    if pf86:
        candidates.append(Path(pf86) / "Ollama" / "ollama.exe")

    which = shutil.which("ollama")
    if which:
        candidates.append(Path(which))

    for p in candidates:
        if p.is_file():
            return p
    return None


class OllamaLifecycle:
    """Agent acilisinda Ollama baslat, yalnizca biz baslattiysak kapanista durdur."""

    def __init__(self, cfg: dict):
        self.url = cfg.get("ollama_url", "http://127.0.0.1:11434")
        self._proc: Popen | None = None
        self._started_by_agent = False

    @property
    def started_by_agent(self) -> bool:
        return self._started_by_agent

    def start_if_needed(self, wait_seconds: float = 25) -> bool:
        """Ollama calismiyorsa serve baslatir. True = biz baslattik."""
        if ollama_available(self.url):
            logger.info("Ollama zaten calisiyor — dokunulmuyor")
            return False

        exe = find_ollama_exe()
        if exe is None:
            logger.warning("ollama.exe bulunamadi — dogal dil icin Ollama kurun")
            return False

        try:
            self._proc = popen_hidden(
                [str(exe), "serve"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except Exception as exc:
            logger.warning("Ollama serve baslatilamadi: %s", exc)
            return False

        deadline = time.time() + wait_seconds
        while time.time() < deadline:
            if self._proc.poll() is not None:
                logger.warning("Ollama serve erken kapandi (cikis %s)", self._proc.returncode)
                self._proc = None
                return False
            if ollama_available(self.url):
                self._started_by_agent = True
                logger.info("Ollama serve baslatildi (pid %s)", self._proc.pid)
                return True
            time.sleep(0.4)

        logger.warning("Ollama hazir olmadi (%ss timeout)", wait_seconds)
        return False

    def stop_if_started(self) -> None:
        """Yalnizca bu oturumda biz baslattıysak Ollama'yi kapat."""
        if not self._started_by_agent or self._proc is None:
            return
        pid = self._proc.pid
        try:
            if self._proc.poll() is None:
                self._proc.terminate()
                try:
                    self._proc.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    self._proc.kill()
                    self._proc.wait(timeout=3)
            logger.info("Ollama durduruldu (pid %s)", pid)
        except Exception as exc:
            logger.warning("Ollama durdurulamadi: %s", exc)
        finally:
            self._proc = None
            self._started_by_agent = False


def begin_managed(cfg: dict) -> OllamaLifecycle | None:
    """Agent GUI baslatilirken cagir."""
    global _MANAGED
    if not cfg.get("ollama_auto_lifecycle", True):
        return None
    _MANAGED = OllamaLifecycle(cfg)
    _MANAGED.start_if_needed()
    return _MANAGED


def end_managed() -> None:
    """Agent GUI kapanirken cagir."""
    global _MANAGED
    if _MANAGED is not None:
        _MANAGED.stop_if_started()
        _MANAGED = None
