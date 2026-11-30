"""Dosya ve klasor islemleri. Yamali isimler actions modulunden okunur."""

from __future__ import annotations

import os
import shutil
import zipfile
from datetime import datetime
from pathlib import Path

from agent.coerce import clamp_int
from agent.paths import resolve_path
from agent.safety import validate_shell_target


def _host():
    import agent.tools.actions as actions

    return actions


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


def list_dir(path: str = ".", pattern: str = "*", recursive: bool = False) -> dict:
    root = _expand(path)
    if not root.exists():
        return _host()._fail("path_not_found", f"Klasor yok: {root}", path=str(root))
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
        return _host()._fail("file_not_found", f"Dosya yok: {fp}", path=str(fp))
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
        return _host()._fail("write_failed", str(e), path=str(fp))

    result = {"ok": True, "path": str(fp), "append": False, "bytes": len(data)}
    if backup:
        result["backup"] = backup
    return result


def copy_path(source: str, destination: str) -> dict:
    src, dst = _expand(source), _expand(destination)
    if not src.exists():
        return _host()._fail("path_not_found", f"Kaynak yok: {src}", path=str(src))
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
        return _host()._fail("path_not_found", f"Kaynak yok: {src}", path=str(src))
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(src), str(dst))
    return {"ok": True, "source": str(src), "destination": str(dst)}


def delete_path(path: str, permanent: bool = False) -> dict:
    fp = _expand(path)
    if not fp.exists():
        return _host()._fail("path_not_found", f"Yol yok: {fp}", path=str(fp))
    if not permanent and _host()._send_to_trash(fp):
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
        return _host()._fail("path_not_found", f"Kok yol yok: {base}", path=str(base))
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
        return _host()._fail("path_not_found", f"Bulunamadi: {src}")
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
        return _host()._fail("duplicate_failed", str(e))


def reveal_in_explorer(path: str) -> dict:
    """Dosya/klasoru Explorer'da secili goster."""
    src = Path(resolve_path(path))
    if not src.exists():
        return _host()._fail("path_not_found", f"Bulunamadi: {src}")
    try:
        _host().popen_hidden(["explorer", f"/select,{src}"])
        return {"ok": True, "revealed": str(src)}
    except Exception as e:
        return _host()._fail("reveal_failed", str(e))


def copy_path_clipboard(path: str) -> dict:
    """Tam yolu panoya kopyala."""
    p = str(Path(resolve_path(path)))
    r = _host().clipboard_write(p)
    if r.get("ok"):
        r["copied_path"] = p
    return r


def open_with(path: str, app: str) -> dict:
    """Dosyayi belirtilen programla ac."""
    src = Path(resolve_path(path))
    if not src.exists():
        return _host()._fail("path_not_found", f"Bulunamadi: {src}")
    raw = (app or "").strip().lower()
    aliases = _host()._APP_ALIASES
    exe = aliases.get(raw) or aliases.get(raw.replace(" ", "")) or (app or "").strip()
    err = validate_shell_target(exe) or validate_shell_target(str(src))
    if err:
        return {"ok": False, "error": err}
    try:
        _host().popen_hidden(["cmd", "/c", "start", "", exe, str(src)])
        return {"ok": True, "opened": str(src), "app": exe}
    except Exception as e:
        return _host()._fail("open_failed", str(e))


def print_path(path: str) -> dict:
    """Dosyayi varsayilan yaziciya gonder."""
    src = Path(resolve_path(path))
    if not src.exists() or src.is_dir():
        return _host()._fail("path_not_found", f"Dosya bulunamadi: {src}")
    try:
        os.startfile(str(src), "print")  # type: ignore[attr-defined]
        return {"ok": True, "printed": str(src)}
    except Exception as e:
        return _host()._fail("print_failed", str(e))


def file_info(path: str) -> dict:
    """Boyut, tarih, tur."""
    src = Path(resolve_path(path))
    if not src.exists():
        return _host()._fail("path_not_found", f"Bulunamadi: {src}")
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
        return _host()._fail("missing_dep", "Pillow yok (pip install pillow)")
    grabbed = ImageGrab.grabclipboard()
    if grabbed is None or isinstance(grabbed, list):
        return _host()._fail("empty_clipboard", "Panoda resim yok")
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
        return _host()._fail("save_failed", str(e))


def create_shortcut(path: str, destination: str = "") -> dict:
    """Masaustune (veya verilen klasore) .url kisayolu yaz."""
    src = Path(resolve_path(path))
    if not src.exists():
        return _host()._fail("path_not_found", f"Bulunamadi: {src}")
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
        return _host()._fail("shortcut_failed", str(e))


def empty_temp() -> dict:
    """Kullanici TEMP klasorundeki ogeleri siler (onay)."""
    root = Path(os.environ.get("TEMP") or os.environ.get("TMP") or resolve_path("temp"))
    if not root.exists() or not root.is_dir():
        return _host()._fail("path_not_found", f"Temp yok: {root}")
    removed = 0
    skipped = 0
    for child in list(root.iterdir()):
        try:
            if not _host()._send_to_trash(child):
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
        return _host()._fail("disk_failed", str(e), path=probe)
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
        return _host()._fail("path_not_found", f"Bulunamadi: {src}")
    try:
        sample = src.read_bytes()[:8192]
    except OSError as e:
        return _host()._fail("read_failed", str(e))
    if b"\x00" in sample:
        return _host()._fail("not_text", "Metin dosyasi degil")
    text = ""
    for enc in ("utf-8", "utf-8-sig", "cp1254"):
        try:
            text = src.read_text(encoding=enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        return _host()._fail("not_text", "Metin dosyasi degil")
    truncated = False
    if len(text) > 1_000_000:
        text = text[:1_000_000]
        truncated = True
    wr = _host().clipboard_write(text)
    if not wr.get("ok"):
        return wr
    return {
        "ok": True,
        "path": str(src),
        "copied_text": True,
        "chars": len(text),
        "truncated": truncated,
    }


def rename_path(path: str, new_name: str) -> dict:
    """Dosya/klasor adini ayni klasorde degistir."""
    src = Path(resolve_path(path))
    if not src.exists():
        return _host()._fail("path_not_found", f"Bulunamadi: {src}")
    raw = (new_name or "").strip().strip("\"'`")
    name = Path(raw.replace("\\", "/")).name
    if not name or name in {".", ".."}:
        return _host()._fail("invalid_name", "Gecersiz yeni ad")
    if not Path(name).suffix and src.suffix:
        name = f"{name}{src.suffix}"
    dest = src.parent / name
    if dest.resolve() == src.resolve():
        return {"ok": True, "path": str(src), "destination": str(dest), "renamed": True}
    if dest.exists():
        return _host()._fail("already_exists", f"Hedef var: {dest}")
    try:
        src.rename(dest)
        return {"ok": True, "path": str(src), "destination": str(dest), "renamed": True}
    except Exception as e:
        return _host()._fail("rename_failed", str(e))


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
        return _host()._fail("path_not_found", f"Bulunamadi: {src}")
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
        return _host()._fail("zip_failed", str(e))


def unzip_path(path: str, destination: str = "") -> dict:
    """Zip arsivini ac (zip-slip yollarini reddeder)."""
    src = Path(resolve_path(path))
    if not src.exists() or not src.is_file():
        return _host()._fail("path_not_found", f"Arsiv bulunamadi: {src}")
    if src.suffix.lower() != ".zip":
        return _host()._fail("unsupported", "Yalnizca .zip")
    dest = Path(resolve_path(destination.strip())) if destination.strip() else src.parent / src.stem
    try:
        dest.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(src, "r") as zf:
            for info in zf.infolist():
                name = info.filename.replace("\\", "/")
                if name.startswith("/") or not _zip_member_ok(dest, name):
                    return _host()._fail("zip_slip", f"Gecersiz arsiv yolu: {info.filename}")
            zf.extractall(dest)
        return {"ok": True, "path": str(src), "destination": str(dest), "unzipped": True}
    except zipfile.BadZipFile:
        return _host()._fail("bad_zip", "Bozuk zip dosyasi")
    except Exception as e:
        return _host()._fail("unzip_failed", str(e))
