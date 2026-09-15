"""Ekran gorme araclari: ekran goruntusu alma ve OCR (metin okuma).

Gorsel modele gonderip 'ne goruyorum' analizi orchestrator uzerinden yapilir
(bkz. AgentOrchestrator._describe_screen), cunku Ollama baglantisi gerekir.
"""

from __future__ import annotations

import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

_PIL: Any = None
try:
    from PIL import ImageGrab

    _PIL = ImageGrab
except ImportError:
    pass

_TESS: Any = None
try:
    import pytesseract as _pytesseract

    _TESS = _pytesseract
except ImportError:
    pass


def _parse_region(region: str | None) -> tuple[int, int, int, int] | None:
    """'x,y,genislik,yukseklik' -> (left, top, right, bottom). Bos ise None."""
    if not region:
        return None
    parts = [p.strip() for p in str(region).replace(";", ",").split(",") if p.strip()]
    if len(parts) != 4:
        raise ValueError("region formati 'x,y,genislik,yukseklik' olmali")
    x, y, w, h = (int(float(p)) for p in parts)
    if w <= 0 or h <= 0:
        raise ValueError("genislik ve yukseklik pozitif olmali")
    return (x, y, x + w, y + h)


def _default_capture_path() -> Path:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return Path(tempfile.gettempdir()) / f"pc_agent_screen_{stamp}.png"


def screen_capture(region: str | None = None, save_path: str = "") -> dict:
    """Ekranin (veya bir bolgesinin) goruntusunu PNG olarak kaydeder."""
    if _PIL is None:
        return {"ok": False, "error": "Pillow kurulu degil: pip install pillow"}
    try:
        bbox = _parse_region(region)
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    try:
        img = _PIL.grab(bbox=bbox, all_screens=True)
    except Exception as e:  # ekran yakalama ortam hatalari
        return {"ok": False, "error": f"Ekran yakalanamadi: {e}"}
    out = Path(save_path) if save_path else _default_capture_path()
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        img.save(out)
    except OSError as e:
        return {"ok": False, "error": f"Kaydedilemedi: {e}"}
    return {
        "ok": True,
        "path": str(out),
        "width": img.width,
        "height": img.height,
        "region": region or "full",
    }


def screen_read_text(region: str | None = None, lang: str = "tur+eng") -> dict:
    """Ekrandaki metni OCR ile okur (pytesseract gerekir)."""
    if _PIL is None:
        return {"ok": False, "error": "Pillow kurulu degil: pip install pillow"}
    if _TESS is None:
        return {
            "ok": False,
            "error": (
                "pytesseract kurulu degil. Kur: pip install pytesseract ve "
                "Tesseract-OCR motorunu yukle. Alternatif: screen_describe kullan."
            ),
        }
    try:
        bbox = _parse_region(region)
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    try:
        img = _PIL.grab(bbox=bbox, all_screens=True)
        text = _TESS.image_to_string(img, lang=lang)
    except Exception as e:
        return {"ok": False, "error": f"OCR hatasi: {e}"}
    text = (text or "").strip()
    return {"ok": True, "text": text, "length": len(text), "region": region or "full"}
