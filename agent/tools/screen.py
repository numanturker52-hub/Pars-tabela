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


def _ocr_matches(data: dict, query: str, origin: tuple[int, int]) -> list[dict]:
    """pytesseract image_to_data sozlugunden metin kutulari uretir."""
    q = (query or "").strip().lower()
    if not q:
        return []
    texts = data.get("text") or []
    words: list[tuple[str, int]] = []
    for i, raw in enumerate(texts):
        word = str(raw or "").strip()
        if word:
            words.append((word, i))
    found: list[dict] = []
    seen: set[tuple[int, int]] = set()
    for start in range(len(words)):
        parts: list[str] = []
        for j in range(start, len(words)):
            parts.append(words[j][0])
            joined = " ".join(parts)
            low = joined.lower()
            if q not in low:
                if len(low) > len(q) + 24:
                    break
                continue
            idxs = [words[k][1] for k in range(start, j + 1)]
            lefts = [int(data["left"][i]) for i in idxs]
            tops = [int(data["top"][i]) for i in idxs]
            rights = [int(data["left"][i]) + int(data["width"][i]) for i in idxs]
            bottoms = [int(data["top"][i]) + int(data["height"][i]) for i in idxs]
            left = min(lefts) + origin[0]
            top = min(tops) + origin[1]
            width = max(rights) - min(lefts)
            height = max(bottoms) - min(tops)
            key = (left, top)
            if key in seen:
                break
            seen.add(key)
            found.append(
                {
                    "text": joined,
                    "x": left + width // 2,
                    "y": top + height // 2,
                    "left": left,
                    "top": top,
                    "width": width,
                    "height": height,
                }
            )
            break
    return found


def find_on_screen(text: str, region: str | None = None, lang: str = "tur+eng") -> dict:
    """Ekranda metni OCR ile bulur; merkez x,y dondurur."""
    if _PIL is None:
        return {"ok": False, "error": "Pillow kurulu degil: pip install pillow"}
    if _TESS is None:
        return {
            "ok": False,
            "error": "pytesseract kurulu degil. Alternatif: screen_describe + mouse_click.",
        }
    query = (text or "").strip()
    if not query:
        return {"ok": False, "error": "Aranacak metin bos"}
    try:
        bbox = _parse_region(region)
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    origin = (bbox[0], bbox[1]) if bbox else (0, 0)
    try:
        img = _PIL.grab(bbox=bbox, all_screens=True)
        data = _TESS.image_to_data(img, lang=lang, output_type=_TESS.Output.DICT)
    except Exception as e:
        return {"ok": False, "error": f"OCR hatasi: {e}"}
    matches = _ocr_matches(data, query, origin)
    return {
        "ok": True,
        "query": query,
        "count": len(matches),
        "matches": matches[:15],
        "region": region or "full",
    }


def click_text(
    text: str,
    button: str = "left",
    clicks: int = 1,
    region: str | None = None,
    lang: str = "tur+eng",
) -> dict:
    """Ekrandaki yaziya OCR ile tiklar (ilk eslesme)."""
    from agent.tools.desktop import mouse_click

    found = find_on_screen(text, region=region, lang=lang)
    if not found.get("ok"):
        return found
    matches = found.get("matches") or []
    if not matches:
        return {"ok": False, "error": f"Ekranda metin bulunamadi: {text}"}
    hit = matches[0]
    n = max(1, min(int(clicks or 1), 3))
    clicked = mouse_click(int(hit["x"]), int(hit["y"]), button=button, clicks=n)
    if not clicked.get("ok"):
        return clicked
    return {
        "ok": True,
        "clicked": hit["text"],
        "x": hit["x"],
        "y": hit["y"],
        "button": button,
        "clicks": n,
    }
