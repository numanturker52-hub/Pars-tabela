from __future__ import annotations

import base64
import json
import locale
import os
import re
import shutil
import subprocess
import time
import zipfile
from datetime import datetime
from pathlib import Path

from agent.coerce import clamp_int
from agent.paths import resolve_path
from agent.safety import (
    is_protected_pid,
    is_protected_process_name,
    validate_powershell_command,
    validate_shell_target,
)
from agent.subprocess_win import popen_hidden, run_hidden


def _fail(code: str, message: str, **fields) -> dict:
    out: dict = {"ok": False, "error": message, "error_code": code}
    out.update(fields)
    return out


def _expand(path: str) -> Path:
    return Path(resolve_path(path)).resolve()


def _send_to_trash(fp: Path) -> bool:
    """Dosya/klasoru Geri Donusum Kutusu'na tasir. send2trash yoksa False."""
    try:
        from send2trash import send2trash
    except ImportError:
        return False
    try:
        send2trash(str(fp))
        return True
    except Exception:
        return False


def _console_encoding() -> str:
    return locale.getpreferredencoding(False) or "utf-8"


def _run_powershell_proc(command: str, timeout: int) -> subprocess.CompletedProcess[bytes]:
    ps_cmd = "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; " + command
    return run_hidden(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_cmd],
        capture_output=True,
        timeout=timeout,
    )


def list_dir(path: str = ".", pattern: str = "*", recursive: bool = False) -> dict:
    root = _expand(path)
    if not root.exists():
        return _fail("path_not_found", f"Klasor yok: {root}", path=str(root))
    items = []
    iterator = root.rglob(pattern) if recursive else root.glob(pattern)
    for p in sorted(iterator):
        try:
            stat = p.stat()
            items.append(
                {
                    "name": p.name,
                    "path": str(p),
                    "is_dir": p.is_dir(),
                    "size": stat.st_size,
                    "modified": datetime.fromtimestamp(stat.st_mtime).isoformat(timespec="seconds"),
                }
            )
        except OSError:
            continue
        if len(items) >= 500:
            break
    return {
        "ok": True,
        "path": str(root),
        "count": len(items),
        "recursive": bool(recursive),
        "items": items,
    }


def read_file(path: str, max_chars: int = 12000) -> dict:
    max_chars = clamp_int(max_chars, default=12000, lo=100, hi=100000)
    fp = _expand(path)
    if not fp.exists():
        return _fail("file_not_found", f"Dosya yok: {fp}", path=str(fp))
    if fp.is_dir():
        return {"ok": False, "error": "Bu bir klasor, dosya degil"}
    try:
        text = fp.read_text(encoding="utf-8", errors="replace")
    except Exception as e:
        return {"ok": False, "error": str(e)}
    truncated = len(text) > max_chars
    if truncated:
        text = text[:max_chars]
    return {"ok": True, "path": str(fp), "content": text, "truncated": truncated}


def write_file(path: str, content: str, append: bool = False) -> dict:
    fp = _expand(path)
    fp.parent.mkdir(parents=True, exist_ok=True)
    data = content.encode("utf-8")

    if append:
        with open(fp, "a", encoding="utf-8") as f:
            f.write(content)
        return {"ok": True, "path": str(fp), "append": True, "bytes": len(data)}

    # Atomik yazma: gecici dosyaya yaz, mevcut dosyayi .bak'a al, sonra replace
    backup: str | None = None
    if fp.exists() and fp.is_file():
        bak = fp.with_suffix(fp.suffix + ".bak")
        try:
            shutil.copy2(fp, bak)
            backup = str(bak)
        except OSError:
            backup = None

    tmp = fp.with_name(fp.name + ".tmp")
    try:
        with open(tmp, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, fp)
    except OSError as e:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
        return _fail("write_failed", str(e), path=str(fp))

    result = {"ok": True, "path": str(fp), "append": False, "bytes": len(data)}
    if backup:
        result["backup"] = backup
    return result


def copy_path(source: str, destination: str) -> dict:
    src, dst = _expand(source), _expand(destination)
    if not src.exists():
        return _fail("path_not_found", f"Kaynak yok: {src}", path=str(src))
    if src.is_dir():
        if dst.exists():
            return {"ok": False, "error": "Hedef zaten var (klasor)"}
        shutil.copytree(src, dst)
    else:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
    return {"ok": True, "source": str(src), "destination": str(dst)}


def move_path(source: str, destination: str) -> dict:
    src, dst = _expand(source), _expand(destination)
    if not src.exists():
        return _fail("path_not_found", f"Kaynak yok: {src}", path=str(src))
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(src), str(dst))
    return {"ok": True, "source": str(src), "destination": str(dst)}


def delete_path(path: str, permanent: bool = False) -> dict:
    fp = _expand(path)
    if not fp.exists():
        return _fail("path_not_found", f"Yol yok: {fp}", path=str(fp))
    if not permanent and _send_to_trash(fp):
        return {"ok": True, "deleted": str(fp), "trashed": True}
    if fp.is_dir():
        shutil.rmtree(fp)
    else:
        fp.unlink()
    return {"ok": True, "deleted": str(fp), "trashed": False}


def create_dir(path: str) -> dict:
    fp = _expand(path)
    fp.mkdir(parents=True, exist_ok=True)
    return {"ok": True, "path": str(fp)}


def search_files(root: str, query: str, max_results: int = 100) -> dict:
    max_results = clamp_int(max_results, default=100, lo=1, hi=500)
    base = _expand(root)
    if not base.exists():
        return _fail("path_not_found", f"Kok yol yok: {base}", path=str(base))
    q = query.lower()
    hits: list[str] = []
    for p in base.rglob("*"):
        if len(hits) >= max_results:
            break
        try:
            if q in p.name.lower():
                hits.append(str(p))
        except OSError:
            continue
    return {"ok": True, "root": str(base), "query": query, "matches": hits}


def run_powershell(command: str, timeout: int = 120) -> dict:
    err = validate_powershell_command(command)
    if err:
        return {"ok": False, "error": err}
    timeout = clamp_int(timeout, default=120, lo=5, hi=600)
    enc = _console_encoding()
    try:
        proc = _run_powershell_proc(command, timeout)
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


def run_cmd(command: str, timeout: int = 120) -> dict:
    err = validate_shell_target(command)
    if err:
        return {"ok": False, "error": err}
    timeout = clamp_int(timeout, default=120, lo=5, hi=600)
    enc = _console_encoding()
    # shell=False: cmd.exe dogrudan; meta-karakterler validate_shell_target ile engelli
    proc = run_hidden(
        ["cmd", "/d", "/s", "/c", command],
        shell=False,
        capture_output=True,
        timeout=timeout,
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
    target = target.strip()
    err = validate_shell_target(target)
    if err:
        return {"ok": False, "error": err}
    try:
        if Path(target).exists():
            os.startfile(target)  # type: ignore[attr-defined]
        else:
            popen_hidden(["cmd", "/c", "start", "", target])
        return {"ok": True, "opened": target}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def lock_workstation() -> dict:
    """Windows oturumunu kilitle (Win+L)."""
    try:
        import ctypes

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        lock = getattr(user32, "LockWorkStation", None) if user32 is not None else None
        if lock is None:
            return _fail("unsupported", "Oturum kilitleme yalnizca Windows")
        if not lock():
            return _fail("lock_failed", "Kilitleme basarisiz")
        return {"ok": True, "locked": True}
    except Exception as e:
        return _fail("lock_failed", str(e))


def sleep_workstation() -> dict:
    """Bilgisayari uykuya al (onay gerektirir)."""
    try:
        import ctypes

        powrprof = getattr(getattr(ctypes, "windll", None), "powrprof", None)
        suspend = getattr(powrprof, "SetSuspendState", None) if powrprof is not None else None
        if suspend is None:
            return _fail("unsupported", "Uyku yalnizca Windows")
        if not suspend(False, True, False):
            return _fail("sleep_failed", "Uyku basarisiz")
        return {"ok": True, "sleeping": True}
    except Exception as e:
        return _fail("sleep_failed", str(e))


def hibernate_workstation() -> dict:
    """Bilgisayari hazirda beklet (onay gerektirir)."""
    try:
        import ctypes

        powrprof = getattr(getattr(ctypes, "windll", None), "powrprof", None)
        suspend = getattr(powrprof, "SetSuspendState", None) if powrprof is not None else None
        if suspend is None:
            return _fail("unsupported", "Hazirda bekle yalnizca Windows")
        if not suspend(True, True, False):
            return _fail("hibernate_failed", "Hazirda bekle basarisiz")
        return {"ok": True, "hibernating": True}
    except Exception as e:
        return _fail("hibernate_failed", str(e))


def monitor_off() -> dict:
    """Ekrani kapat (fare/tus ile acilir)."""
    try:
        import ctypes

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        send = getattr(user32, "SendMessageW", None) if user32 is not None else None
        if send is None:
            return _fail("unsupported", "Ekran kapatma yalnizca Windows")
        send(0xFFFF, 0x0112, 0xF170, 2)
        return {"ok": True, "monitor_off": True}
    except Exception as e:
        return _fail("monitor_failed", str(e))


_SHUTDOWN_DELAY = 60


def _run_shutdown(args: list[str]) -> dict:
    try:
        proc = run_hidden(["shutdown", *args], capture_output=True, timeout=15)
    except Exception as e:
        return _fail("shutdown_failed", str(e))
    enc = _console_encoding()
    stdout = (proc.stdout or b"").decode(enc, errors="replace")
    stderr = (proc.stderr or b"").decode(enc, errors="replace")
    if proc.returncode not in (0, 1116):
        return _fail(
            "shutdown_failed",
            (stderr or stdout or f"exit {proc.returncode}").strip()[:400],
        )
    return {"ok": True, "exit_code": proc.returncode}


def shutdown_workstation() -> dict:
    """Bilgisayari kapat (onay, 60 sn)."""
    r = _run_shutdown(["/s", "/t", str(_SHUTDOWN_DELAY)])
    if not r.get("ok"):
        return r
    return {"ok": True, "shutting_down": True, "delay": _SHUTDOWN_DELAY}


def restart_workstation() -> dict:
    """Bilgisayari yeniden baslat (onay, 60 sn)."""
    r = _run_shutdown(["/r", "/t", str(_SHUTDOWN_DELAY)])
    if not r.get("ok"):
        return r
    return {"ok": True, "restarting": True, "delay": _SHUTDOWN_DELAY}


def abort_shutdown() -> dict:
    """Bekleyen kapatma/yeniden baslatmayi iptal et."""
    r = _run_shutdown(["/a"])
    if not r.get("ok"):
        return r
    return {"ok": True, "shutdown_aborted": True}


def _duplicate_dest(src: Path) -> Path:
    if src.is_dir():
        stem, suffix = src.name, ""
    else:
        stem, suffix = src.stem, src.suffix
    dest = src.parent / f"{stem} - kopya{suffix}"
    n = 2
    while dest.exists():
        dest = src.parent / f"{stem} - kopya {n}{suffix}"
        n += 1
    return dest


def duplicate_path(path: str) -> dict:
    """Ayni klasorde ' - kopya' adli bir kopya olustur."""
    src = Path(resolve_path(path))
    if not src.exists():
        return _fail("path_not_found", f"Bulunamadi: {src}")
    dest = _duplicate_dest(src)
    try:
        if src.is_dir():
            shutil.copytree(src, dest)
        else:
            shutil.copy2(src, dest)
        return {
            "ok": True,
            "source": str(src),
            "destination": str(dest),
            "duplicated": True,
        }
    except Exception as e:
        return _fail("duplicate_failed", str(e))


def reveal_in_explorer(path: str) -> dict:
    """Dosya/klasoru Explorer'da secili goster."""
    src = Path(resolve_path(path))
    if not src.exists():
        return _fail("path_not_found", f"Bulunamadi: {src}")
    try:
        popen_hidden(["explorer", f"/select,{src}"])
        return {"ok": True, "revealed": str(src)}
    except Exception as e:
        return _fail("reveal_failed", str(e))


def copy_path_clipboard(path: str) -> dict:
    """Tam yolu panoya kopyala."""
    p = str(Path(resolve_path(path)))
    r = clipboard_write(p)
    if r.get("ok"):
        r["copied_path"] = p
    return r


_APP_ALIASES: dict[str, str] = {
    "notepad": "notepad.exe",
    "not defteri": "notepad.exe",
    "notdefteri": "notepad.exe",
    "paint": "mspaint.exe",
    "word": "winword.exe",
    "excel": "excel.exe",
    "chrome": "chrome.exe",
    "edge": "msedge.exe",
    "code": "code",
    "vscode": "code",
}


def open_with(path: str, app: str) -> dict:
    """Dosyayi belirtilen programla ac."""
    src = Path(resolve_path(path))
    if not src.exists():
        return _fail("path_not_found", f"Bulunamadi: {src}")
    raw = (app or "").strip().lower()
    exe = _APP_ALIASES.get(raw) or _APP_ALIASES.get(raw.replace(" ", "")) or (app or "").strip()
    err = validate_shell_target(exe) or validate_shell_target(str(src))
    if err:
        return {"ok": False, "error": err}
    try:
        popen_hidden(["cmd", "/c", "start", "", exe, str(src)])
        return {"ok": True, "opened": str(src), "app": exe}
    except Exception as e:
        return _fail("open_failed", str(e))


def print_path(path: str) -> dict:
    """Dosyayi varsayilan yaziciya gonder."""
    src = Path(resolve_path(path))
    if not src.exists() or src.is_dir():
        return _fail("path_not_found", f"Dosya bulunamadi: {src}")
    try:
        os.startfile(str(src), "print")  # type: ignore[attr-defined]
        return {"ok": True, "printed": str(src)}
    except Exception as e:
        return _fail("print_failed", str(e))


def file_info(path: str) -> dict:
    """Boyut, tarih, tur."""
    src = Path(resolve_path(path))
    if not src.exists():
        return _fail("path_not_found", f"Bulunamadi: {src}")
    st = src.stat()
    return {
        "ok": True,
        "path": str(src),
        "size": st.st_size,
        "modified": datetime.fromtimestamp(st.st_mtime).strftime("%d.%m.%Y %H:%M"),
        "is_dir": src.is_dir(),
        "info": True,
    }


def save_clipboard_image(destination: str = "") -> dict:
    """Panodaki resmi PNG olarak kaydet (varsayilan: masaustu)."""
    try:
        from PIL import ImageGrab
    except ImportError:
        return _fail("missing_dep", "Pillow yok (pip install pillow)")
    grabbed = ImageGrab.grabclipboard()
    if grabbed is None or isinstance(grabbed, list):
        return _fail("empty_clipboard", "Panoda resim yok")
    dest_raw = (destination or "").strip()
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    if dest_raw:
        dest = Path(resolve_path(dest_raw))
        if dest.exists() and dest.is_dir():
            dest = dest / f"pano_{stamp}.png"
        elif dest.suffix.lower() not in {".png", ".jpg", ".jpeg", ".bmp", ".webp"}:
            dest = dest.parent / f"{dest.name}.png"
    else:
        dest = Path(resolve_path("masaustu")) / f"pano_{stamp}.png"
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        grabbed.save(str(dest))
        return {"ok": True, "path": str(dest), "saved_image": True}
    except Exception as e:
        return _fail("save_failed", str(e))


def create_shortcut(path: str, destination: str = "") -> dict:
    """Masaustune (veya verilen klasore) .url kisayolu yaz."""
    src = Path(resolve_path(path))
    if not src.exists():
        return _fail("path_not_found", f"Bulunamadi: {src}")
    dest_raw = (destination or "").strip()
    dest_base = Path(resolve_path(dest_raw or "masaustu"))
    if dest_base.exists() and dest_base.is_dir():
        dest = dest_base / f"{src.name}.url"
    elif dest_base.suffix.lower() == ".url":
        dest = dest_base
    else:
        dest = dest_base.parent / f"{dest_base.name}.url"
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(f"[InternetShortcut]\nURL={src.resolve().as_uri()}\n", encoding="utf-8")
        return {
            "ok": True,
            "path": str(src),
            "shortcut": str(dest),
            "created_shortcut": True,
        }
    except Exception as e:
        return _fail("shortcut_failed", str(e))


def empty_temp() -> dict:
    """Kullanici TEMP klasorundeki ogeleri siler (onay)."""
    root = Path(os.environ.get("TEMP") or os.environ.get("TMP") or resolve_path("temp"))
    if not root.exists() or not root.is_dir():
        return _fail("path_not_found", f"Temp yok: {root}")
    removed = 0
    skipped = 0
    for child in list(root.iterdir()):
        try:
            if not _send_to_trash(child):
                if child.is_dir():
                    shutil.rmtree(child)
                else:
                    child.unlink()
            removed += 1
        except OSError:
            skipped += 1
    return {
        "ok": True,
        "emptied_temp": True,
        "count": removed,
        "skipped": skipped,
        "path": str(root),
    }


def disk_usage(path: str = "") -> dict:
    """Surucude bos/toplam alan (shutil)."""
    raw = (path or "").strip()
    if raw:
        target = Path(resolve_path(raw))
        if target.is_file():
            target = target.parent
        probe = str(target)
    else:
        probe = str(Path.home())
    try:
        usage = shutil.disk_usage(probe)
    except OSError as e:
        return _fail("disk_failed", str(e), path=probe)
    return {
        "ok": True,
        "disk": True,
        "path": probe,
        "total": usage.total,
        "used": usage.used,
        "free": usage.free,
    }


def copy_text_clipboard(path: str) -> dict:
    """Metin dosyasinin icerigini panoya kopyala."""
    src = Path(resolve_path(path))
    if not src.exists() or not src.is_file():
        return _fail("path_not_found", f"Bulunamadi: {src}")
    try:
        sample = src.read_bytes()[:8192]
    except OSError as e:
        return _fail("read_failed", str(e))
    if b"\x00" in sample:
        return _fail("not_text", "Metin dosyasi degil")
    text = ""
    for enc in ("utf-8", "utf-8-sig", "cp1254"):
        try:
            text = src.read_text(encoding=enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        return _fail("not_text", "Metin dosyasi degil")
    truncated = False
    if len(text) > 1_000_000:
        text = text[:1_000_000]
        truncated = True
    wr = clipboard_write(text)
    if not wr.get("ok"):
        return wr
    return {
        "ok": True,
        "path": str(src),
        "copied_text": True,
        "chars": len(text),
        "truncated": truncated,
    }


_VK_VOLUME_MUTE = 0xAD
_VK_VOLUME_DOWN = 0xAE
_VK_VOLUME_UP = 0xAF
_VK_MEDIA_NEXT = 0xB0
_VK_MEDIA_PREV = 0xB1
_VK_MEDIA_STOP = 0xB2
_VK_MEDIA_PLAY = 0xB3
_KEYEVENTF_EXTENDEDKEY = 0x0001
_KEYEVENTF_KEYUP = 0x0002


def _send_vk(vk: int) -> str | None:
    try:
        import ctypes

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        keybd = getattr(user32, "keybd_event", None) if user32 is not None else None
        if keybd is None:
            return "Medya tuslari yalnizca Windows"
        keybd(vk, 0, _KEYEVENTF_EXTENDEDKEY, 0)
        keybd(vk, 0, _KEYEVENTF_EXTENDEDKEY | _KEYEVENTF_KEYUP, 0)
        return None
    except Exception as e:
        return str(e)


def _guid(d1: int, d2: int, d3: int, d4: tuple[int, ...]):
    import ctypes

    class GUID(ctypes.Structure):
        _fields_ = [
            ("Data1", ctypes.c_uint32),
            ("Data2", ctypes.c_uint16),
            ("Data3", ctypes.c_uint16),
            ("Data4", ctypes.c_ubyte * 8),
        ]

    g = GUID()
    g.Data1 = d1
    g.Data2 = d2
    g.Data3 = d3
    for i, b in enumerate(d4):
        g.Data4[i] = b
    return g


def _com_method(this: object, index: int, restype, *argtypes):
    import ctypes

    ptr = ctypes.cast(this, ctypes.POINTER(ctypes.c_void_p))  # type: ignore[arg-type]
    vtbl = ctypes.cast(ptr[0], ctypes.POINTER(ctypes.c_void_p))
    return ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)(vtbl[index])


def _endpoint_volume():
    """(volume_iface, release_fn) veya (None, hata)."""
    import ctypes

    ole32 = getattr(getattr(ctypes, "windll", None), "ole32", None)
    if ole32 is None:
        return None, "Ses yalnizca Windows"
    clsid = _guid(0xBCDE0395, 0xE52F, 0x467C, (0x8E, 0x3D, 0xC4, 0x57, 0x92, 0x91, 0x69, 0x2E))
    iid_enum = _guid(0xA95664D2, 0x9614, 0x4F35, (0xA7, 0x46, 0xDE, 0x8D, 0xB6, 0x36, 0x17, 0xE6))
    iid_vol = _guid(0x5CDF2C82, 0x841E, 0x4546, (0x97, 0x22, 0x0C, 0xF7, 0x40, 0x78, 0x22, 0x9A))
    ole32.CoInitialize(None)
    enumerator = ctypes.c_void_p()
    hr = ole32.CoCreateInstance(
        ctypes.byref(clsid),
        None,
        1,
        ctypes.byref(iid_enum),
        ctypes.byref(enumerator),
    )
    if hr < 0 or not enumerator:
        return None, "Ses aygiti yok"
    device = ctypes.c_void_p()
    get_default = _com_method(
        enumerator,
        4,
        ctypes.HRESULT,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.POINTER(ctypes.c_void_p),
    )
    hr = get_default(enumerator, 0, 0, ctypes.byref(device))
    if hr < 0 or not device:
        _com_method(enumerator, 2, ctypes.c_ulong)(enumerator)
        return None, "Varsayilan hoparlor yok"
    volume = ctypes.c_void_p()
    activate = _com_method(
        device,
        3,
        ctypes.HRESULT,
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_void_p),
    )
    hr = activate(device, ctypes.byref(iid_vol), 1, None, ctypes.byref(volume))
    _com_method(device, 2, ctypes.c_ulong)(device)
    _com_method(enumerator, 2, ctypes.c_ulong)(enumerator)
    if hr < 0 or not volume:
        return None, "Ses kontrolu acilamadi"

    def _release() -> None:
        _com_method(volume, 2, ctypes.c_ulong)(volume)

    return volume, _release


def _mute_get() -> bool | None:
    import ctypes

    try:
        volume, rel = _endpoint_volume()
        if volume is None:
            return None
        try:
            muted = ctypes.c_int()
            get_mute = _com_method(volume, 15, ctypes.HRESULT, ctypes.POINTER(ctypes.c_int))
            hr = get_mute(volume, ctypes.byref(muted))
            if hr < 0:
                return None
            return bool(muted.value)
        finally:
            if callable(rel):
                rel()
    except Exception:
        return None


def _mute_set(muted: bool) -> str | None:
    import ctypes

    try:
        volume, rel = _endpoint_volume()
        if volume is None:
            return str(rel) if isinstance(rel, str) else "Ses aygiti yok"
        try:
            set_mute = _com_method(
                volume,
                14,
                ctypes.HRESULT,
                ctypes.c_int,
                ctypes.c_void_p,
            )
            hr = set_mute(volume, 1 if muted else 0, None)
            if hr < 0:
                return "Ses kilitlenemedi"
            return None
        finally:
            if callable(rel):
                rel()
    except Exception as e:
        return str(e)


def volume_control(action: str, steps: int = 5) -> dict:
    """mute / unmute / toggle / get / up / down — mute Core Audio, seviye tus."""
    act = (action or "mute").strip().lower()
    if act in {"kapat", "kes", "sustur", "off", "sessiz"}:
        act = "mute"
    if act in {"ac", "aç", "on"}:
        act = "unmute"
    if act in {"status", "read", "durum"}:
        act = "get"
    steps_n = clamp_int(steps, default=5, lo=1, hi=50)
    if act == "get":
        cur = _mute_get()
        if cur is None:
            return _fail("unsupported", "Ses durumu okunamadi")
        return {"ok": True, "volume": "mute" if cur else "unmute"}
    if act == "toggle":
        cur = _mute_get()
        if cur is None:
            return _fail("unsupported", "Ses durumu okunamadi")
        act = "unmute" if cur else "mute"
    if act in {"mute", "unmute"}:
        want = act == "mute"
        cur = _mute_get()
        if cur is None:
            return _fail("unsupported", "Ses durumu okunamadi")
        if cur != want:
            err = _mute_set(want)
            if err:
                return _fail("unsupported", err)
        return {"ok": True, "volume": act}
    vk = {"up": _VK_VOLUME_UP, "down": _VK_VOLUME_DOWN}.get(act)
    if vk is None:
        return _fail("invalid_action", f"Gecersiz ses eylemi: {action}")
    for _ in range(steps_n):
        err = _send_vk(vk)
        if err:
            return _fail("unsupported", err)
    return {"ok": True, "volume": act, "steps": steps_n}


def media_control(action: str) -> dict:
    """next / prev / stop / play — Windows medya tuslari."""
    act = (action or "play").strip().lower()
    if act in {"pause", "toggle"}:
        act = "play"
    vk = {
        "next": _VK_MEDIA_NEXT,
        "prev": _VK_MEDIA_PREV,
        "stop": _VK_MEDIA_STOP,
        "play": _VK_MEDIA_PLAY,
    }.get(act)
    if vk is None:
        return _fail("invalid_action", f"Gecersiz medya eylemi: {action}")
    err = _send_vk(vk)
    if err:
        return _fail("unsupported", err)
    return {"ok": True, "media": act}


def _brightness_current() -> int | None:
    r = run_powershell(
        "Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness | "
        "Select-Object CurrentBrightness | ConvertTo-Json"
    )
    if not r.get("ok"):
        return None
    raw = (r.get("stdout") or "").strip()
    if not raw or raw in {"null", "[]"}:
        return None
    try:
        data = json.loads(raw)
        row = data[0] if isinstance(data, list) else data
        if not isinstance(row, dict):
            return None
        val = row.get("CurrentBrightness")
        if val is None:
            return None
        return clamp_int(val, default=0, lo=0, hi=100)
    except json.JSONDecodeError:
        return None


def brightness_control(action: str, percent: int = 50) -> dict:
    """up / down / set / get — dizustu ekran parlakligi (WMI)."""
    act = (action or "get").strip().lower()
    if act in {"status", "read"}:
        act = "get"
    if act == "get":
        cur = _brightness_current()
        if cur is None:
            return _fail("unsupported", "Parlaklik okunamadi (masaüstü ekran)")
        return {"ok": True, "brightness": cur}
    if act in {"up", "down"}:
        cur = _brightness_current()
        if cur is None:
            cur = 50
        delta = 10
        target = min(100, cur + delta) if act == "up" else max(0, cur - delta)
    elif act == "set":
        target = clamp_int(percent, default=50, lo=0, hi=100)
    else:
        return _fail("invalid_action", f"Gecersiz parlaklik eylemi: {action}")
    r = run_powershell(
        "(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods)"
        f".WmiSetBrightness(1,{target})"
    )
    if not r.get("ok"):
        return _fail("unsupported", r.get("error") or r.get("stderr") or "Parlaklik ayarlanamadi")
    return {"ok": True, "brightness": target}


def rename_path(path: str, new_name: str) -> dict:
    """Dosya/klasor adini ayni klasorde degistir."""
    src = Path(resolve_path(path))
    if not src.exists():
        return _fail("path_not_found", f"Bulunamadi: {src}")
    raw = (new_name or "").strip().strip("\"'`")
    name = Path(raw.replace("\\", "/")).name
    if not name or name in {".", ".."}:
        return _fail("invalid_name", "Gecersiz yeni ad")
    if not Path(name).suffix and src.suffix:
        name = f"{name}{src.suffix}"
    dest = src.parent / name
    if dest.resolve() == src.resolve():
        return {"ok": True, "path": str(src), "destination": str(dest), "renamed": True}
    if dest.exists():
        return _fail("already_exists", f"Hedef var: {dest}")
    try:
        src.rename(dest)
        return {"ok": True, "path": str(src), "destination": str(dest), "renamed": True}
    except Exception as e:
        return _fail("rename_failed", str(e))


def wifi_status() -> dict:
    """Wi-Fi / ag baglantisi (salt okunur)."""
    r = run_powershell(
        "Get-NetAdapter | Where-Object Name -Match 'Wi-Fi|WiFi|WLAN' | "
        "Select-Object Name,Status,LinkSpeed | ConvertTo-Json"
    )
    if not r.get("ok"):
        return r
    raw = (r.get("stdout") or "").strip()
    adapters: list[dict] = []
    if raw and raw not in {"null", "[]"}:
        try:
            data = json.loads(raw)
            rows = data if isinstance(data, list) else [data]
            for row in rows:
                if not isinstance(row, dict):
                    continue
                adapters.append(
                    {
                        "name": row.get("Name") or "",
                        "status": row.get("Status") or "",
                        "speed": str(row.get("LinkSpeed") or ""),
                    }
                )
        except json.JSONDecodeError:
            return {"ok": True, "connected": False, "adapters": [], "raw": raw[:500]}
    connected = any(str(a.get("status") or "").lower() == "up" for a in adapters)
    return {"ok": True, "connected": connected, "adapters": adapters}


_THEME_KEY = r"HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Themes\Personalize"


def _theme_get_light() -> int | None:
    r = run_powershell(
        f"Get-ItemProperty -Path {_THEME_KEY} | "
        "Select-Object AppsUseLightTheme,SystemUsesLightTheme | ConvertTo-Json"
    )
    if not r.get("ok"):
        return None
    raw = (r.get("stdout") or "").strip()
    if not raw or raw in {"null", "[]"}:
        return None
    try:
        data = json.loads(raw)
        row = data[0] if isinstance(data, list) else data
        if not isinstance(row, dict):
            return None
        val = row.get("AppsUseLightTheme")
        if val is None:
            val = row.get("SystemUsesLightTheme")
        if val is None:
            return None
        return 1 if int(val) else 0
    except (json.JSONDecodeError, TypeError, ValueError):
        return None


def theme_control(action: str) -> dict:
    """dark / light / toggle / get — Windows uygulama+sistem temasi."""
    act = (action or "get").strip().lower()
    if act in {"status", "read"}:
        act = "get"
    if act in {"dark", "night", "karanlik"}:
        light = 0
    elif act in {"light", "aydinlik"}:
        light = 1
    elif act == "toggle":
        cur = _theme_get_light()
        if cur is None:
            return _fail("unsupported", "Tema okunamadi")
        light = 0 if cur else 1
    elif act == "get":
        cur = _theme_get_light()
        if cur is None:
            return _fail("unsupported", "Tema okunamadi")
        return {"ok": True, "theme": "light" if cur else "dark"}
    else:
        return _fail("invalid_action", f"Gecersiz tema eylemi: {action}")
    for name in ("AppsUseLightTheme", "SystemUsesLightTheme"):
        r = run_powershell(f"Set-ItemProperty -Path {_THEME_KEY} -Name {name} -Value {light}")
        if not r.get("ok"):
            return _fail(
                "unsupported",
                r.get("error") or r.get("stderr") or "Tema ayarlanamadi",
            )
    return {"ok": True, "theme": "light" if light else "dark"}


def _netsh(args: list[str]) -> dict:
    try:
        proc = run_hidden(["netsh", *args], capture_output=True, timeout=20)
    except Exception as e:
        return _fail("wifi_failed", str(e))
    enc = _console_encoding()
    stdout = (proc.stdout or b"").decode(enc, errors="replace")
    stderr = (proc.stderr or b"").decode(enc, errors="replace")
    if proc.returncode != 0:
        return _fail(
            "wifi_failed",
            (stderr or stdout or f"exit {proc.returncode}").strip()[:400],
        )
    return {"ok": True, "stdout": stdout, "exit_code": proc.returncode}


def _wifi_profiles(raw: str) -> list[str]:
    names: list[str] = []
    for line in (raw or "").splitlines():
        low = line.lower()
        if ":" not in line:
            continue
        if "profile" not in low and "profil" not in low:
            continue
        if "information" in low or "bilgi" in low:
            continue
        name = line.split(":", 1)[1].strip()
        if name:
            names.append(name)
    return names


def _admin_err(raw: str | None, fallback: str) -> str:
    text = (raw or "").strip() or fallback
    if "yonetici" in text.lower():
        return text
    return f"{text} (yonetici gerekebilir)"


def _wifi_radio_set(on: bool) -> dict:
    listed = wifi_status()
    if not listed.get("ok"):
        return listed
    adapters = list(listed.get("adapters") or [])
    if not adapters:
        return _fail("unsupported", "Wi-Fi baglantisi bulunamadi")
    cmdlet = "Enable-NetAdapter" if on else "Disable-NetAdapter"
    for row in adapters:
        name = _safe_adapter_name(str(row.get("name") or ""))
        if not name:
            continue
        r = run_powershell(f"{cmdlet} -Name '{name}' -Confirm:$false")
        if not r.get("ok"):
            return _fail(
                "unsupported",
                _admin_err(
                    r.get("error") or r.get("stderr"),
                    "Wi-Fi radyo ayarlanamadi",
                ),
            )
    return {"ok": True, "wifi": "on" if on else "off"}


def wifi_control(action: str, profile: str = "") -> dict:
    """disconnect / connect / on / off — netsh profil veya NetAdapter radyo."""
    act = (action or "disconnect").strip().lower()
    if act in {"kes", "disconnect"}:
        act = "disconnect"
    if act in {"kapat", "disable"}:
        act = "off"
    if act in {"baglan"}:
        act = "connect"
    if act in {"ac", "aç", "enable"}:
        act = "on"
    if act == "disconnect":
        r = _netsh(["wlan", "disconnect"])
        if not r.get("ok"):
            return r
        return {"ok": True, "wifi": "disconnect"}
    if act in {"on", "off"}:
        return _wifi_radio_set(act == "on")
    if act != "connect":
        return _fail("invalid_action", f"Gecersiz wifi eylemi: {action}")
    name = (profile or "").strip()
    if not name:
        listed = _netsh(["wlan", "show", "profiles"])
        if not listed.get("ok"):
            return listed
        names = _wifi_profiles(str(listed.get("stdout") or ""))
        if not names:
            return _fail("unsupported", "Kayitli Wi-Fi profili yok")
        name = names[0]
    r = _netsh(["wlan", "connect", f"name={name}"])
    if not r.get("ok"):
        return r
    return {"ok": True, "wifi": "connect", "profile": name}


def _safe_adapter_name(name: str) -> str | None:
    n = (name or "").strip()
    if not n or any(ch in n for ch in ";|&`$'\""):
        return None
    return n


def _bluetooth_adapters() -> dict:
    r = run_powershell(
        "Get-NetAdapter | Select-Object Name,Status,InterfaceDescription | ConvertTo-Json"
    )
    if not r.get("ok"):
        return r
    raw = (r.get("stdout") or "").strip()
    adapters: list[dict] = []
    if raw and raw not in {"null", "[]"}:
        try:
            data = json.loads(raw)
            rows = data if isinstance(data, list) else [data]
            for row in rows:
                if not isinstance(row, dict):
                    continue
                blob = f"{row.get('Name') or ''} {row.get('InterfaceDescription') or ''}"
                if "bluetooth" not in blob.lower() and "bluetooh" not in blob.lower():
                    continue
                adapters.append(
                    {
                        "name": row.get("Name") or "",
                        "status": row.get("Status") or "",
                        "description": str(row.get("InterfaceDescription") or ""),
                    }
                )
        except json.JSONDecodeError:
            return {"ok": True, "enabled": False, "adapters": [], "raw": raw[:500]}
    enabled = any(str(a.get("status") or "").lower() == "up" for a in adapters)
    return {"ok": True, "enabled": enabled, "adapters": adapters}


def bluetooth_control(action: str) -> dict:
    """on / off / toggle / get — Bluetooth ag baglantisi (NetAdapter)."""
    act = (action or "get").strip().lower()
    if act in {"status", "read", "durum"}:
        act = "get"
    if act in {"ac", "baglan", "connect", "enable"}:
        act = "on"
    if act in {"kapat", "kes", "disconnect", "disable"}:
        act = "off"
    listed = _bluetooth_adapters()
    if not listed.get("ok"):
        return listed
    adapters = list(listed.get("adapters") or [])
    if act == "get":
        return listed
    if not adapters:
        return _fail("unsupported", "Bluetooth baglantisi bulunamadi")
    if act == "toggle":
        act = "off" if listed.get("enabled") else "on"
    if act not in {"on", "off"}:
        return _fail("invalid_action", f"Gecersiz bluetooth eylemi: {action}")
    cmdlet = "Enable-NetAdapter" if act == "on" else "Disable-NetAdapter"
    for row in adapters:
        name = _safe_adapter_name(str(row.get("name") or ""))
        if not name:
            continue
        r = run_powershell(f"{cmdlet} -Name '{name}' -Confirm:$false")
        if not r.get("ok"):
            return _fail(
                "unsupported",
                _admin_err(
                    r.get("error") or r.get("stderr"),
                    "Bluetooth ayarlanamadi",
                ),
            )
    return {"ok": True, "bluetooth": act, "adapters": adapters}


_FOCUS_KEY = r"HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Notifications\Settings"
_FOCUS_NAME = "NOC_GLOBAL_SETTING_TOASTS_ENABLED"


def _focus_toasts_enabled() -> int | None:
    r = run_powershell(
        f"Get-ItemProperty -Path {_FOCUS_KEY} | Select-Object {_FOCUS_NAME} | ConvertTo-Json"
    )
    if not r.get("ok"):
        return None
    raw = (r.get("stdout") or "").strip()
    if not raw or raw in {"null", "[]"}:
        return 1
    try:
        data = json.loads(raw)
        row = data[0] if isinstance(data, list) else data
        if not isinstance(row, dict):
            return 1
        val = row.get(_FOCUS_NAME)
        if val is None:
            return 1
        return 1 if int(val) else 0
    except (json.JSONDecodeError, TypeError, ValueError):
        return None


def focus_control(action: str) -> dict:
    """on / off / toggle / get — bildirim toast kapat (rahatsiz etme)."""
    act = (action or "get").strip().lower()
    if act in {"status", "read", "durum"}:
        act = "get"
    if act in {"ac", "enable", "dnd"}:
        act = "on"
    if act in {"kapat", "disable"}:
        act = "off"
    if act == "get":
        toasts = _focus_toasts_enabled()
        if toasts is None:
            return _fail("unsupported", "Bildirim durumu okunamadi")
        return {"ok": True, "focus": "off" if toasts else "on"}
    if act == "toggle":
        toasts = _focus_toasts_enabled()
        if toasts is None:
            return _fail("unsupported", "Bildirim durumu okunamadi")
        act = "on" if toasts else "off"
    if act == "on":
        toasts = 0
    elif act == "off":
        toasts = 1
    else:
        return _fail("invalid_action", f"Gecersiz odak eylemi: {action}")
    r = run_powershell(f"Set-ItemProperty -Path {_FOCUS_KEY} -Name {_FOCUS_NAME} -Value {toasts}")
    if not r.get("ok"):
        return _fail(
            "unsupported",
            r.get("error") or r.get("stderr") or "Rahatsiz etme ayarlanamadi",
        )
    return {"ok": True, "focus": "on" if toasts == 0 else "off"}


_PRIVACY_STORES = {
    "camera": "webcam",
    "microphone": "microphone",
    "location": "location",
}
_CONSENT_ROOT = (
    r"HKCU:\Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore"
)


def _privacy_target(target: str) -> str | None:
    t = (target or "").strip().lower()
    aliases = {
        "kamera": "camera",
        "webcam": "camera",
        "cam": "camera",
        "mikrofon": "microphone",
        "mic": "microphone",
        "konum": "location",
        "gps": "location",
    }
    t = aliases.get(t, t)
    if t not in _PRIVACY_STORES:
        return None
    return t


def _privacy_paths(store: str) -> list[str]:
    root = f"{_CONSENT_ROOT}\\{store}"
    return [root, f"{root}\\NonPackaged"]


def _privacy_read(store: str) -> str | None:
    path = f"{_CONSENT_ROOT}\\{store}"
    r = run_powershell(f"Get-ItemProperty -Path '{path}' | Select-Object Value | ConvertTo-Json")
    if not r.get("ok"):
        return "Allow"
    raw = (r.get("stdout") or "").strip()
    if not raw or raw in {"null", "[]"}:
        return "Allow"
    try:
        data = json.loads(raw)
        row = data[0] if isinstance(data, list) else data
        if not isinstance(row, dict):
            return "Allow"
        val = row.get("Value")
        if val is None:
            return "Allow"
        s = str(val).strip().lower()
        if s in {"deny", "0"}:
            return "Deny"
        return "Allow"
    except (json.JSONDecodeError, TypeError, ValueError):
        return "Allow"


def _privacy_write(store: str, value: str) -> dict:
    for path in _privacy_paths(store):
        created = run_powershell(f"New-Item -Path '{path}' -Force")
        if not created.get("ok"):
            return created
        r = run_powershell(f"Set-ItemProperty -Path '{path}' -Name Value -Value '{value}'")
        if not r.get("ok"):
            return r
    return {"ok": True}


def privacy_control(target: str, action: str = "get") -> dict:
    """on / off / toggle / get — kamera, mikrofon, konum izni (ConsentStore)."""
    tgt = _privacy_target(target)
    if tgt is None:
        return _fail("invalid_action", f"Gecersiz gizlilik hedefi: {target}")
    store = _PRIVACY_STORES[tgt]
    act = (action or "get").strip().lower()
    if act in {"status", "read", "durum"}:
        act = "get"
    if act in {"ac", "enable", "allow", "izin"}:
        act = "on"
    if act in {"kapat", "disable", "deny", "kes"}:
        act = "off"
    if act == "get":
        cur = _privacy_read(store)
        if cur is None:
            return _fail("unsupported", "Gizlilik izni okunamadi")
        return {"ok": True, "privacy": "off" if cur == "Deny" else "on", "target": tgt}
    if act == "toggle":
        cur = _privacy_read(store)
        if cur is None:
            return _fail("unsupported", "Gizlilik izni okunamadi")
        act = "on" if cur == "Deny" else "off"
    if act == "on":
        value = "Allow"
    elif act == "off":
        value = "Deny"
    else:
        return _fail("invalid_action", f"Gecersiz gizlilik eylemi: {action}")
    r = _privacy_write(store, value)
    if not r.get("ok"):
        return _fail(
            "unsupported",
            r.get("error") or r.get("stderr") or "Gizlilik izni ayarlanamadi",
        )
    return {"ok": True, "privacy": act, "target": tgt}


def _powercfg(args: list[str]) -> dict:
    try:
        proc = run_hidden(["powercfg", *args], capture_output=True, timeout=20)
    except Exception as e:
        return _fail("powercfg_failed", str(e))
    enc = _console_encoding()
    stdout = (proc.stdout or b"").decode(enc, errors="replace")
    stderr = (proc.stderr or b"").decode(enc, errors="replace")
    if proc.returncode != 0:
        return _fail(
            "powercfg_failed",
            (stderr or stdout or f"exit {proc.returncode}").strip()[:400],
        )
    return {"ok": True, "stdout": stdout}


def _battery_saver_dc_index(raw: str) -> int | None:
    for line in (raw or "").splitlines():
        low = line.lower()
        if "dc" not in low:
            continue
        if "index" not in low and "dizin" not in low:
            continue
        m = re.search(r"0x([0-9a-f]+)", line, re.I)
        if m:
            return int(m.group(1), 16)
        m = re.search(r":\s*(\d+)\s*$", line)
        if m:
            return int(m.group(1))
    return None


def battery_saver_control(action: str) -> dict:
    """on / off / toggle / get — pil tasarrufu (powercfg, prizde degil)."""
    act = (action or "get").strip().lower()
    if act in {"status", "read", "durum"}:
        act = "get"
    if act in {"ac", "enable"}:
        act = "on"
    if act in {"kapat", "disable"}:
        act = "off"
    if act == "get":
        q = _powercfg(["/q", "SCHEME_CURRENT", "SUB_ENERGYSAVER", "ESBATTTHRESHOLD"])
        if not q.get("ok"):
            return _fail(
                "unsupported", q.get("error") or q.get("stderr") or "Pil tasarrufu okunamadi"
            )
        idx = _battery_saver_dc_index(str(q.get("stdout") or ""))
        if idx is None:
            return _fail("unsupported", "Pil tasarrufu okunamadi")
        return {"ok": True, "battery_saver": "on" if idx >= 100 else "off", "threshold": idx}
    if act == "toggle":
        q = _powercfg(["/q", "SCHEME_CURRENT", "SUB_ENERGYSAVER", "ESBATTTHRESHOLD"])
        if not q.get("ok"):
            return _fail(
                "unsupported", q.get("error") or q.get("stderr") or "Pil tasarrufu okunamadi"
            )
        idx = _battery_saver_dc_index(str(q.get("stdout") or ""))
        if idx is None:
            return _fail("unsupported", "Pil tasarrufu okunamadi")
        act = "off" if idx >= 100 else "on"
    if act == "on":
        threshold = 100
    elif act == "off":
        threshold = 0
    else:
        return _fail("invalid_action", f"Gecersiz pil tasarrufu eylemi: {action}")
    r = _powercfg(
        ["/setdcvalueindex", "SCHEME_CURRENT", "SUB_ENERGYSAVER", "ESBATTTHRESHOLD", str(threshold)]
    )
    if not r.get("ok"):
        return r
    active = _powercfg(["/setactive", "SCHEME_CURRENT"])
    if not active.get("ok"):
        return active
    return {"ok": True, "battery_saver": act, "threshold": threshold}


_CDP_KEY = r"HKCU:\Software\Microsoft\Windows\CurrentVersion\CDP"
_CDP_NAMES = ("CdpSessionUserAuthzPolicy", "NearShareChannelUserAuthZPolicy")


def _nearby_level() -> int | None:
    r = run_powershell(
        f"Get-ItemProperty -Path {_CDP_KEY} | "
        "Select-Object CdpSessionUserAuthzPolicy,NearShareChannelUserAuthZPolicy | ConvertTo-Json"
    )
    if not r.get("ok"):
        return 0
    raw = (r.get("stdout") or "").strip()
    if not raw or raw in {"null", "[]"}:
        return 0
    try:
        data = json.loads(raw)
        row = data[0] if isinstance(data, list) else data
        if not isinstance(row, dict):
            return 0
        vals = []
        for name in _CDP_NAMES:
            val = row.get(name)
            if val is not None:
                vals.append(int(val))
        if not vals:
            return 0
        return max(vals)
    except (json.JSONDecodeError, TypeError, ValueError):
        return 0


def nearby_share_control(action: str) -> dict:
    """on / off / toggle / get — yakindan paylas (HKCU)."""
    act = (action or "get").strip().lower()
    if act in {"status", "read", "durum"}:
        act = "get"
    if act in {"ac", "enable"}:
        act = "on"
    if act in {"kapat", "disable"}:
        act = "off"
    if act == "get":
        level = _nearby_level()
        if level is None:
            return _fail("unsupported", "Yakin paylasim okunamadi")
        return {"ok": True, "nearby_share": "on" if level else "off"}
    if act == "toggle":
        level = _nearby_level()
        if level is None:
            return _fail("unsupported", "Yakin paylasim okunamadi")
        act = "off" if level else "on"
    if act == "on":
        value = 1
    elif act == "off":
        value = 0
    else:
        return _fail("invalid_action", f"Gecersiz yakin paylasim eylemi: {action}")
    created = run_powershell(f"New-Item -Path '{_CDP_KEY}' -Force")
    if not created.get("ok"):
        return _fail(
            "unsupported",
            created.get("error") or created.get("stderr") or "Yakin paylasim ayarlanamadi",
        )
    for name in _CDP_NAMES:
        r = run_powershell(f"Set-ItemProperty -Path '{_CDP_KEY}' -Name {name} -Value {value}")
        if not r.get("ok"):
            return _fail(
                "unsupported",
                r.get("error") or r.get("stderr") or "Yakin paylasim ayarlanamadi",
            )
    return {"ok": True, "nearby_share": act}


_AIR_PATH = r"HKLM:\SYSTEM\CurrentControlSet\Control\RadioManagement\SystemRadioState"


def airplane_control(action: str) -> dict:
    """on / off / toggle / get — ucak modu (HKLM, yonetici gerekebilir)."""
    act = (action or "get").strip().lower()
    if act in {"status", "read", "durum"}:
        act = "get"
    if act in {"ac", "enable"}:
        act = "on"
    if act in {"kapat", "disable"}:
        act = "off"
    if act == "get":
        r = run_powershell(
            f"Get-ItemProperty -Path '{_AIR_PATH}' | Select-Object '(default)' | ConvertTo-Json"
        )
        if not r.get("ok"):
            return _fail(
                "unsupported",
                _admin_err(
                    r.get("error") or r.get("stderr"),
                    "Ucak modu okunamadi",
                ),
            )
        raw = (r.get("stdout") or "").strip()
        on = False
        if raw and raw not in {"null", "[]"}:
            try:
                data = json.loads(raw)
                row = data[0] if isinstance(data, list) else data
                if isinstance(row, dict):
                    val = row.get("(default)")
                    if val is None:
                        val = next(iter(row.values()), 0)
                    on = bool(int(val or 0))
            except (json.JSONDecodeError, TypeError, ValueError):
                on = False
        return {"ok": True, "airplane": "on" if on else "off"}
    if act == "toggle":
        cur = airplane_control("get")
        if not cur.get("ok"):
            return cur
        act = "off" if cur.get("airplane") == "on" else "on"
    if act == "on":
        value = 1
    elif act == "off":
        value = 0
    else:
        return _fail("invalid_action", f"Gecersiz ucak modu eylemi: {action}")
    r = run_powershell(f"Set-ItemProperty -Path '{_AIR_PATH}' -Name '(default)' -Value {value}")
    if not r.get("ok"):
        return _fail(
            "unsupported",
            _admin_err(
                r.get("error") or r.get("stderr"),
                "Ucak modu yazilamadi",
            ),
        )
    return {"ok": True, "airplane": act}


_ADV_KEY = r"HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced"
_CLIP_KEY = r"HKCU:\Software\Microsoft\Windows\CurrentVersion\Clipboard"
# on_value / off_value: user-facing "on" = feature visible/enabled
_EXPLORER_TOGGLES = {
    "hidden": (_ADV_KEY, "Hidden", 1, 2),
    "extensions": (_ADV_KEY, "HideFileExt", 0, 1),
    "desktop": (_ADV_KEY, "HideIcons", 0, 1),
    "clipboard": (_CLIP_KEY, "EnableClipboardHistory", 1, 0),
    "compact": (_ADV_KEY, "UseCompactMode", 1, 0),
    "checkbox": (_ADV_KEY, "AutoCheckSelect", 1, 0),
    "launch": (_ADV_KEY, "LaunchTo", 1, 2),
    "superhidden": (_ADV_KEY, "ShowSuperHidden", 1, 0),
    "menus": (_ADV_KEY, "AlwaysShowMenus", 1, 0),
    "row": (_ADV_KEY, "FullRowSelect", 1, 0),
    "tips": (_ADV_KEY, "ShowInfoTip", 1, 0),
    "separate": (_ADV_KEY, "SeparateProcess", 1, 0),
    "compcolor": (_ADV_KEY, "ShowCompColor", 1, 0),
    "navexpand": (_ADV_KEY, "NavPaneExpandToCurrentFolder", 1, 0),
    "allfolders": (_ADV_KEY, "NavPaneShowAllFolders", 1, 0),
    "emptydrives": (_ADV_KEY, "HideDrivesWithNoMedia", 0, 1),
    "iconshadow": (_ADV_KEY, "ListviewShadow", 1, 0),
    "sharewizard": (_ADV_KEY, "SharingWizardOn", 1, 0),
    "alphasel": (_ADV_KEY, "ListviewAlphaSelect", 1, 0),
    "thumbs": (_ADV_KEY, "IconsOnly", 0, 1),
    "overlay": (_ADV_KEY, "ShowTypeOverlay", 1, 0),
    "persist": (_ADV_KEY, "PersistBrowsers", 1, 0),
}
_CONFIRM_KEY = (
    r"HKCU:\Software\Microsoft\Windows\CurrentVersion\Policies\Explorer"
)
_EXPL_ROOT = r"HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer"
_EXPLORER_OTHER = {
    "confirm": (_CONFIRM_KEY, "ConfirmFileDelete", "Silme onayi yazilamadi"),
    "recent": (_EXPL_ROOT, "ShowRecent", "Son dosyalar yazilamadi"),
    "frequent": (_EXPL_ROOT, "ShowFrequent", "Sik kullanilanlar yazilamadi"),
}
_PREVIEW_KEY = (
    r"HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Modules"
    r"\GlobalSettings\DetailsContainer"
)


def _explorer_refresh() -> None:
    try:
        import ctypes

        shell32 = getattr(getattr(ctypes, "windll", None), "shell32", None)
        if shell32 is None:
            return
        shell32.SHChangeNotify(0x08000000, 0x1000, None, None)
    except Exception:
        return


def _explorer_target(target: str) -> str | None:
    t = (target or "").strip().lower()
    aliases = {
        "gizli": "hidden",
        "hiddenfiles": "hidden",
        "uzanti": "extensions",
        "extension": "extensions",
        "simge": "desktop",
        "icons": "desktop",
        "pano": "clipboard",
        "win+v": "clipboard",
        "kompakt": "compact",
        "compact": "compact",
        "onizleme": "preview",
        "önizleme": "preview",
        "preview": "preview",
        "checkbox": "checkbox",
        "onay": "checkbox",
        "isaret": "checkbox",
        "launch": "launch",
        "bupc": "launch",
        "thispc": "launch",
        "superhidden": "superhidden",
        "sistem": "superhidden",
        "korumali": "superhidden",
        "protected": "superhidden",
        "menus": "menus",
        "gezginmenu": "menus",
        "row": "row",
        "satir": "row",
        "fullrow": "row",
        "tips": "tips",
        "ipucu": "tips",
        "infotip": "tips",
        "confirm": "confirm",
        "silmeonay": "confirm",
        "separate": "separate",
        "ayrisurec": "separate",
        "compcolor": "compcolor",
        "sikistirilmis": "compcolor",
        "recent": "recent",
        "sondosya": "recent",
        "frequent": "frequent",
        "sikkullan": "frequent",
        "navexpand": "navexpand",
        "agac": "navexpand",
        "allfolders": "allfolders",
        "tumklasor": "allfolders",
        "emptydrives": "emptydrives",
        "bossurucu": "emptydrives",
        "iconshadow": "iconshadow",
        "simgegolge": "iconshadow",
        "sharewizard": "sharewizard",
        "paylasimsihir": "sharewizard",
        "alphasel": "alphasel",
        "yarisaydam": "alphasel",
        "thumbs": "thumbs",
        "kucukresim": "thumbs",
        "overlay": "overlay",
        "kisayoloku": "overlay",
        "persist": "persist",
        "gezginacilista": "persist",
    }
    t = aliases.get(t, t)
    if t not in _EXPLORER_TOGGLES and t != "preview" and t not in _EXPLORER_OTHER:
        return None
    return t


def _reg_dword(path: str, name: str) -> int | None:
    r = run_powershell(
        f"Get-ItemProperty -Path '{path}' | Select-Object -Property '{name}' | ConvertTo-Json"
    )
    if not r.get("ok"):
        return None
    raw = (r.get("stdout") or "").strip()
    if not raw or raw in {"null", "[]"}:
        return None
    try:
        data = json.loads(raw)
        row = data[0] if isinstance(data, list) else data
        if not isinstance(row, dict):
            return None
        val = row.get(name)
        if val is None:
            return None
        return int(val)
    except (json.JSONDecodeError, TypeError, ValueError):
        return None


def _reg_set_dword(path: str, name: str, value: int) -> dict:
    created = run_powershell(f"New-Item -Path '{path}' -Force")
    if not created.get("ok"):
        return created
    return run_powershell(
        f"Set-ItemProperty -Path '{path}' -Name '{name}' -Value {int(value)}"
    )


def _preview_pane_get() -> bool | None:
    r = run_powershell(
        f"$b = (Get-ItemProperty -Path '{_PREVIEW_KEY}' -ErrorAction SilentlyContinue)"
        ".DetailsContainer; if ($null -eq $b) { '0' } "
        "elseif ($b -is [byte[]] -and $b.Length -ge 5) { [int]$b[4] } else { '0' }"
    )
    if not r.get("ok"):
        return None
    raw = (r.get("stdout") or "").strip()
    try:
        return int(raw) == 1
    except ValueError:
        return False


def _preview_pane_set(on: bool) -> str | None:
    blob = (
        "0x02,0x00,0x00,0x00,0x01,0x00,0x00,0x00"
        if on
        else "0x02,0x00,0x00,0x00,0x00,0x00,0x00,0x00"
    )
    created = run_powershell(f"New-Item -Path '{_PREVIEW_KEY}' -Force")
    if not created.get("ok"):
        return created.get("error") or created.get("stderr") or "Onizleme yazilamadi"
    r = run_powershell(
        f"Set-ItemProperty -Path '{_PREVIEW_KEY}' -Name DetailsContainer "
        f"-Type Binary -Value ([byte[]]({blob}))"
    )
    if not r.get("ok"):
        return r.get("error") or r.get("stderr") or "Onizleme yazilamadi"
    return None


def explorer_control(target: str, action: str = "get") -> dict:
    """on / off / toggle / get — gizli, uzanti, simge, pano, kompakt, onay, bu pc."""
    tgt = _explorer_target(target)
    if tgt is None:
        return _fail("invalid_action", f"Gecersiz gezgin hedefi: {target}")
    act = (action or "get").strip().lower()
    if act in {"status", "read", "durum"}:
        act = "get"
    if act in {"ac", "enable", "goster", "show"}:
        act = "on"
    if act in {"kapat", "disable", "gizle", "hide"}:
        act = "off"
    if tgt == "preview":
        if act == "get":
            cur = _preview_pane_get()
            if cur is None:
                return _fail("unsupported", "Onizleme okunamadi")
            return {"ok": True, "explorer": "on" if cur else "off", "target": tgt}
        if act == "toggle":
            cur = _preview_pane_get()
            if cur is None:
                return _fail("unsupported", "Onizleme okunamadi")
            act = "off" if cur else "on"
        if act not in {"on", "off"}:
            return _fail("invalid_action", f"Gecersiz gezgin eylemi: {action}")
        err = _preview_pane_set(act == "on")
        if err:
            return _fail("unsupported", err)
        _explorer_refresh()
        return {"ok": True, "explorer": act, "target": tgt}
    other = _EXPLORER_OTHER.get(tgt)
    if other is not None:
        path, name, err = other
        raw = _reg_dword(path, name)
        shown = raw == 1
        if act == "get":
            return {"ok": True, "explorer": "on" if shown else "off", "target": tgt}
        if act == "toggle":
            act = "off" if shown else "on"
        if act not in {"on", "off"}:
            return _fail("invalid_action", f"Gecersiz gezgin eylemi: {action}")
        r = _reg_set_dword(path, name, 1 if act == "on" else 0)
        if not r.get("ok"):
            return _fail(
                "unsupported",
                r.get("error") or r.get("stderr") or err,
            )
        _explorer_refresh()
        return {"ok": True, "explorer": act, "target": tgt}
    path, name, on_val, off_val = _EXPLORER_TOGGLES[tgt]
    raw = _reg_dword(path, name)
    shown = raw == on_val if raw is not None else False
    if act == "get":
        return {"ok": True, "explorer": "on" if shown else "off", "target": tgt}
    if act == "toggle":
        act = "off" if shown else "on"
    if act == "on":
        value = on_val
    elif act == "off":
        value = off_val
    else:
        return _fail("invalid_action", f"Gecersiz gezgin eylemi: {action}")
    created = run_powershell(f"New-Item -Path '{path}' -Force")
    if not created.get("ok"):
        return _fail(
            "unsupported",
            created.get("error") or created.get("stderr") or "Gezgin ayari yazilamadi",
        )
    r = run_powershell(f"Set-ItemProperty -Path '{path}' -Name {name} -Value {value}")
    if not r.get("ok"):
        return _fail(
            "unsupported",
            r.get("error") or r.get("stderr") or "Gezgin ayari yazilamadi",
        )
    _explorer_refresh()
    return {"ok": True, "explorer": act, "target": tgt}


SPI_GETHIGHCONTRAST = 66
SPI_SETHIGHCONTRAST = 67
SPI_GETSTICKYKEYS = 58
SPI_SETSTICKYKEYS = 59
SPI_GETFILTERKEYS = 50
SPI_SETFILTERKEYS = 51
SPI_GETTOGGLEKEYS = 52
SPI_SETTOGGLEKEYS = 53
SPI_GETMOUSEKEYS = 54
SPI_SETMOUSEKEYS = 55
SPI_GETMOUSE = 3
SPI_SETMOUSE = 4
SPI_GETMOUSETRAILS = 94
SPI_SETMOUSETRAILS = 93
SPI_GETMOUSEVANISH = 0x1020
SPI_SETMOUSEVANISH = 0x1021
SPI_GETMOUSECLICKLOCK = 0x101E
SPI_SETMOUSECLICKLOCK = 0x101F
SPI_MOUSEBUTTONSWAP = 0x0021
SM_SWAPBUTTON = 23
SPI_GETMOUSESONAR = 0x101C
SPI_SETMOUSESONAR = 0x101D
SPI_GETSCREENSAVEACTIVE = 16
SPI_SETSCREENSAVEACTIVE = 17
SPI_GETKEYBOARDCUES = 0x100A
SPI_SETKEYBOARDCUES = 0x100B
SPI_GETBEEP = 1
SPI_SETBEEP = 2
SPI_GETFONTSMOOTHING = 74
SPI_SETFONTSMOOTHING = 75
SPI_SETFONTSMOOTHINGTYPE = 0x200B
FE_FONTSMOOTHINGCLEARTYPE = 2
SPI_GETACTIVEWINDOWTRACKING = 0x1000
SPI_SETACTIVEWINDOWTRACKING = 0x1001
SPI_GETDROPSHADOW = 0x1024
SPI_SETDROPSHADOW = 0x1025
SPI_GETHOTTRACKING = 0x100E
SPI_SETHOTTRACKING = 0x100F
SPI_GETCURSORSHADOW = 0x101A
SPI_SETCURSORSHADOW = 0x101B
SPI_GETMENUANIMATION = 0x1002
SPI_SETMENUANIMATION = 0x1003
SPI_GETCOMBOBOXANIMATION = 0x1004
SPI_SETCOMBOBOXANIMATION = 0x1005
SPI_GETLISTBOXSMOOTHSCROLLING = 0x1006
SPI_SETLISTBOXSMOOTHSCROLLING = 0x1007
SPI_GETSELECTIONFADE = 0x1014
SPI_SETSELECTIONFADE = 0x1015
SPI_GETTOOLTIPANIMATION = 0x1016
SPI_SETTOOLTIPANIMATION = 0x1017
SPI_GETMENUFADE = 0x1012
SPI_SETMENUFADE = 0x1013
SPI_GETTOOLTIPFADE = 0x1018
SPI_SETTOOLTIPFADE = 0x1019
SPI_GETFLATMENU = 0x1022
SPI_SETFLATMENU = 0x1023
SPI_GETSCREENSAVESECURE = 0x0076
SPI_SETSCREENSAVESECURE = 0x0077
SPI_GETSHOWSOUNDS = 56
SPI_SETSHOWSOUNDS = 57
SPI_GETCLIENTAREAANIMATION = 0x1042
SPI_SETCLIENTAREAANIMATION = 0x1043
SPIF_UPDATEINIFILE = 0x01
SPIF_SENDCHANGE = 0x02
HCF_HIGHCONTRASTON = 0x00000001
SKF_STICKYKEYSON = 0x00000001
FKF_FILTERKEYSON = 0x00000001
TKF_TOGGLEKEYSON = 0x00000001
MKF_MOUSEKEYSON = 0x00000001
_A11Y_PROCS = {
    "narrator": ("Narrator", "narrator.exe"),
    "magnifier": ("Magnify", "magnify.exe"),
}


def _contrast_get() -> bool | None:
    try:
        import ctypes
        from ctypes import wintypes

        class HIGHCONTRASTW(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.UINT),
                ("dwFlags", wintypes.DWORD),
                ("lpszDefaultScheme", wintypes.LPWSTR),
            ]

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return None
        hc = HIGHCONTRASTW()
        hc.cbSize = ctypes.sizeof(hc)
        if not user32.SystemParametersInfoW(SPI_GETHIGHCONTRAST, hc.cbSize, ctypes.byref(hc), 0):
            return None
        return bool(hc.dwFlags & HCF_HIGHCONTRASTON)
    except Exception:
        return None


def _contrast_set(on: bool) -> str | None:
    try:
        import ctypes
        from ctypes import wintypes

        class HIGHCONTRASTW(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.UINT),
                ("dwFlags", wintypes.DWORD),
                ("lpszDefaultScheme", wintypes.LPWSTR),
            ]

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return "Yuksek kontrast yalnizca Windows"
        hc = HIGHCONTRASTW()
        hc.cbSize = ctypes.sizeof(hc)
        user32.SystemParametersInfoW(SPI_GETHIGHCONTRAST, hc.cbSize, ctypes.byref(hc), 0)
        if on:
            hc.dwFlags |= HCF_HIGHCONTRASTON
        else:
            hc.dwFlags &= ~HCF_HIGHCONTRASTON
        if not user32.SystemParametersInfoW(
            SPI_SETHIGHCONTRAST,
            hc.cbSize,
            ctypes.byref(hc),
            SPIF_UPDATEINIFILE | SPIF_SENDCHANGE,
        ):
            return "Yuksek kontrast ayarlanamadi"
        return None
    except Exception as e:
        return str(e)


def _sticky_get() -> bool | None:
    try:
        import ctypes
        from ctypes import wintypes

        class STICKYKEYS(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.UINT),
                ("dwFlags", wintypes.DWORD),
            ]

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return None
        sk = STICKYKEYS()
        sk.cbSize = ctypes.sizeof(sk)
        if not user32.SystemParametersInfoW(SPI_GETSTICKYKEYS, sk.cbSize, ctypes.byref(sk), 0):
            return None
        return bool(sk.dwFlags & SKF_STICKYKEYSON)
    except Exception:
        return None


def _sticky_set(on: bool) -> str | None:
    try:
        import ctypes
        from ctypes import wintypes

        class STICKYKEYS(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.UINT),
                ("dwFlags", wintypes.DWORD),
            ]

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return "Yapiskan tuslar yalnizca Windows"
        sk = STICKYKEYS()
        sk.cbSize = ctypes.sizeof(sk)
        user32.SystemParametersInfoW(SPI_GETSTICKYKEYS, sk.cbSize, ctypes.byref(sk), 0)
        if on:
            sk.dwFlags |= SKF_STICKYKEYSON
        else:
            sk.dwFlags &= ~SKF_STICKYKEYSON
        if not user32.SystemParametersInfoW(
            SPI_SETSTICKYKEYS,
            sk.cbSize,
            ctypes.byref(sk),
            SPIF_UPDATEINIFILE | SPIF_SENDCHANGE,
        ):
            return "Yapiskan tuslar ayarlanamadi"
        return None
    except Exception as e:
        return str(e)


def _filter_get() -> bool | None:
    try:
        import ctypes
        from ctypes import wintypes

        class FILTERKEYS(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.UINT),
                ("dwFlags", wintypes.DWORD),
                ("iWaitMSec", wintypes.DWORD),
                ("iDelayMSec", wintypes.DWORD),
                ("iRepeatMSec", wintypes.DWORD),
                ("iBounceMSec", wintypes.DWORD),
            ]

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return None
        fk = FILTERKEYS()
        fk.cbSize = ctypes.sizeof(fk)
        if not user32.SystemParametersInfoW(
            SPI_GETFILTERKEYS, fk.cbSize, ctypes.byref(fk), 0
        ):
            return None
        return bool(fk.dwFlags & FKF_FILTERKEYSON)
    except Exception:
        return None


def _filter_set(on: bool) -> str | None:
    try:
        import ctypes
        from ctypes import wintypes

        class FILTERKEYS(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.UINT),
                ("dwFlags", wintypes.DWORD),
                ("iWaitMSec", wintypes.DWORD),
                ("iDelayMSec", wintypes.DWORD),
                ("iRepeatMSec", wintypes.DWORD),
                ("iBounceMSec", wintypes.DWORD),
            ]

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return "Suzme tuslari yalnizca Windows"
        fk = FILTERKEYS()
        fk.cbSize = ctypes.sizeof(fk)
        user32.SystemParametersInfoW(SPI_GETFILTERKEYS, fk.cbSize, ctypes.byref(fk), 0)
        if on:
            fk.dwFlags |= FKF_FILTERKEYSON
        else:
            fk.dwFlags &= ~FKF_FILTERKEYSON
        if not user32.SystemParametersInfoW(
            SPI_SETFILTERKEYS,
            fk.cbSize,
            ctypes.byref(fk),
            SPIF_UPDATEINIFILE | SPIF_SENDCHANGE,
        ):
            return "Suzme tuslari ayarlanamadi"
        return None
    except Exception as e:
        return str(e)


def _togglekeys_get() -> bool | None:
    try:
        import ctypes
        from ctypes import wintypes

        class TOGGLEKEYS(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.UINT),
                ("dwFlags", wintypes.DWORD),
            ]

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return None
        tk = TOGGLEKEYS()
        tk.cbSize = ctypes.sizeof(tk)
        if not user32.SystemParametersInfoW(
            SPI_GETTOGGLEKEYS, tk.cbSize, ctypes.byref(tk), 0
        ):
            return None
        return bool(tk.dwFlags & TKF_TOGGLEKEYSON)
    except Exception:
        return None


def _togglekeys_set(on: bool) -> str | None:
    try:
        import ctypes
        from ctypes import wintypes

        class TOGGLEKEYS(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.UINT),
                ("dwFlags", wintypes.DWORD),
            ]

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return "Degistirme tuslari yalnizca Windows"
        tk = TOGGLEKEYS()
        tk.cbSize = ctypes.sizeof(tk)
        user32.SystemParametersInfoW(
            SPI_GETTOGGLEKEYS, tk.cbSize, ctypes.byref(tk), 0
        )
        if on:
            tk.dwFlags |= TKF_TOGGLEKEYSON
        else:
            tk.dwFlags &= ~TKF_TOGGLEKEYSON
        if not user32.SystemParametersInfoW(
            SPI_SETTOGGLEKEYS,
            tk.cbSize,
            ctypes.byref(tk),
            SPIF_UPDATEINIFILE | SPIF_SENDCHANGE,
        ):
            return "Degistirme tuslari ayarlanamadi"
        return None
    except Exception as e:
        return str(e)


def _mousekeys_get() -> bool | None:
    try:
        import ctypes
        from ctypes import wintypes

        class MOUSEKEYS(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.UINT),
                ("dwFlags", wintypes.DWORD),
                ("iMaxSpeed", wintypes.DWORD),
                ("iTimeToMaxSpeed", wintypes.DWORD),
                ("iCtrlSpeed", wintypes.DWORD),
                ("dwReserved1", wintypes.DWORD),
                ("dwReserved2", wintypes.DWORD),
            ]

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return None
        mk = MOUSEKEYS()
        mk.cbSize = ctypes.sizeof(mk)
        if not user32.SystemParametersInfoW(
            SPI_GETMOUSEKEYS, mk.cbSize, ctypes.byref(mk), 0
        ):
            return None
        return bool(mk.dwFlags & MKF_MOUSEKEYSON)
    except Exception:
        return None


def _mousekeys_set(on: bool) -> str | None:
    try:
        import ctypes
        from ctypes import wintypes

        class MOUSEKEYS(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.UINT),
                ("dwFlags", wintypes.DWORD),
                ("iMaxSpeed", wintypes.DWORD),
                ("iTimeToMaxSpeed", wintypes.DWORD),
                ("iCtrlSpeed", wintypes.DWORD),
                ("dwReserved1", wintypes.DWORD),
                ("dwReserved2", wintypes.DWORD),
            ]

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return "Fare tuslari yalnizca Windows"
        mk = MOUSEKEYS()
        mk.cbSize = ctypes.sizeof(mk)
        user32.SystemParametersInfoW(SPI_GETMOUSEKEYS, mk.cbSize, ctypes.byref(mk), 0)
        if on:
            mk.dwFlags |= MKF_MOUSEKEYSON
            if mk.iMaxSpeed == 0:
                mk.iMaxSpeed = 200
                mk.iTimeToMaxSpeed = 3000
        else:
            mk.dwFlags &= ~MKF_MOUSEKEYSON
        if not user32.SystemParametersInfoW(
            SPI_SETMOUSEKEYS,
            mk.cbSize,
            ctypes.byref(mk),
            SPIF_UPDATEINIFILE | SPIF_SENDCHANGE,
        ):
            return "Fare tuslari ayarlanamadi"
        return None
    except Exception as e:
        return str(e)


def _a11y_proc_running(name: str) -> bool | None:
    r = run_powershell(
        f"Get-Process -Name {name} -ErrorAction SilentlyContinue | "
        "Select-Object Id | ConvertTo-Json"
    )
    if not r.get("ok"):
        return False
    raw = (r.get("stdout") or "").strip()
    return bool(raw and raw not in {"null", "[]"})


_NUMLOCK_KEY = r"HKCU:\Control Panel\Keyboard"


def _numlock_get() -> bool | None:
    raw = _reg_dword(_NUMLOCK_KEY, "InitialKeyboardIndicators")
    if raw is None:
        return False
    return bool(raw & 2)


def _numlock_set(on: bool) -> str | None:
    created = run_powershell(f"New-Item -Path '{_NUMLOCK_KEY}' -Force")
    if not created.get("ok"):
        return created.get("error") or created.get("stderr") or "NumLock yazilamadi"
    val = "2" if on else "0"
    r = run_powershell(
        f"Set-ItemProperty -Path '{_NUMLOCK_KEY}' -Name InitialKeyboardIndicators "
        f"-Type String -Value '{val}'"
    )
    if not r.get("ok"):
        return r.get("error") or r.get("stderr") or "NumLock yazilamadi"
    return None


_INPUT_KEY = r"HKCU:\Software\Microsoft\Input\Settings"
_TABLET_TIP_KEY = r"HKCU:\Software\Microsoft\Tablet Tip\1.7"


def _dword_flag_get(path: str, name: str) -> bool | None:
    raw = _reg_dword(path, name)
    if raw is None:
        return False
    return bool(raw)


def _dword_flag_set(path: str, name: str, on: bool, err: str) -> str | None:
    r = _reg_set_dword(path, name, 1 if on else 0)
    if not r.get("ok"):
        return r.get("error") or r.get("stderr") or err
    return None


def _showsounds_get() -> bool | None:
    return _spi_flag_get(SPI_GETSHOWSOUNDS)


def _showsounds_set(on: bool) -> str | None:
    return _spi_flag_set(SPI_SETSHOWSOUNDS, on, "Gorsel ses yazilamadi")


def _autocorrect_get() -> bool | None:
    return _dword_flag_get(_INPUT_KEY, "EnableHwkbAutocorrection2")


def _autocorrect_set(on: bool) -> str | None:
    return _dword_flag_set(
        _INPUT_KEY, "EnableHwkbAutocorrection2", on, "Otomatik duzeltme yazilamadi"
    )


def _predict_get() -> bool | None:
    return _dword_flag_get(_INPUT_KEY, "EnableHwkbTextPrediction")


def _predict_set(on: bool) -> str | None:
    return _dword_flag_set(
        _INPUT_KEY, "EnableHwkbTextPrediction", on, "Yazi onerileri yazilamadi"
    )


def _dblspace_get() -> bool | None:
    return _dword_flag_get(_TABLET_TIP_KEY, "EnableDoubleTapSpace")


def _dblspace_set(on: bool) -> str | None:
    return _dword_flag_set(
        _TABLET_TIP_KEY, "EnableDoubleTapSpace", on, "Cift bosluk nokta yazilamadi"
    )


def accessibility_control(target: str, action: str = "get") -> dict:
    """on / off / toggle / get — anlatici, kontrast, yapiskan, suzme, degistir, fare tus."""
    tgt = (target or "").strip().lower()
    aliases = {
        "anlatici": "narrator",
        "kontrast": "contrast",
        "yapiskan": "sticky",
        "buyutec": "magnifier",
        "magnify": "magnifier",
        "renk": "colorfilter",
        "invert": "colorfilter",
        "filtre": "filter",
        "suzme": "filter",
        "degistir": "togglekeys",
        "togglekeys": "togglekeys",
        "mousekeys": "mousekeys",
        "faretus": "mousekeys",
        "numlock": "numlock",
        "num-lock": "numlock",
        "showsounds": "showsounds",
        "gorselses": "showsounds",
        "autocorrect": "autocorrect",
        "otoduzelt": "autocorrect",
        "predict": "predict",
        "yazioneri": "predict",
        "dblspace": "dblspace",
        "ciftbosluk": "dblspace",
    }
    tgt = aliases.get(tgt, tgt)
    act = (action or "get").strip().lower()
    if act in {"status", "read", "durum"}:
        act = "get"
    if act in {"ac", "enable"}:
        act = "on"
    if act in {"kapat", "disable", "durdur"}:
        act = "off"
    if tgt in _A11Y_PROCS:
        proc_name, exe = _A11Y_PROCS[tgt]
        running = _a11y_proc_running(proc_name)
        if running is None:
            return _fail("unsupported", "Surec durumu okunamadi")
        if act == "get":
            return {"ok": True, "accessibility": "on" if running else "off", "target": tgt}
        if act == "toggle":
            act = "off" if running else "on"
        if act == "on":
            try:
                popen_hidden([exe])
            except Exception as e:
                return _fail("unsupported", str(e))
            return {"ok": True, "accessibility": "on", "target": tgt}
        if act == "off":
            r = run_powershell(
                f"Stop-Process -Name {proc_name} -Force -ErrorAction SilentlyContinue"
            )
            if not r.get("ok"):
                return _fail(
                    "unsupported",
                    r.get("error") or r.get("stderr") or "Surec durdurulamadi",
                )
            return {"ok": True, "accessibility": "off", "target": tgt}
        return _fail("invalid_action", f"Gecersiz erisilebilirlik eylemi: {action}")
    if tgt == "contrast":
        getter, setter = _contrast_get, _contrast_set
        label = "Yuksek kontrast"
    elif tgt == "sticky":
        getter, setter = _sticky_get, _sticky_set
        label = "Yapiskan tuslar"
    elif tgt == "filter":
        getter, setter = _filter_get, _filter_set
        label = "Suzme tuslari"
    elif tgt == "togglekeys":
        getter, setter = _togglekeys_get, _togglekeys_set
        label = "Degistirme tuslari"
    elif tgt == "mousekeys":
        getter, setter = _mousekeys_get, _mousekeys_set
        label = "Fare tuslari"
    elif tgt == "colorfilter":
        getter, setter = _colorfilter_get, _colorfilter_set
        label = "Renk filtresi"
    elif tgt == "numlock":
        getter, setter = _numlock_get, _numlock_set
        label = "NumLock acilista"
    elif tgt == "showsounds":
        getter, setter = _showsounds_get, _showsounds_set
        label = "Gorsel ses"
    elif tgt == "autocorrect":
        getter, setter = _autocorrect_get, _autocorrect_set
        label = "Otomatik duzeltme"
    elif tgt == "predict":
        getter, setter = _predict_get, _predict_set
        label = "Yazi onerileri"
    elif tgt == "dblspace":
        getter, setter = _dblspace_get, _dblspace_set
        label = "Cift bosluk nokta"
    else:
        return _fail("invalid_action", f"Gecersiz erisilebilirlik hedefi: {target}")
    if act == "get":
        cur = getter()
        if cur is None:
            return _fail("unsupported", f"{label} okunamadi")
        return {"ok": True, "accessibility": "on" if cur else "off", "target": tgt}
    if act == "toggle":
        cur = getter()
        if cur is None:
            return _fail("unsupported", f"{label} okunamadi")
        act = "off" if cur else "on"
    if act not in {"on", "off"}:
        return _fail("invalid_action", f"Gecersiz erisilebilirlik eylemi: {action}")
    err = setter(act == "on")
    if err:
        return _fail("unsupported", err)
    return {"ok": True, "accessibility": act, "target": tgt}


_COLOR_KEY = r"HKCU:\Software\Microsoft\ColorFiltering"
ABM_GETSTATE = 4
ABM_SETSTATE = 10
ABS_AUTOHIDE = 0x00000001
ABS_ALWAYSONTOP = 0x00000002
_TOUCHKB_KEY = r"HKCU:\Software\Microsoft\TabletTip\1.7"
_PEN_KEY = r"HKCU:\Software\Microsoft\Windows\CurrentVersion\PenWorkspace"
_TASKBAR_TOGGLES = {
    "widgets": ("TaskbarDa", 1, 0),
    "search": ("SearchboxTaskbarMode", 2, 0),
    "taskview": ("ShowTaskViewButton", 1, 0),
    "endtask": ("TaskbarDeveloperSettings", 1, 0),
    "copilot": ("ShowCopilotButton", 1, 0),
    "chat": ("TaskbarMn", 1, 0),
    "tbanim": ("TaskbarAnimations", 1, 0),
}
_TASKBAR_EXTRA = {
    "touchkb": (
        _TOUCHKB_KEY,
        "TipbandDesiredVisibility",
        "Dokunmatik klavye yazilamadi",
    ),
    "pen": (
        _PEN_KEY,
        "PenWorkspaceButtonDesiredVisibility",
        "Kalem dugmesi yazilamadi",
    ),
}


def _colorfilter_get() -> bool | None:
    val = _reg_dword(_COLOR_KEY, "Active")
    if val is None:
        return False
    return bool(val)


def _colorfilter_apply(on: bool) -> str | None:
    try:
        import ctypes

        mag = ctypes.WinDLL("Magnification")
        mag.MagInitialize.restype = ctypes.c_bool
        mag.MagUninitialize.restype = ctypes.c_bool

        class MAGCOLOREFFECT(ctypes.Structure):
            _fields_ = [("transform", ctypes.c_float * 25)]

        mag.MagSetFullscreenColorEffect.argtypes = [ctypes.POINTER(MAGCOLOREFFECT)]
        mag.MagSetFullscreenColorEffect.restype = ctypes.c_bool
        mag.MagInitialize()
        effect = MAGCOLOREFFECT()
        if on:
            vals = (
                -1.0,
                0.0,
                0.0,
                0.0,
                0.0,
                0.0,
                -1.0,
                0.0,
                0.0,
                0.0,
                0.0,
                0.0,
                -1.0,
                0.0,
                0.0,
                0.0,
                0.0,
                0.0,
                1.0,
                0.0,
                1.0,
                1.0,
                1.0,
                0.0,
                1.0,
            )
        else:
            vals = (
                1.0,
                0.0,
                0.0,
                0.0,
                0.0,
                0.0,
                1.0,
                0.0,
                0.0,
                0.0,
                0.0,
                0.0,
                1.0,
                0.0,
                0.0,
                0.0,
                0.0,
                0.0,
                1.0,
                0.0,
                0.0,
                0.0,
                0.0,
                0.0,
                1.0,
            )
        effect.transform[:] = vals
        ok = bool(mag.MagSetFullscreenColorEffect(ctypes.byref(effect)))
        if not on:
            mag.MagUninitialize()
        if not ok:
            return "Renk filtresi ekrana uygulanamadi"
        return None
    except Exception as e:
        return str(e)


def _colorfilter_set(on: bool) -> str | None:
    created = run_powershell(f"New-Item -Path '{_COLOR_KEY}' -Force")
    if not created.get("ok"):
        return created.get("error") or created.get("stderr") or "Renk filtresi yazilamadi"
    value = 1 if on else 0
    for name, val in (("HotkeyEnabled", 1), ("FilterType", 1), ("Active", value)):
        r = run_powershell(f"Set-ItemProperty -Path '{_COLOR_KEY}' -Name {name} -Value {val}")
        if not r.get("ok"):
            return r.get("error") or r.get("stderr") or "Renk filtresi yazilamadi"
    return _colorfilter_apply(on)


_STUCK_SUBKEY = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StuckRects3"


def _appbar_pair():
    import ctypes
    from ctypes import wintypes

    class APPBARDATA(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("hWnd", wintypes.HWND),
            ("uCallbackMessage", wintypes.UINT),
            ("uEdge", wintypes.UINT),
            ("rc", wintypes.RECT),
            ("lParam", wintypes.LPARAM),
        ]

    shell32 = getattr(getattr(ctypes, "windll", None), "shell32", None)
    return ctypes, APPBARDATA, shell32


def _appbar_autohide_get() -> bool | None:
    try:
        ctypes, APPBARDATA, shell32 = _appbar_pair()
        if shell32 is None:
            return None
        shell32.SHAppBarMessage.restype = ctypes.c_size_t
        abd = APPBARDATA()
        abd.cbSize = ctypes.sizeof(abd)
        state = int(shell32.SHAppBarMessage(ABM_GETSTATE, ctypes.byref(abd)))
        return bool(state & ABS_AUTOHIDE)
    except Exception:
        return None


def _appbar_autohide_set(on: bool) -> str | None:
    try:
        ctypes, APPBARDATA, shell32 = _appbar_pair()
        if shell32 is None:
            return "Gorev cubugu yalnizca Windows"
        shell32.SHAppBarMessage.restype = ctypes.c_size_t
        abd = APPBARDATA()
        abd.cbSize = ctypes.sizeof(abd)
        state = int(shell32.SHAppBarMessage(ABM_GETSTATE, ctypes.byref(abd)))
        if on:
            abd.lParam = state | ABS_AUTOHIDE
        else:
            abd.lParam = (state & ~ABS_AUTOHIDE) | ABS_ALWAYSONTOP
        shell32.SHAppBarMessage(ABM_SETSTATE, ctypes.byref(abd))
        return None
    except Exception as e:
        return str(e)


def _stuckrects_autohide_get() -> bool | None:
    try:
        import winreg

        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, _STUCK_SUBKEY)
        try:
            raw, _typ = winreg.QueryValueEx(key, "Settings")
        finally:
            key.Close()
        data = bytes(raw)
        if len(data) <= 8:
            return None
        return bool(data[8] & 0x01)
    except OSError:
        return None


def _stuckrects_autohide_set(on: bool) -> str | None:
    try:
        import winreg

        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            _STUCK_SUBKEY,
            0,
            winreg.KEY_READ | winreg.KEY_WRITE,
        )
        try:
            raw, typ = winreg.QueryValueEx(key, "Settings")
            data = bytearray(raw)
            if len(data) <= 8:
                return "Gorev cubugu kaydi kisa"
            if on:
                data[8] |= 0x01
            else:
                data[8] = (data[8] & ~0x01) | 0x02
            winreg.SetValueEx(key, "Settings", 0, typ, bytes(data))
        finally:
            key.Close()
        return None
    except OSError as e:
        return str(e)


def _taskbar_tray_refresh() -> None:
    try:
        import ctypes

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is not None:
            hwnd = user32.FindWindowW("Shell_TrayWnd", None)
            if hwnd:
                user32.SendNotifyMessageW(hwnd, 0x001A, 0, 0)
        _explorer_refresh()
    except Exception:
        return


def _taskbar_autohide_get() -> bool | None:
    appbar = _appbar_autohide_get()
    if appbar:
        return True
    stuck = _stuckrects_autohide_get()
    if stuck is not None:
        return stuck
    return appbar


def _taskbar_autohide_set(on: bool) -> str | None:
    err = _appbar_autohide_set(on)
    cur = _appbar_autohide_get()
    if cur is not None and cur == on:
        return None
    stuck_err = _stuckrects_autohide_set(on)
    _taskbar_tray_refresh()
    if stuck_err and err:
        return err
    return None


def taskbar_control(target: str, action: str = "get") -> dict:
    """on / off / toggle / get — gizle, widget, arama, birlestir, hizala, bitir."""
    tgt = (target or "").strip().lower()
    aliases = {
        "gizle": "autohide",
        "hide": "autohide",
        "widget": "widgets",
        "arama": "search",
        "searchbox": "search",
        "taskview": "taskview",
        "combine": "combine",
        "birlestir": "combine",
        "align": "align",
        "hizala": "align",
        "endtask": "endtask",
        "sonlandir": "endtask",
        "copilot": "copilot",
        "copilotbtn": "copilot",
        "touchkb": "touchkb",
        "touchkeyboard": "touchkb",
        "pen": "pen",
        "kalem": "pen",
        "chat": "chat",
        "sohbet": "chat",
        "tbanim": "tbanim",
        "taskbaranim": "tbanim",
    }
    tgt = aliases.get(tgt, tgt)
    act = (action or "get").strip().lower()
    if act in {"status", "read", "durum"}:
        act = "get"
    if act in {"ac", "enable", "goster", "göster"}:
        act = "on"
    if act in {"kapat", "disable", "gizle", "hide"}:
        act = "off"
    if tgt == "autohide":
        if act == "get":
            cur = _taskbar_autohide_get()
            if cur is None:
                return _fail("unsupported", "Gorev cubugu okunamadi")
            return {"ok": True, "taskbar": "on" if cur else "off", "target": tgt}
        if act == "toggle":
            cur = _taskbar_autohide_get()
            if cur is None:
                return _fail("unsupported", "Gorev cubugu okunamadi")
            act = "off" if cur else "on"
        if act not in {"on", "off"}:
            return _fail("invalid_action", f"Gecersiz gorev cubugu eylemi: {action}")
        err = _taskbar_autohide_set(act == "on")
        if err:
            return _fail("unsupported", err)
        return {"ok": True, "taskbar": act, "target": tgt}
    if tgt == "combine":
        raw = _reg_dword(_ADV_KEY, "TaskbarGlomLevel")
        on = raw != 2
        if act == "get":
            return {"ok": True, "taskbar": "on" if on else "off", "target": tgt}
        if act == "toggle":
            act = "off" if on else "on"
        if act not in {"on", "off"}:
            return _fail("invalid_action", f"Gecersiz gorev cubugu eylemi: {action}")
        if act == "on":
            r1 = _reg_set_dword(_ADV_KEY, "TaskbarGlomming", 1)
            r2 = _reg_set_dword(_ADV_KEY, "TaskbarGlomLevel", 0)
        else:
            r1 = _reg_set_dword(_ADV_KEY, "TaskbarGlomLevel", 2)
            r2 = _reg_set_dword(_ADV_KEY, "TaskbarGlomming", 0)
        if not r1.get("ok"):
            return _fail(
                "unsupported",
                r1.get("error") or r1.get("stderr") or "Birlestirme yazilamadi",
            )
        if not r2.get("ok"):
            return _fail(
                "unsupported",
                r2.get("error") or r2.get("stderr") or "Birlestirme yazilamadi",
            )
        _explorer_refresh()
        return {"ok": True, "taskbar": act, "target": tgt}
    if tgt == "align":
        if act in {"sola", "sol", "left", "off"}:
            act = "left"
        elif act in {"orta", "ortala", "center", "on"}:
            act = "center"
        raw = _reg_dword(_ADV_KEY, "TaskbarAl")
        aligned = "left" if raw == 0 else "center"
        if act == "get":
            return {"ok": True, "taskbar": aligned, "target": tgt}
        if act == "toggle":
            act = "left" if aligned == "center" else "center"
        if act not in {"left", "center"}:
            return _fail("invalid_action", f"Gecersiz gorev cubugu eylemi: {action}")
        r = _reg_set_dword(_ADV_KEY, "TaskbarAl", 1 if act == "center" else 0)
        if not r.get("ok"):
            return _fail(
                "unsupported",
                r.get("error") or r.get("stderr") or "Hizalama yazilamadi",
            )
        _explorer_refresh()
        return {"ok": True, "taskbar": act, "target": tgt}
    extra = _TASKBAR_EXTRA.get(tgt)
    if extra is not None:
        path, name, err = extra
        raw = _reg_dword(path, name)
        shown = raw == 1
        if act == "get":
            return {"ok": True, "taskbar": "on" if shown else "off", "target": tgt}
        if act == "toggle":
            act = "off" if shown else "on"
        if act not in {"on", "off"}:
            return _fail("invalid_action", f"Gecersiz gorev cubugu eylemi: {action}")
        r = _reg_set_dword(path, name, 1 if act == "on" else 0)
        if not r.get("ok"):
            return _fail(
                "unsupported",
                r.get("error") or r.get("stderr") or err,
            )
        _taskbar_tray_refresh()
        return {"ok": True, "taskbar": act, "target": tgt}
    spec = _TASKBAR_TOGGLES.get(tgt)
    if spec is None:
        return _fail("invalid_action", f"Gecersiz gorev cubugu hedefi: {target}")
    name, on_val, off_val = spec
    raw = _reg_dword(_ADV_KEY, name)
    shown = raw == on_val if raw is not None else False
    if act == "get":
        return {"ok": True, "taskbar": "on" if shown else "off", "target": tgt}
    if act == "toggle":
        act = "off" if shown else "on"
    if act == "on":
        value = on_val
    elif act == "off":
        value = off_val
    else:
        return _fail("invalid_action", f"Gecersiz gorev cubugu eylemi: {action}")
    created = run_powershell(f"New-Item -Path '{_ADV_KEY}' -Force")
    if not created.get("ok"):
        return _fail(
            "unsupported",
            created.get("error") or created.get("stderr") or "Gorev cubugu yazilamadi",
        )
    r = run_powershell(f"Set-ItemProperty -Path '{_ADV_KEY}' -Name {name} -Value {value}")
    if not r.get("ok"):
        return _fail(
            "unsupported",
            r.get("error") or r.get("stderr") or "Gorev cubugu yazilamadi",
        )
    _explorer_refresh()
    return {"ok": True, "taskbar": act, "target": tgt}


_DISPLAY_FLAGS = {
    "internal": "/internal",
    "clone": "/clone",
    "extend": "/extend",
    "external": "/external",
}
_PLAYBACK_RENDER = r"SOFTWARE\Microsoft\Windows\CurrentVersion\MMDevices\Audio\Render"
_SPEAKER_HINTS = ("speaker", "hoparlor", "hoparlör", "speakers", "realtek")
_HEADPHONE_HINTS = ("headphone", "headset", "kulaklik", "kulaklık", "earphone")


def display_control(mode: str) -> dict:
    """internal / clone / extend / external — DisplaySwitch.exe."""
    raw = (mode or "").strip().lower()
    aliases = {
        "pc": "internal",
        "yalniz": "internal",
        "yalnız": "internal",
        "kopyala": "clone",
        "duplicate": "clone",
        "genislet": "extend",
        "genişlet": "extend",
        "ikinci": "external",
        "projektor": "external",
        "projektör": "external",
    }
    tgt = aliases.get(raw, raw)
    flag = _DISPLAY_FLAGS.get(tgt)
    if flag is None:
        return _fail("invalid_action", f"Gecersiz ekran duzeni: {mode}")
    try:
        popen_hidden(["DisplaySwitch.exe", flag])
        return {"ok": True, "display": tgt}
    except Exception as e:
        return _fail("unsupported", str(e))


def _playback_devices() -> list[dict]:
    import winreg

    out: list[dict] = []
    try:
        root = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _PLAYBACK_RENDER)
    except OSError:
        return out
    i = 0
    while True:
        try:
            sub = winreg.EnumKey(root, i)
        except OSError:
            break
        i += 1
        try:
            k = winreg.OpenKey(root, sub)
            try:
                state, _ = winreg.QueryValueEx(k, "DeviceState")
            except OSError:
                state = 0
            name = ""
            try:
                props = winreg.OpenKey(k, "Properties")
                try:
                    for prop in (
                        "{a45c254e-df1c-4efd-8020-67d146a850e0},14",
                        "{b3f8fa53-0004-438e-9003-51a46e139bfc},6",
                        "{a45c254e-df1c-4efd-8020-67d146a850e0},2",
                    ):
                        try:
                            val, _typ = winreg.QueryValueEx(props, prop)
                        except OSError:
                            continue
                        if isinstance(val, str) and val.strip():
                            name = val.strip()
                            break
                finally:
                    props.Close()
            except OSError:
                name = ""
            k.Close()
        except OSError:
            continue
        if int(state or 0) != 1 or not name:
            continue
        out.append({"id": f"{{0.0.0.00000000}}.{{{sub.strip('{}')}}}", "name": name})
    try:
        root.Close()
    except OSError:
        pass
    return out


def _playback_kind(name: str) -> str:
    low = name.lower()
    if any(h in low for h in _HEADPHONE_HINTS):
        return "headphone"
    if any(h in low for h in _SPEAKER_HINTS):
        return "speaker"
    return "other"


def _playback_set(device_id: str) -> str | None:
    import ctypes

    try:
        ole32 = getattr(getattr(ctypes, "windll", None), "ole32", None)
        if ole32 is None:
            return "Ses cikisi yalnizca Windows"
        clsid = _guid(0x870AF99C, 0x171D, 0x4F9E, (0xAF, 0x0D, 0xE6, 0x3D, 0xF4, 0x0C, 0x2B, 0xC9))
        iid = _guid(0xF8679F50, 0x850A, 0x41CF, (0x9C, 0x72, 0x43, 0x0F, 0x29, 0x02, 0x90, 0xC8))
        ole32.CoInitialize(None)
        cfg = ctypes.c_void_p()
        hr = ole32.CoCreateInstance(
            ctypes.byref(clsid),
            None,
            1,
            ctypes.byref(iid),
            ctypes.byref(cfg),
        )
        if hr < 0 or not cfg:
            return "Ses cikisi ayarlanamadi"
        set_def = _com_method(cfg, 13, ctypes.HRESULT, ctypes.c_wchar_p, ctypes.c_int)
        # eConsole=0, eMultimedia=1, eCommunications=2
        for role in (0, 1, 2):
            hr = set_def(cfg, device_id, role)
            if hr < 0:
                _com_method(cfg, 2, ctypes.c_ulong)(cfg)
                return "Varsayilan oynatma yazilamadi"
        _com_method(cfg, 2, ctypes.c_ulong)(cfg)
        return None
    except Exception as e:
        return str(e)


def playback_control(target: str = "get") -> dict:
    """speaker / headphone / get — varsayilan oynatma aygiti."""
    tgt = (target or "get").strip().lower()
    aliases = {
        "hoparlor": "speaker",
        "hoparlör": "speaker",
        "kulaklik": "headphone",
        "kulaklık": "headphone",
        "durum": "get",
        "status": "get",
    }
    tgt = aliases.get(tgt, tgt)
    devices = _playback_devices()
    if tgt == "get":
        return {"ok": True, "playback": "get", "devices": devices}
    if tgt not in {"speaker", "headphone"}:
        return _fail("invalid_action", f"Gecersiz ses cikisi: {target}")
    chosen = next((d for d in devices if _playback_kind(d["name"]) == tgt), None)
    if chosen is None:
        return _fail("unsupported", f"Uygun {tgt} aygiti yok")
    err = _playback_set(str(chosen["id"]))
    if err:
        return _fail("unsupported", err)
    return {"ok": True, "playback": tgt, "device": chosen["name"]}


def _radio_act(action: str) -> str:
    act = (action or "get").strip().lower()
    if act in {"status", "read", "durum"}:
        return "get"
    if act in {"ac", "aç", "enable"}:
        return "on"
    if act in {"kapat", "disable"}:
        return "off"
    return act


def _touchpad_rows() -> dict:
    r = run_powershell(
        "Get-PnpDevice | Where-Object FriendlyName -Match "
        "'touch pad|Touchpad|dokunmatik' | "
        "Select-Object InstanceId,Status,FriendlyName | ConvertTo-Json"
    )
    if not r.get("ok"):
        return r
    raw = (r.get("stdout") or "").strip()
    rows: list[dict] = []
    if raw and raw not in {"null", "[]"}:
        try:
            data = json.loads(raw)
            items = data if isinstance(data, list) else [data]
            for row in items:
                if isinstance(row, dict):
                    rows.append(row)
        except json.JSONDecodeError:
            return _fail("unsupported", "Dokunmatik pad okunamadi")
    return {"ok": True, "rows": rows}


def touchpad_control(action: str = "get") -> dict:
    """on / off / toggle / get — HID dokunmatik pad (yonetici gerekebilir)."""
    act = _radio_act(action)
    listed = _touchpad_rows()
    if not listed.get("ok"):
        return listed
    rows = list(listed.get("rows") or [])
    enabled = any(str(r.get("Status") or "").lower() == "ok" for r in rows)
    if act == "get":
        if not rows:
            return _fail("unsupported", "Dokunmatik pad bulunamadi")
        return {"ok": True, "touchpad": "on" if enabled else "off"}
    if not rows:
        return _fail("unsupported", "Dokunmatik pad bulunamadi")
    if act == "toggle":
        act = "off" if enabled else "on"
    if act not in {"on", "off"}:
        return _fail("invalid_action", f"Gecersiz dokunmatik eylemi: {action}")
    cmdlet = "Enable-PnpDevice" if act == "on" else "Disable-PnpDevice"
    for row in rows:
        iid = _safe_adapter_name(str(row.get("InstanceId") or ""))
        if not iid:
            continue
        r = run_powershell(f"{cmdlet} -InstanceId '{iid}' -Confirm:$false")
        if not r.get("ok"):
            return _fail(
                "unsupported",
                _admin_err(r.get("error") or r.get("stderr"), "Dokunmatik pad ayarlanamadi"),
            )
    return {"ok": True, "touchpad": act}


_HOTSPOT_KEY = r"HKLM:\SYSTEM\CurrentControlSet\Services\icssvc\Settings"


def hotspot_control(action: str = "get") -> dict:
    """on / off / toggle / get — mobil hotspot (HKLM, yonetici gerekebilir)."""
    act = _radio_act(action)
    cur = _reg_dword(_HOTSPOT_KEY, "EnabledTethering")
    on = bool(cur)
    if act == "get":
        return {"ok": True, "hotspot": "on" if on else "off"}
    if act == "toggle":
        act = "off" if on else "on"
    if act not in {"on", "off"}:
        return _fail("invalid_action", f"Gecersiz hotspot eylemi: {action}")
    created = run_powershell(f"New-Item -Path '{_HOTSPOT_KEY}' -Force")
    if not created.get("ok"):
        return _fail(
            "unsupported",
            _admin_err(created.get("error") or created.get("stderr"), "Hotspot yazilamadi"),
        )
    value = 1 if act == "on" else 0
    r = run_powershell(
        f"Set-ItemProperty -Path '{_HOTSPOT_KEY}' -Name EnabledTethering -Value {value}"
    )
    if not r.get("ok"):
        return _fail(
            "unsupported",
            _admin_err(r.get("error") or r.get("stderr"), "Hotspot yazilamadi"),
        )
    if act == "on":
        run_powershell("Start-Service icssvc")
    return {"ok": True, "hotspot": act}


_PLAN_GUIDS = {
    "balanced": "SCHEME_BALANCED",
    "saver": "SCHEME_MIN",
    "high": "SCHEME_MAX",
}


def powerplan_control(plan: str = "get") -> dict:
    """balanced / saver / high / get — powercfg aktif sema."""
    raw = (plan or "get").strip().lower()
    aliases = {
        "dengeli": "balanced",
        "tasarruf": "saver",
        "yuksek": "high",
        "performans": "high",
        "durum": "get",
        "status": "get",
    }
    tgt = aliases.get(raw, raw)
    if tgt == "get":
        q = _powercfg(["/getactivescheme"])
        if not q.get("ok"):
            return q
        text = str(q.get("stdout") or "")
        low = text.lower()
        if "scheme_min" in low or "power saver" in low or "guc tasarrufu" in low:
            name = "saver"
        elif "scheme_max" in low or "high performance" in low or "yuksek" in low:
            name = "high"
        else:
            name = "balanced"
        return {"ok": True, "powerplan": name}
    guid = _PLAN_GUIDS.get(tgt)
    if guid is None:
        return _fail("invalid_action", f"Gecersiz guc plani: {plan}")
    r = _powercfg(["/setactive", guid])
    if not r.get("ok"):
        return r
    return {"ok": True, "powerplan": tgt}


def _animation_get() -> bool | None:
    try:
        import ctypes

        class ANIMATIONINFO(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.c_uint), ("iMinAnimate", ctypes.c_int)]

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return None
        info = ANIMATIONINFO()
        info.cbSize = ctypes.sizeof(info)
        if not user32.SystemParametersInfoW(0x0048, info.cbSize, ctypes.byref(info), 0):
            return None
        return bool(info.iMinAnimate)
    except Exception:
        return None


def _animation_set(on: bool) -> str | None:
    try:
        import ctypes

        class ANIMATIONINFO(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.c_uint), ("iMinAnimate", ctypes.c_int)]

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return "Animasyon yalnizca Windows"
        info = ANIMATIONINFO()
        info.cbSize = ctypes.sizeof(info)
        info.iMinAnimate = 1 if on else 0
        if not user32.SystemParametersInfoW(0x0049, info.cbSize, ctypes.byref(info), 0x03):
            return "Animasyon yazilamadi"
        return None
    except Exception as e:
        return str(e)


def _spi_flag_get(code: int) -> bool | None:
    try:
        import ctypes

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return None
        val = ctypes.c_int(0)
        if not user32.SystemParametersInfoW(code, 0, ctypes.byref(val), 0):
            return None
        return bool(val.value)
    except Exception:
        return None


def _spi_flag_set(code: int, on: bool, err: str) -> str | None:
    try:
        import ctypes

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return err
        if not user32.SystemParametersInfoW(
            code,
            1 if on else 0,
            0,
            SPIF_UPDATEINIFILE | SPIF_SENDCHANGE,
        ):
            return err
        return None
    except Exception as e:
        return str(e)


def _screensaver_get() -> bool | None:
    return _spi_flag_get(SPI_GETSCREENSAVEACTIVE)


def _screensaver_set(on: bool) -> str | None:
    return _spi_flag_set(SPI_SETSCREENSAVEACTIVE, on, "Ekran koruyucu yazilamadi")


def _cues_get() -> bool | None:
    return _spi_flag_get(SPI_GETKEYBOARDCUES)


def _cues_set(on: bool) -> str | None:
    return _spi_flag_set(SPI_SETKEYBOARDCUES, on, "Erisim alt cizgileri yazilamadi")


def _sonar_get() -> bool | None:
    return _spi_flag_get(SPI_GETMOUSESONAR)


def _sonar_set(on: bool) -> str | None:
    return _spi_flag_set(SPI_SETMOUSESONAR, on, "Fare sonari yazilamadi")


def _beep_get() -> bool | None:
    return _spi_flag_get(SPI_GETBEEP)


def _beep_set(on: bool) -> str | None:
    return _spi_flag_set(SPI_SETBEEP, on, "Sistem bip yazilamadi")


def _cleartype_get() -> bool | None:
    return _spi_flag_get(SPI_GETFONTSMOOTHING)


def _cleartype_set(on: bool) -> str | None:
    err = _spi_flag_set(SPI_SETFONTSMOOTHING, on, "ClearType yazilamadi")
    if err or not on:
        return err
    try:
        import ctypes

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return None
        kind = ctypes.c_uint(FE_FONTSMOOTHINGCLEARTYPE)
        user32.SystemParametersInfoW(
            SPI_SETFONTSMOOTHINGTYPE,
            0,
            ctypes.byref(kind),
            SPIF_UPDATEINIFILE | SPIF_SENDCHANGE,
        )
    except Exception:
        return None
    return None


def _hover_get() -> bool | None:
    return _spi_flag_get(SPI_GETACTIVEWINDOWTRACKING)


def _hover_set(on: bool) -> str | None:
    return _spi_flag_set(
        SPI_SETACTIVEWINDOWTRACKING, on, "Fare ile odak yazilamadi"
    )


def _shadow_get() -> bool | None:
    return _spi_flag_get(SPI_GETDROPSHADOW)


def _shadow_set(on: bool) -> str | None:
    return _spi_flag_set(SPI_SETDROPSHADOW, on, "Pencere golgesi yazilamadi")


def _hottrack_get() -> bool | None:
    return _spi_flag_get(SPI_GETHOTTRACKING)


def _hottrack_set(on: bool) -> str | None:
    return _spi_flag_set(SPI_SETHOTTRACKING, on, "Gezgin vurgu yazilamadi")


def _cursorshadow_get() -> bool | None:
    return _spi_flag_get(SPI_GETCURSORSHADOW)


def _cursorshadow_set(on: bool) -> str | None:
    return _spi_flag_set(SPI_SETCURSORSHADOW, on, "Imlec golgesi yazilamadi")


def _menuanim_get() -> bool | None:
    return _spi_flag_get(SPI_GETMENUANIMATION)


def _menuanim_set(on: bool) -> str | None:
    return _spi_flag_set(SPI_SETMENUANIMATION, on, "Menu animasyonu yazilamadi")


def _comboanim_get() -> bool | None:
    return _spi_flag_get(SPI_GETCOMBOBOXANIMATION)


def _comboanim_set(on: bool) -> str | None:
    return _spi_flag_set(SPI_SETCOMBOBOXANIMATION, on, "Combo animasyonu yazilamadi")


def _tooltipanim_get() -> bool | None:
    return _spi_flag_get(SPI_GETTOOLTIPANIMATION)


def _tooltipanim_set(on: bool) -> str | None:
    return _spi_flag_set(SPI_SETTOOLTIPANIMATION, on, "Ipucu animasyonu yazilamadi")


def _selfade_get() -> bool | None:
    return _spi_flag_get(SPI_GETSELECTIONFADE)


def _selfade_set(on: bool) -> str | None:
    return _spi_flag_set(SPI_SETSELECTIONFADE, on, "Secim solmasi yazilamadi")


def _smoothscroll_get() -> bool | None:
    return _spi_flag_get(SPI_GETLISTBOXSMOOTHSCROLLING)


def _smoothscroll_set(on: bool) -> str | None:
    return _spi_flag_set(
        SPI_SETLISTBOXSMOOTHSCROLLING, on, "Yumusak kaydirma yazilamadi"
    )


def _tooltipfade_get() -> bool | None:
    return _spi_flag_get(SPI_GETTOOLTIPFADE)


def _tooltipfade_set(on: bool) -> str | None:
    return _spi_flag_set(SPI_SETTOOLTIPFADE, on, "Ipucu soldurma yazilamadi")


def _menufade_get() -> bool | None:
    return _spi_flag_get(SPI_GETMENUFADE)


def _menufade_set(on: bool) -> str | None:
    return _spi_flag_set(SPI_SETMENUFADE, on, "Menu soldurma yazilamadi")


def _flatmenu_get() -> bool | None:
    return _spi_flag_get(SPI_GETFLATMENU)


def _flatmenu_set(on: bool) -> str | None:
    return _spi_flag_set(SPI_SETFLATMENU, on, "Duz menuler yazilamadi")


def _sssecure_get() -> bool | None:
    return _spi_flag_get(SPI_GETSCREENSAVESECURE)


def _sssecure_set(on: bool) -> str | None:
    return _spi_flag_set(
        SPI_SETSCREENSAVESECURE, on, "Ekran koruyucu kilidi yazilamadi"
    )


def _clientanim_get() -> bool | None:
    return _spi_flag_get(SPI_GETCLIENTAREAANIMATION)


def _clientanim_set(on: bool) -> str | None:
    return _spi_flag_set(
        SPI_SETCLIENTAREAANIMATION, on, "Pencere ici animasyon yazilamadi"
    )


_A11Y_PANEL = r"HKCU:\Control Panel\Accessibility"
_DWM_KEY = r"HKCU:\Software\Microsoft\Windows\DWM"
_APPEAR_REG = {
    "scrollbar": (_A11Y_PANEL, "DynamicScrollbars", 0, 1, False),
    "shake": (_ADV_KEY, "DisallowShaking", 0, 1, True),
    "peek": (_ADV_KEY, "EnableAeroPeek", 1, 0, True),
    "accent": (_DWM_KEY, "ColorPrevalence", 1, 0, False),
    "drag": (r"HKCU:\Control Panel\Desktop", "DragFullWindows", 1, 0, True),
}


def appearance_control(target: str, action: str = "get") -> dict:
    """transparency / animation / scrollbar / shake / peek / accent / drag."""
    tgt = (target or "").strip().lower()
    if tgt in {"seffaflik", "şeffaflık", "seffaf"}:
        tgt = "transparency"
    if tgt in {"animasyon", "animasyonlar"}:
        tgt = "animation"
    if tgt in {"kaydirma", "scrollbar", "scrollbars"}:
        tgt = "scrollbar"
    if tgt in {"sallama", "shake", "aero"}:
        tgt = "shake"
    if tgt in {"peek", "aeropeek"}:
        tgt = "peek"
    if tgt in {"baslik", "title", "accent"}:
        tgt = "accent"
    if tgt in {"surukle", "drag", "icerik"}:
        tgt = "drag"
    if tgt in {"koruyucu", "screensaver", "saver"}:
        tgt = "screensaver"
    if tgt in {"cues", "altcizgi", "ipuclari"}:
        tgt = "cues"
    if tgt in {"beep", "bip"}:
        tgt = "beep"
    if tgt in {"cleartype", "yumusatma", "font"}:
        tgt = "cleartype"
    if tgt in {"shadow", "golge"}:
        tgt = "shadow"
    if tgt in {"hottrack", "vurgu"}:
        tgt = "hottrack"
    if tgt in {"menuanim", "menuanimation"}:
        tgt = "menuanim"
    if tgt in {"comboanim", "comboanimation", "aciliranim"}:
        tgt = "comboanim"
    if tgt in {"tooltipanim", "ipucuanim"}:
        tgt = "tooltipanim"
    if tgt in {"selfade", "secimsol"}:
        tgt = "selfade"
    if tgt in {"smoothscroll", "yumusakkaydir"}:
        tgt = "smoothscroll"
    if tgt in {"tooltipfade", "ipucusol"}:
        tgt = "tooltipfade"
    if tgt in {"menufade", "menusol"}:
        tgt = "menufade"
    if tgt in {"flatmenu", "duzmenu"}:
        tgt = "flatmenu"
    if tgt in {"sssecure", "saverlock", "koruyucukilit"}:
        tgt = "sssecure"
    if tgt in {"clientanim", "pencereici"}:
        tgt = "clientanim"
    act = _radio_act(action)
    if tgt == "transparency":
        cur = _reg_dword(_THEME_KEY, "EnableTransparency")
        on = bool(cur) if cur is not None else True
        if act == "get":
            return {"ok": True, "appearance": "on" if on else "off", "target": tgt}
        if act == "toggle":
            act = "off" if on else "on"
        if act not in {"on", "off"}:
            return _fail("invalid_action", f"Gecersiz gorunum eylemi: {action}")
        created = run_powershell(f"New-Item -Path '{_THEME_KEY}' -Force")
        if not created.get("ok"):
            return _fail(
                "unsupported",
                created.get("error") or created.get("stderr") or "Seffaflik yazilamadi",
            )
        value = 1 if act == "on" else 0
        r = run_powershell(
            f"Set-ItemProperty -Path '{_THEME_KEY}' -Name EnableTransparency -Value {value}"
        )
        if not r.get("ok"):
            return _fail(
                "unsupported",
                r.get("error") or r.get("stderr") or "Seffaflik yazilamadi",
            )
        return {"ok": True, "appearance": act, "target": tgt}
    spec = _APPEAR_REG.get(tgt)
    if spec is not None:
        path, name, on_val, off_val, missing_on = spec
        raw = _reg_dword(path, name)
        shown = missing_on if raw is None else raw == on_val
        if act == "get":
            return {"ok": True, "appearance": "on" if shown else "off", "target": tgt}
        if act == "toggle":
            act = "off" if shown else "on"
        if act not in {"on", "off"}:
            return _fail("invalid_action", f"Gecersiz gorunum eylemi: {action}")
        value = on_val if act == "on" else off_val
        r = _reg_set_dword(path, name, value)
        if not r.get("ok"):
            return _fail(
                "unsupported",
                r.get("error") or r.get("stderr") or "Gorunum yazilamadi",
            )
        _explorer_refresh()
        return {"ok": True, "appearance": act, "target": tgt}
    spi_tgts = {
        "animation": (_animation_get, _animation_set, "Animasyon"),
        "screensaver": (_screensaver_get, _screensaver_set, "Ekran koruyucu"),
        "cues": (_cues_get, _cues_set, "Erisim alt cizgileri"),
        "beep": (_beep_get, _beep_set, "Sistem bip"),
        "cleartype": (_cleartype_get, _cleartype_set, "ClearType"),
        "shadow": (_shadow_get, _shadow_set, "Pencere golgesi"),
        "hottrack": (_hottrack_get, _hottrack_set, "Gezgin vurgu"),
        "menuanim": (_menuanim_get, _menuanim_set, "Menu animasyonu"),
        "comboanim": (_comboanim_get, _comboanim_set, "Combo animasyonu"),
        "tooltipanim": (_tooltipanim_get, _tooltipanim_set, "Ipucu animasyonu"),
        "selfade": (_selfade_get, _selfade_set, "Secim solmasi"),
        "smoothscroll": (_smoothscroll_get, _smoothscroll_set, "Yumusak kaydirma"),
        "tooltipfade": (_tooltipfade_get, _tooltipfade_set, "Ipucu soldurma"),
        "menufade": (_menufade_get, _menufade_set, "Menu soldurma"),
        "flatmenu": (_flatmenu_get, _flatmenu_set, "Duz menuler"),
        "sssecure": (_sssecure_get, _sssecure_set, "Ekran koruyucu kilidi"),
        "clientanim": (_clientanim_get, _clientanim_set, "Pencere ici animasyon"),
    }
    pair = spi_tgts.get(tgt)
    if pair is None:
        return _fail("invalid_action", f"Gecersiz gorunum hedefi: {target}")
    getter, setter, label = pair
    if act == "get":
        cur = getter()
        if cur is None:
            return _fail("unsupported", f"{label} okunamadi")
        return {"ok": True, "appearance": "on" if cur else "off", "target": tgt}
    if act == "toggle":
        cur = getter()
        if cur is None:
            return _fail("unsupported", f"{label} okunamadi")
        act = "off" if cur else "on"
    if act not in {"on", "off"}:
        return _fail("invalid_action", f"Gecersiz gorunum eylemi: {action}")
    err = setter(act == "on")
    if err:
        return _fail("unsupported", err)
    return {"ok": True, "appearance": act, "target": tgt}


_NOTIFY_KEY = r"HKCU:\Software\Microsoft\Windows\CurrentVersion\PushNotifications"
_GAMEBAR_KEY = r"HKCU:\Software\Microsoft\GameBar"
_SNIP_KEY = r"HKCU:\Control Panel\Keyboard"
_IDLE_DEFAULT_SEC = 600
_IDLE_SETTINGS = {
    "display": ("SUB_VIDEO", "VIDEOIDLE"),
    "sleep": ("SUB_SLEEP", "STANDBYIDLE"),
}


def notification_control(action: str = "get") -> dict:
    """on / off / toggle / get — Windows toast (ToastEnabled). rahatsiz etme ayri."""
    act = _radio_act(action)
    cur = _reg_dword(_NOTIFY_KEY, "ToastEnabled")
    on = True if cur is None else bool(cur)
    if act == "get":
        return {"ok": True, "notifications": "on" if on else "off"}
    if act == "toggle":
        act = "off" if on else "on"
    if act not in {"on", "off"}:
        return _fail("invalid_action", f"Gecersiz bildirim eylemi: {action}")
    r = _reg_set_dword(_NOTIFY_KEY, "ToastEnabled", 1 if act == "on" else 0)
    if not r.get("ok"):
        return _fail(
            "unsupported",
            r.get("error") or r.get("stderr") or "Bildirimler yazilamadi",
        )
    return {"ok": True, "notifications": act}


def _idle_seconds(subgroup: str, setting: str) -> int | None:
    q = _powercfg(["/q", "SCHEME_CURRENT", subgroup, setting])
    if not q.get("ok"):
        return None
    vals: list[int] = []
    for line in str(q.get("stdout") or "").splitlines():
        low = line.lower()
        if "index" not in low and "dizin" not in low:
            continue
        m = re.search(r"0x([0-9a-f]+)", line, re.I)
        if m:
            vals.append(int(m.group(1), 16))
    if vals:
        return vals[0]
    return None


def _idle_apply(subgroup: str, setting: str, seconds: int) -> dict:
    ac = _powercfg(
        ["/setacvalueindex", "SCHEME_CURRENT", subgroup, setting, str(seconds)]
    )
    if not ac.get("ok"):
        return ac
    dc = _powercfg(
        ["/setdcvalueindex", "SCHEME_CURRENT", subgroup, setting, str(seconds)]
    )
    if not dc.get("ok"):
        return dc
    return _powercfg(["/setactive", "SCHEME_CURRENT"])


def idle_control(target: str = "display", action: str = "get") -> dict:
    """never / default / get — ekran veya uyku zaman asimi (powercfg)."""
    tgt = (target or "display").strip().lower()
    aliases = {
        "ekran": "display",
        "monitor": "display",
        "monitör": "display",
        "video": "display",
        "uyku": "sleep",
        "bekleme": "sleep",
    }
    tgt = aliases.get(tgt, tgt)
    pair = _IDLE_SETTINGS.get(tgt)
    if pair is None:
        return _fail("invalid_action", f"Gecersiz zaman asimi hedefi: {target}")
    subgroup, setting = pair
    act = (action or "get").strip().lower()
    if act in {"status", "read", "durum"}:
        act = "get"
    if act in {"on", "ac", "aç", "none", "0"}:
        act = "never"
    if act in {"off", "kapat", "timed"}:
        act = "default"
    if act == "get":
        sec = _idle_seconds(subgroup, setting)
        if sec is None:
            return _fail("unsupported", "Zaman asimi okunamadi")
        kind = "never" if sec == 0 else "timed"
        return {"ok": True, "idle": kind, "target": tgt, "seconds": sec}
    if act == "never":
        seconds = 0
    elif act == "default":
        seconds = _IDLE_DEFAULT_SEC
    else:
        return _fail("invalid_action", f"Gecersiz zaman asimi eylemi: {action}")
    r = _idle_apply(subgroup, setting, seconds)
    if not r.get("ok"):
        return _fail(
            "unsupported",
            r.get("error") or r.get("stderr") or "Zaman asimi yazilamadi",
        )
    kind = "never" if seconds == 0 else "timed"
    return {"ok": True, "idle": kind, "target": tgt, "seconds": seconds}


def gamemode_control(action: str = "get") -> dict:
    """on / off / toggle / get — Windows oyun modu (GameBar)."""
    act = _radio_act(action)
    cur = _reg_dword(_GAMEBAR_KEY, "AutoGameModeEnabled")
    if cur is None:
        cur = _reg_dword(_GAMEBAR_KEY, "AllowAutoGameMode")
    on = True if cur is None else bool(cur)
    if act == "get":
        return {"ok": True, "gamemode": "on" if on else "off"}
    if act == "toggle":
        act = "off" if on else "on"
    if act not in {"on", "off"}:
        return _fail("invalid_action", f"Gecersiz oyun modu eylemi: {action}")
    value = 1 if act == "on" else 0
    r = _reg_set_dword(_GAMEBAR_KEY, "AllowAutoGameMode", value)
    if not r.get("ok"):
        return _fail(
            "unsupported",
            r.get("error") or r.get("stderr") or "Oyun modu yazilamadi",
        )
    r2 = _reg_set_dword(_GAMEBAR_KEY, "AutoGameModeEnabled", value)
    if not r2.get("ok"):
        return _fail(
            "unsupported",
            r2.get("error") or r2.get("stderr") or "Oyun modu yazilamadi",
        )
    return {"ok": True, "gamemode": act}


def snippingkey_control(action: str = "get") -> dict:
    """on / off / toggle / get — Print Screen kesme aracini acar."""
    act = _radio_act(action)
    cur = _reg_dword(_SNIP_KEY, "PrintScreenKey")
    on = bool(cur)
    if act == "get":
        return {"ok": True, "snippingkey": "on" if on else "off"}
    if act == "toggle":
        act = "off" if on else "on"
    if act not in {"on", "off"}:
        return _fail("invalid_action", f"Gecersiz print screen eylemi: {action}")
    r = _reg_set_dword(_SNIP_KEY, "PrintScreenKey", 1 if act == "on" else 0)
    if not r.get("ok"):
        return _fail(
            "unsupported",
            r.get("error") or r.get("stderr") or "Print Screen yazilamadi",
        )
    return {"ok": True, "snippingkey": act}


_STORAGE_KEY = (
    r"HKCU:\Software\Microsoft\Windows\CurrentVersion\StorageSense"
    r"\Parameters\StoragePolicy"
)
_ROT_KEY = r"HKCU:\Software\Microsoft\Windows\CurrentVersion\AutoRotation"


def storage_sense_control(action: str = "get") -> dict:
    """on / off / toggle / get — depolama algisi (HKCU 01). depolama sayfa kalir."""
    act = _radio_act(action)
    cur = _reg_dword(_STORAGE_KEY, "01")
    on = bool(cur)
    if act == "get":
        return {"ok": True, "storage_sense": "on" if on else "off"}
    if act == "toggle":
        act = "off" if on else "on"
    if act not in {"on", "off"}:
        return _fail("invalid_action", f"Gecersiz depolama algisi eylemi: {action}")
    r = _reg_set_dword(_STORAGE_KEY, "01", 1 if act == "on" else 0)
    if not r.get("ok"):
        return _fail(
            "unsupported",
            r.get("error") or r.get("stderr") or "Depolama algisi yazilamadi",
        )
    return {"ok": True, "storage_sense": act}


def _rotation_lock_get() -> bool | None:
    try:
        import ctypes

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is not None:
            val = ctypes.c_int(0)
            user32.GetDisplayAutoRotationPreferences.argtypes = [
                ctypes.POINTER(ctypes.c_int)
            ]
            user32.GetDisplayAutoRotationPreferences.restype = ctypes.c_bool
            if user32.GetDisplayAutoRotationPreferences(ctypes.byref(val)):
                return int(val.value) != 0
    except Exception:
        pass
    cur = _reg_dword(_ROT_KEY, "Enable")
    if cur is None:
        return False
    return cur == 0


def _rotation_lock_set(lock: bool) -> str | None:
    try:
        import ctypes

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is not None:
            user32.SetDisplayAutoRotationPreferences.argtypes = [ctypes.c_int]
            user32.SetDisplayAutoRotationPreferences.restype = ctypes.c_bool
            if lock:
                w = int(user32.GetSystemMetrics(0))
                h = int(user32.GetSystemMetrics(1))
                pref = 2 if h > w else 1
            else:
                pref = 0
            if user32.SetDisplayAutoRotationPreferences(pref):
                return None
    except Exception:
        pass
    r = _reg_set_dword(_ROT_KEY, "Enable", 0 if lock else 1)
    if not r.get("ok"):
        return r.get("error") or r.get("stderr") or "Dondurme kilidi yazilamadi"
    return None


def rotation_control(action: str = "get") -> dict:
    """on / off / toggle / get — dondurme kilidi (kilit acik = donmez)."""
    act = _radio_act(action)
    if act == "get":
        cur = _rotation_lock_get()
        if cur is None:
            return _fail("unsupported", "Dondurme kilidi okunamadi")
        return {"ok": True, "rotation": "on" if cur else "off"}
    if act == "toggle":
        cur = _rotation_lock_get()
        if cur is None:
            return _fail("unsupported", "Dondurme kilidi okunamadi")
        act = "off" if cur else "on"
    if act not in {"on", "off"}:
        return _fail("invalid_action", f"Gecersiz dondurme kilidi eylemi: {action}")
    err = _rotation_lock_set(act == "on")
    if err:
        return _fail("unsupported", err)
    return {"ok": True, "rotation": act}


_METER_KEY = (
    r"HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\NetworkList\DefaultMediaCost"
)
_SNAP_DESK = r"HKCU:\Control Panel\Desktop"
_GAMEDVR_KEY = r"HKCU:\Software\Microsoft\Windows\CurrentVersion\GameDVR"
_GAMECFG_KEY = r"HKCU:\System\GameConfigStore"


def metered_control(action: str = "get") -> dict:
    """on / off / toggle / get — Wi-Fi DefaultMediaCost (2=kota). yonetici."""
    act = _radio_act(action)
    cur = _reg_dword(_METER_KEY, "WiFi")
    on = cur == 2
    if act == "get":
        return {"ok": True, "metered": "on" if on else "off"}
    if act == "toggle":
        act = "off" if on else "on"
    if act not in {"on", "off"}:
        return _fail("invalid_action", f"Gecersiz kota eylemi: {action}")
    value = 2 if act == "on" else 1
    r = _reg_set_dword(_METER_KEY, "WiFi", value)
    if not r.get("ok"):
        return _fail(
            "unsupported",
            _admin_err(r.get("error") or r.get("stderr"), "Kota Wi-Fi yazilamadi"),
        )
    return {"ok": True, "metered": act}


def snap_control(action: str = "get") -> dict:
    """on / off / toggle / get — pencere yapistirma (Snap). pencere duzeni Win+Z."""
    act = _radio_act(action)
    cur = _reg_dword(_SNAP_DESK, "WindowArrangementActive")
    on = True if cur is None else bool(cur)
    if act == "get":
        return {"ok": True, "snap": "on" if on else "off"}
    if act == "toggle":
        act = "off" if on else "on"
    if act not in {"on", "off"}:
        return _fail("invalid_action", f"Gecersiz snap eylemi: {action}")
    value = 1 if act == "on" else 0
    r = _reg_set_dword(_SNAP_DESK, "WindowArrangementActive", value)
    if not r.get("ok"):
        return _fail(
            "unsupported",
            r.get("error") or r.get("stderr") or "Pencere yapistirma yazilamadi",
        )
    _reg_set_dword(_ADV_KEY, "SnapAssist", value)
    return {"ok": True, "snap": act}


def clockseconds_control(action: str = "get") -> dict:
    """on / off / toggle / get — sistem saatinde saniye."""
    act = _radio_act(action)
    cur = _reg_dword(_ADV_KEY, "ShowSecondsInSystemClock")
    on = bool(cur)
    if act == "get":
        return {"ok": True, "clockseconds": "on" if on else "off"}
    if act == "toggle":
        act = "off" if on else "on"
    if act not in {"on", "off"}:
        return _fail("invalid_action", f"Gecersiz saat saniyesi eylemi: {action}")
    r = _reg_set_dword(_ADV_KEY, "ShowSecondsInSystemClock", 1 if act == "on" else 0)
    if not r.get("ok"):
        return _fail(
            "unsupported",
            r.get("error") or r.get("stderr") or "Saat saniyesi yazilamadi",
        )
    _explorer_refresh()
    return {"ok": True, "clockseconds": act}


def _touchscreen_rows() -> dict:
    r = run_powershell(
        "Get-PnpDevice | Where-Object FriendlyName -Match "
        "'touch screen|Touchscreen|dokunmatik ekran' | "
        "Select-Object InstanceId,Status,FriendlyName | ConvertTo-Json"
    )
    if not r.get("ok"):
        return r
    raw = (r.get("stdout") or "").strip()
    rows: list[dict] = []
    if raw and raw not in {"null", "[]"}:
        try:
            data = json.loads(raw)
            items = data if isinstance(data, list) else [data]
            for row in items:
                if isinstance(row, dict):
                    rows.append(row)
        except json.JSONDecodeError:
            return _fail("unsupported", "Dokunmatik ekran okunamadi")
    return {"ok": True, "rows": rows}


def touchscreen_control(action: str = "get") -> dict:
    """on / off / toggle / get — HID dokunmatik ekran. pad ayri."""
    act = _radio_act(action)
    listed = _touchscreen_rows()
    if not listed.get("ok"):
        return listed
    rows = list(listed.get("rows") or [])
    enabled = any(str(r.get("Status") or "").lower() == "ok" for r in rows)
    if act == "get":
        if not rows:
            return _fail("unsupported", "Dokunmatik ekran bulunamadi")
        return {"ok": True, "touchscreen": "on" if enabled else "off"}
    if not rows:
        return _fail("unsupported", "Dokunmatik ekran bulunamadi")
    if act == "toggle":
        act = "off" if enabled else "on"
    if act not in {"on", "off"}:
        return _fail("invalid_action", f"Gecersiz dokunmatik ekran eylemi: {action}")
    cmdlet = "Enable-PnpDevice" if act == "on" else "Disable-PnpDevice"
    for row in rows:
        iid = _safe_adapter_name(str(row.get("InstanceId") or ""))
        if not iid:
            continue
        r = run_powershell(f"{cmdlet} -InstanceId '{iid}' -Confirm:$false")
        if not r.get("ok"):
            return _fail(
                "unsupported",
                _admin_err(
                    r.get("error") or r.get("stderr"),
                    "Dokunmatik ekran ayarlanamadi",
                ),
            )
    return {"ok": True, "touchscreen": act}


def capture_control(action: str = "get") -> dict:
    """on / off / toggle / get — Game DVR AppCapture. ekran kaydi Win+Alt+R."""
    act = _radio_act(action)
    cur = _reg_dword(_GAMEDVR_KEY, "AppCaptureEnabled")
    if cur is None:
        cur = _reg_dword(_GAMECFG_KEY, "GameDVR_Enabled")
    on = bool(cur)
    if act == "get":
        return {"ok": True, "capture": "on" if on else "off"}
    if act == "toggle":
        act = "off" if on else "on"
    if act not in {"on", "off"}:
        return _fail("invalid_action", f"Gecersiz oyun kaydi eylemi: {action}")
    value = 1 if act == "on" else 0
    r = _reg_set_dword(_GAMEDVR_KEY, "AppCaptureEnabled", value)
    if not r.get("ok"):
        return _fail(
            "unsupported",
            r.get("error") or r.get("stderr") or "Oyun kaydi yazilamadi",
        )
    _reg_set_dword(_GAMECFG_KEY, "GameDVR_Enabled", value)
    return {"ok": True, "capture": act}


def _mouseacc_get() -> bool | None:
    try:
        import ctypes

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return None
        arr = (ctypes.c_int * 3)()
        if not user32.SystemParametersInfoW(SPI_GETMOUSE, 0, arr, 0):
            return None
        return bool(arr[2])
    except Exception:
        return None


def _mouseacc_set(on: bool) -> str | None:
    try:
        import ctypes

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return "Fare ivmesi yalnizca Windows"
        arr = (ctypes.c_int * 3)()
        user32.SystemParametersInfoW(SPI_GETMOUSE, 0, arr, 0)
        if on:
            if arr[2] == 0:
                arr[0] = 6
                arr[1] = 10
                arr[2] = 1
        else:
            arr[0] = 0
            arr[1] = 0
            arr[2] = 0
        if not user32.SystemParametersInfoW(
            SPI_SETMOUSE,
            0,
            arr,
            SPIF_UPDATEINIFILE | SPIF_SENDCHANGE,
        ):
            return "Fare ivmesi yazilamadi"
        return None
    except Exception as e:
        return str(e)


def mouseacc_control(action: str = "get") -> dict:
    """on / off / toggle / get — fare ivmesi (SPI). fare ayarlari sayfa."""
    act = _radio_act(action)
    if act == "get":
        cur = _mouseacc_get()
        if cur is None:
            return _fail("unsupported", "Fare ivmesi okunamadi")
        return {"ok": True, "mouseacc": "on" if cur else "off"}
    if act == "toggle":
        cur = _mouseacc_get()
        if cur is None:
            return _fail("unsupported", "Fare ivmesi okunamadi")
        act = "off" if cur else "on"
    if act not in {"on", "off"}:
        return _fail("invalid_action", f"Gecersiz fare ivmesi eylemi: {action}")
    err = _mouseacc_set(act == "on")
    if err:
        return _fail("unsupported", err)
    return {"ok": True, "mouseacc": act}


def _vanish_get() -> bool | None:
    try:
        import ctypes

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return None
        val = ctypes.c_int(0)
        if not user32.SystemParametersInfoW(SPI_GETMOUSEVANISH, 0, ctypes.byref(val), 0):
            return None
        return bool(val.value)
    except Exception:
        return None


def _vanish_set(on: bool) -> str | None:
    try:
        import ctypes

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return "Yazarken imlec yalnizca Windows"
        if not user32.SystemParametersInfoW(
            SPI_SETMOUSEVANISH,
            0,
            1 if on else 0,
            SPIF_UPDATEINIFILE | SPIF_SENDCHANGE,
        ):
            return "Yazarken imlec yazilamadi"
        return None
    except Exception as e:
        return str(e)


def _trails_get() -> bool | None:
    try:
        import ctypes

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return None
        val = ctypes.c_int(0)
        if not user32.SystemParametersInfoW(SPI_GETMOUSETRAILS, 0, ctypes.byref(val), 0):
            return None
        return val.value >= 2
    except Exception:
        return None


def _trails_set(on: bool) -> str | None:
    try:
        import ctypes

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return "Fare izi yalnizca Windows"
        n = 7 if on else 0
        if not user32.SystemParametersInfoW(
            SPI_SETMOUSETRAILS,
            n,
            0,
            SPIF_UPDATEINIFILE | SPIF_SENDCHANGE,
        ):
            return "Fare izi yazilamadi"
        return None
    except Exception as e:
        return str(e)


def _clicklock_get() -> bool | None:
    try:
        import ctypes

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return None
        val = ctypes.c_int(0)
        if not user32.SystemParametersInfoW(
            SPI_GETMOUSECLICKLOCK, 0, ctypes.byref(val), 0
        ):
            return None
        return bool(val.value)
    except Exception:
        return None


def _clicklock_set(on: bool) -> str | None:
    try:
        import ctypes

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return "Tiklama kilidi yalnizca Windows"
        if not user32.SystemParametersInfoW(
            SPI_SETMOUSECLICKLOCK,
            1 if on else 0,
            0,
            SPIF_UPDATEINIFILE | SPIF_SENDCHANGE,
        ):
            return "Tiklama kilidi yazilamadi"
        return None
    except Exception as e:
        return str(e)


def _swap_get() -> bool | None:
    try:
        import ctypes

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return None
        val = ctypes.c_int(0)
        if user32.SystemParametersInfoW(SPI_MOUSEBUTTONSWAP, 0, ctypes.byref(val), 0):
            return bool(val.value)
        return bool(user32.GetSystemMetrics(SM_SWAPBUTTON))
    except Exception:
        return None


def _swap_set(on: bool) -> str | None:
    try:
        import ctypes

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return "Solak fare yalnizca Windows"
        if not user32.SystemParametersInfoW(
            SPI_MOUSEBUTTONSWAP,
            1 if on else 0,
            0,
            SPIF_UPDATEINIFILE | SPIF_SENDCHANGE,
        ):
            return "Solak fare yazilamadi"
        return None
    except Exception as e:
        return str(e)


def pointerfx_control(target: str, action: str = "get") -> dict:
    """vanish / trails / inactive / clicklock / swap / reverse / sonar."""
    tgt = (target or "").strip().lower()
    if tgt in {"imlec", "vanish", "yazarken"}:
        tgt = "vanish"
    if tgt in {"izi", "trails", "iz"}:
        tgt = "trails"
    if tgt in {"inactive", "wheel", "arka"}:
        tgt = "inactive"
    if tgt in {"clicklock", "tiklama"}:
        tgt = "clicklock"
    if tgt in {"swap", "solak", "buttons"}:
        tgt = "swap"
    if tgt in {"reverse", "ters", "dogal"}:
        tgt = "reverse"
    if tgt in {"sonar", "imlecbul"}:
        tgt = "sonar"
    if tgt in {"hover", "odak", "xmouse"}:
        tgt = "hover"
    if tgt in {"cursorshadow", "imlecgolge"}:
        tgt = "cursorshadow"
    act = _radio_act(action)
    if tgt == "vanish":
        getter, setter, label = _vanish_get, _vanish_set, "Yazarken imlec"
    elif tgt == "trails":
        getter, setter, label = _trails_get, _trails_set, "Fare izi"
    elif tgt == "clicklock":
        getter, setter, label = _clicklock_get, _clicklock_set, "Tiklama kilidi"
    elif tgt == "swap":
        getter, setter, label = _swap_get, _swap_set, "Solak fare"
    elif tgt == "sonar":
        getter, setter, label = _sonar_get, _sonar_set, "Fare sonari"
    elif tgt == "hover":
        getter, setter, label = _hover_get, _hover_set, "Fare ile odak"
    elif tgt == "cursorshadow":
        getter, setter, label = _cursorshadow_get, _cursorshadow_set, "Imlec golgesi"
    elif tgt == "inactive":
        raw = _reg_dword(_SNAP_DESK, "MouseWheelRouting")
        shown = True if raw is None else raw == 2
        if act == "get":
            return {"ok": True, "pointerfx": "on" if shown else "off", "target": tgt}
        if act == "toggle":
            act = "off" if shown else "on"
        if act not in {"on", "off"}:
            return _fail("invalid_action", f"Gecersiz imlec eylemi: {action}")
        r = _reg_set_dword(_SNAP_DESK, "MouseWheelRouting", 2 if act == "on" else 0)
        if not r.get("ok"):
            return _fail(
                "unsupported",
                r.get("error") or r.get("stderr") or "Arka pencere kaydirma yazilamadi",
            )
        return {"ok": True, "pointerfx": act, "target": tgt}
    elif tgt == "reverse":
        raw = _reg_dword(_SNAP_DESK, "FlipFlopWheel")
        shown = raw == 1
        if act == "get":
            return {"ok": True, "pointerfx": "on" if shown else "off", "target": tgt}
        if act == "toggle":
            act = "off" if shown else "on"
        if act not in {"on", "off"}:
            return _fail("invalid_action", f"Gecersiz imlec eylemi: {action}")
        r = _reg_set_dword(_SNAP_DESK, "FlipFlopWheel", 1 if act == "on" else 0)
        if not r.get("ok"):
            return _fail(
                "unsupported",
                r.get("error") or r.get("stderr") or "Dogal kaydirma yazilamadi",
            )
        return {"ok": True, "pointerfx": act, "target": tgt}
    else:
        return _fail("invalid_action", f"Gecersiz imlec hedefi: {target}")
    if act == "get":
        cur = getter()
        if cur is None:
            return _fail("unsupported", f"{label} okunamadi")
        return {"ok": True, "pointerfx": "on" if cur else "off", "target": tgt}
    if act == "toggle":
        cur = getter()
        if cur is None:
            return _fail("unsupported", f"{label} okunamadi")
        act = "off" if cur else "on"
    if act not in {"on", "off"}:
        return _fail("invalid_action", f"Gecersiz imlec eylemi: {action}")
    err = setter(act == "on")
    if err:
        return _fail("unsupported", err)
    return {"ok": True, "pointerfx": act, "target": tgt}


_AUTOPLAY_KEY = (
    r"HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\AutoplayHandlers"
)


def autoplay_control(action: str = "get") -> dict:
    """on / off / toggle / get — otomatik oynatma. oynat = bosluk."""
    act = _radio_act(action)
    raw = _reg_dword(_AUTOPLAY_KEY, "DisableAutoplay")
    on = raw != 1
    if act == "get":
        return {"ok": True, "autoplay": "on" if on else "off"}
    if act == "toggle":
        act = "off" if on else "on"
    if act not in {"on", "off"}:
        return _fail("invalid_action", f"Gecersiz otomatik oynatma eylemi: {action}")
    r = _reg_set_dword(_AUTOPLAY_KEY, "DisableAutoplay", 0 if act == "on" else 1)
    if not r.get("ok"):
        return _fail(
            "unsupported",
            r.get("error") or r.get("stderr") or "Otomatik oynatma yazilamadi",
        )
    return {"ok": True, "autoplay": act}


_MONO_KEY = r"HKCU:\Software\Microsoft\Multimedia\Audio"


def mono_control(action: str = "get") -> dict:
    """on / off / toggle / get — mono ses. sesi kapat mute kalir."""
    act = _radio_act(action)
    raw = _reg_dword(_MONO_KEY, "AccessibilityMonoMixState")
    on = raw == 1
    if act == "get":
        return {"ok": True, "mono": "on" if on else "off"}
    if act == "toggle":
        act = "off" if on else "on"
    if act not in {"on", "off"}:
        return _fail("invalid_action", f"Gecersiz mono ses eylemi: {action}")
    r = _reg_set_dword(_MONO_KEY, "AccessibilityMonoMixState", 1 if act == "on" else 0)
    if not r.get("ok"):
        return _fail(
            "unsupported",
            r.get("error") or r.get("stderr") or "Mono ses yazilamadi",
        )
    return {"ok": True, "mono": act}


def _gamma_ramps(blue: float, green: float):
    import ctypes

    ramp_t = (ctypes.c_ushort * 256) * 3
    ramp = ramp_t()
    for i in range(256):
        v = i * 257
        ramp[0][i] = v
        ramp[1][i] = min(65535, int(v * green))
        ramp[2][i] = min(65535, int(v * blue))
    return ramp


def _gamma_set(blue: float, green: float) -> str | None:
    try:
        import ctypes

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        gdi32 = getattr(getattr(ctypes, "windll", None), "gdi32", None)
        if user32 is None or gdi32 is None:
            return "Gece isigi yalnizca Windows"
        hdc = user32.GetDC(0)
        if not hdc:
            return "Ekran baglami alinamadi"
        try:
            ramp = _gamma_ramps(blue, green)
            if not gdi32.SetDeviceGammaRamp(hdc, ctypes.byref(ramp)):
                return "Renk sicakligi ayarlanamadi"
        finally:
            user32.ReleaseDC(0, hdc)
        return None
    except Exception as e:
        return str(e)


def _gamma_is_night() -> bool | None:
    try:
        import ctypes

        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        gdi32 = getattr(getattr(ctypes, "windll", None), "gdi32", None)
        if user32 is None or gdi32 is None:
            return None
        hdc = user32.GetDC(0)
        if not hdc:
            return None
        try:
            ramp_t = (ctypes.c_ushort * 256) * 3
            ramp = ramp_t()
            if not gdi32.GetDeviceGammaRamp(hdc, ctypes.byref(ramp)):
                return None
            red = int(ramp[0][255])
            blue = int(ramp[2][255])
            if red <= 0:
                return False
            return blue < int(red * 0.75)
        finally:
            user32.ReleaseDC(0, hdc)
    except Exception:
        return None


def nightlight_control(action: str) -> dict:
    """on / off / toggle / get — ekran mavi isik azaltma (gamma)."""
    act = (action or "get").strip().lower()
    if act in {"status", "read", "durum"}:
        act = "get"
    if act in {"ac", "enable"}:
        act = "on"
    if act in {"kapat", "disable"}:
        act = "off"
    if act == "get":
        night = _gamma_is_night()
        if night is None:
            return _fail("unsupported", "Gece isigi okunamadi")
        return {"ok": True, "nightlight": "on" if night else "off"}
    if act == "toggle":
        night = _gamma_is_night()
        if night is None:
            return _fail("unsupported", "Gece isigi okunamadi")
        act = "off" if night else "on"
    if act == "on":
        err = _gamma_set(0.55, 0.82)
    elif act == "off":
        err = _gamma_set(1.0, 1.0)
    else:
        return _fail("invalid_action", f"Gecersiz gece isigi eylemi: {action}")
    if err:
        return _fail("unsupported", err)
    return {"ok": True, "nightlight": act}


def empty_recycle_bin() -> dict:
    """Geri donusum kutusunu bosalt (onay gerektirir)."""
    r = run_powershell("Clear-RecycleBin -Force -ErrorAction SilentlyContinue")
    if r.get("ok"):
        r["emptied"] = True
    return r


def _zip_member_ok(dest: Path, name: str) -> bool:
    dest_r = dest.resolve()
    target = (dest_r / name).resolve()
    try:
        target.relative_to(dest_r)
        return True
    except ValueError:
        return False


def zip_path(path: str, destination: str = "") -> dict:
    """Dosya veya klasoru .zip arsivi yap."""
    src = Path(resolve_path(path))
    if not src.exists():
        return _fail("path_not_found", f"Bulunamadi: {src}")
    dest_raw = (destination or "").strip()
    if dest_raw:
        dest = Path(resolve_path(dest_raw))
        if dest.exists() and dest.is_dir():
            dest = dest / f"{src.name}.zip"
        elif dest.suffix.lower() != ".zip":
            dest = dest.with_suffix(".zip")
    else:
        dest = src.parent / f"{src.name}.zip"
        if dest.resolve() == src.resolve():
            dest = src.parent / f"{src.stem}_arsiv.zip"
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            if src.is_file():
                zf.write(src, src.name)
            else:
                for f in src.rglob("*"):
                    if f.is_file():
                        zf.write(f, f.relative_to(src.parent).as_posix())
        return {"ok": True, "path": str(src), "archive": str(dest), "zipped": True}
    except Exception as e:
        return _fail("zip_failed", str(e))


def unzip_path(path: str, destination: str = "") -> dict:
    """Zip arsivini ac (zip-slip yollarini reddeder)."""
    src = Path(resolve_path(path))
    if not src.exists() or not src.is_file():
        return _fail("path_not_found", f"Arsiv bulunamadi: {src}")
    if src.suffix.lower() != ".zip":
        return _fail("unsupported", "Yalnizca .zip")
    dest = Path(resolve_path(destination.strip())) if destination.strip() else src.parent / src.stem
    try:
        dest.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(src, "r") as zf:
            for info in zf.infolist():
                name = info.filename.replace("\\", "/")
                if name.startswith("/") or not _zip_member_ok(dest, name):
                    return _fail("zip_slip", f"Gecersiz arsiv yolu: {info.filename}")
            zf.extractall(dest)
        return {"ok": True, "path": str(src), "destination": str(dest), "unzipped": True}
    except zipfile.BadZipFile:
        return _fail("bad_zip", "Bozuk zip dosyasi")
    except Exception as e:
        return _fail("unzip_failed", str(e))


def battery_status() -> dict:
    """Dizustu pil yuzdesi; masaustunde pil yok."""
    r = run_powershell(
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
    return run_powershell(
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
    return run_powershell(cmd)


def kill_process(pid: int) -> dict:
    pid_i = int(pid)
    if is_protected_pid(pid_i):
        return _fail("protected_process", f"Korunan sistem sureci: PID {pid_i}")
    info = run_powershell(f"(Get-Process -Id {pid_i} -ErrorAction SilentlyContinue).ProcessName")
    name = (info.get("stdout") or "").strip()
    if is_protected_process_name(name):
        return _fail(
            "protected_process",
            f"Korunan surec: {name.strip()} (PID {pid_i})",
        )
    return run_powershell(f"Stop-Process -Id {pid_i} -Force")


def clipboard_read() -> dict:
    r = run_powershell("Get-Clipboard -Raw")
    if r.get("ok"):
        r["content"] = r.get("stdout", "")
    return r


def read_selection() -> dict:
    """Aktif penceredeki secimi panoya kopyalayip okur."""
    from agent.tools.desktop import press_keys

    copied = press_keys("ctrl+c")
    if not copied.get("ok"):
        return copied
    time.sleep(0.2)
    clip = clipboard_read()
    if clip.get("ok"):
        clip["from_selection"] = True
    return clip


def clipboard_write(text: str) -> dict:
    """Kullanici metnini komut dizesine gommeden panoya yazar."""
    b64 = base64.b64encode((text or "").encode("utf-8")).decode("ascii")
    cmd = (
        "Set-Clipboard -Value "
        f"([Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{b64}')))"
    )
    return run_powershell(cmd)
