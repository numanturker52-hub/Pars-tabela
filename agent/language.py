from __future__ import annotations

import re

_EN_WORDS = re.compile(
    r"\b("
    r"the|this|that|these|those|your|you're|you|here|please|"
    r"currently|using|language|assistant|available|following|because|"
    r"I(?:'m| am)|let me|here is|here are|of course|alright|"
    r"opened|saved|found|cannot|can't|don't|doesn't|"
    r"which|what|how to|sure"
    r")\b",
    re.I,
)
# re.I + Turkce ı/İ, Ingilizce I ile eslesir; karakterleri ayri tut.
_TR_CHARS = re.compile(r"[ğüşıöçĞÜŞİÖÇ]")
_TR_WORDS = re.compile(
    r"\b(ve|bir|bu|icin|ile|olarak|gibi|degil|"
    r"kullaniyorum|yapildi|acildi|"
    r"bulundu|kaydedildi|tamam|merhaba|selam|modeli|yanit)\b",
    re.I,
)
_CJK = re.compile(
    r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uac00-\ud7af]+"
)
_MODEL_QUESTION_RE = re.compile(
    r"(?i)(?:"
    r"hangi\s+(?:dil\s+)?model|"
    r"(?:dil\s+)?modelin(?:i|in)?\s*(?:ne|adi|adı|hangisi)|"
    r"ne\s+(?:dil\s+)?model(?:i|ini)?\s+kullan|"
    r"kulland[iı][gğ][iı]n\s+(?:dil\s+)?model|"
    r"(?:which|what)\s+(?:language\s+)?model|"
    r"which\s+llm"
    r")"
)


def looks_english(text: str) -> bool:
    """Turkce isareti yokken en az iki Ingilizce fonksiyon kelimesi varsa True."""
    if not (text or "").strip():
        return False
    if _TR_CHARS.search(text) or _TR_WORDS.search(text):
        return False
    return len(_EN_WORDS.findall(text)) >= 2


def strip_script_noise(text: str) -> str:
    """Kucuk modellerin sizmasi CJK/Hangul karakterlerini temizler."""
    raw = text or ""
    cleaned = _CJK.sub("", raw)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    cleaned = re.sub(r" *\n *", "\n", cleaned).strip()
    if cleaned and len(cleaned) >= max(4, len(raw.strip()) // 4):
        return cleaned
    return raw.strip()


def is_model_question(text: str) -> bool:
    return bool(_MODEL_QUESTION_RE.search(text or ""))
