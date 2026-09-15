from __future__ import annotations

import json
import re
import threading
from pathlib import Path

from agent.config import ROOT

_tts_lock = threading.Lock()
_speaking = threading.Event()
_vosk_model = None
_vosk_model_path: str | None = None


def _mic_available() -> bool:
    try:
        import speech_recognition as sr

        sr.Microphone  # noqa: B018
        return True
    except Exception:
        return False


def resolve_vosk_model_path(cfg: dict | None = None) -> Path | None:
    raw = (cfg or {}).get("vosk_model_path", "models/vosk-tr")
    if not raw:
        return None
    p = Path(raw)
    if not p.is_absolute():
        p = ROOT / p
    return p if vosk_model_ready(str(p)) else None


def vosk_model_ready(path: str | Path) -> bool:
    p = Path(path)
    if not p.is_dir():
        return False
    markers = ("am", "graph", "conf", "ivector")
    return any((p / name).exists() for name in markers)


def vosk_available() -> bool:
    try:
        import vosk  # noqa: F401

        return True
    except ImportError:
        return False


def offline_stt_ready(cfg: dict | None = None) -> bool:
    return _mic_available() and vosk_available() and resolve_vosk_model_path(cfg) is not None


def stt_available(cfg: dict | None = None) -> bool:
    if not _mic_available():
        return False
    engine = (cfg or {}).get("stt_engine", "auto")
    if engine == "google":
        return True
    if engine == "vosk":
        return offline_stt_ready(cfg)
    # auto: yerel model varsa yeterli; yoksa internet uzerinden Google denenebilir
    return offline_stt_ready(cfg) or True


def _resolve_engine(cfg: dict | None) -> str:
    engine = (cfg or {}).get("stt_engine", "auto")
    if engine == "auto":
        if offline_stt_ready(cfg):
            return "vosk"
        return "google"
    return engine


def _get_vosk_model(model_path: Path):
    global _vosk_model, _vosk_model_path
    path_str = str(model_path)
    if _vosk_model is not None and _vosk_model_path == path_str:
        return _vosk_model
    from vosk import Model

    _vosk_model = Model(path_str)
    _vosk_model_path = path_str
    return _vosk_model


def is_speaking() -> bool:
    return _speaking.is_set()


def _tts_say(clean: str, rate: int) -> None:
    import pyttsx3

    with _tts_lock:
        _speaking.set()
        try:
            engine = pyttsx3.init()
            engine.setProperty("rate", rate)
            for v in engine.getProperty("voices"):
                name = (v.name or "").lower()
                if "turk" in name or "zira" in name or "tolga" in name:
                    engine.setProperty("voice", v.id)
                    break
            engine.say(clean[:2500])
            engine.runAndWait()
        finally:
            _speaking.clear()


def speak(text: str, rate: int = 175) -> dict:
    """Sesli yanit — Windows SAPI (pyttsx3, yerel)."""
    try:
        import pyttsx3  # noqa: F401
    except ImportError:
        return {"ok": False, "error": "pyttsx3 yok: pip install pyttsx3"}

    clean = _clean_for_speech(text)
    if not clean:
        return {"ok": False, "error": "Okunacak metin yok"}

    threading.Thread(target=_tts_say, args=(clean, rate), daemon=True).start()
    return {"ok": True, "spoken_chars": len(clean)}


def speak_sync(text: str, rate: int = 175) -> dict:
    """TTS bitene kadar bekler (sesli onay)."""
    try:
        import pyttsx3  # noqa: F401
    except ImportError:
        return {"ok": False, "error": "pyttsx3 yok: pip install pyttsx3"}

    clean = _clean_for_speech(text)
    if not clean:
        return {"ok": False, "error": "Okunacak metin yok"}
    _tts_say(clean, rate)
    return {"ok": True, "spoken_chars": len(clean)}


def listen(
    timeout: int = 10,
    phrase_limit: int = 15,
    language: str = "tr-TR",
    cfg: dict | None = None,
) -> dict:
    """Mikrofondan sesli komut — Vosk (yerel) veya Google STT."""
    try:
        import speech_recognition as sr
    except ImportError:
        return {
            "ok": False,
            "error": "speech_recognition yok: pip install SpeechRecognition pyaudio",
        }

    engine = _resolve_engine(cfg)
    vosk_model: Path | None = None

    if engine == "vosk":
        vosk_model = resolve_vosk_model_path(cfg)
        if not vosk_model:
            return {
                "ok": False,
                "error": "Vosk modeli bulunamadi — models/vosk-tr klasorune model indirin",
            }
        if not vosk_available():
            return {"ok": False, "error": "vosk yok: pip install vosk"}

    try:
        recognizer = sr.Recognizer()
        recognizer.dynamic_energy_threshold = True
        with sr.Microphone() as source:
            recognizer.adjust_for_ambient_noise(source, duration=0.5)
            audio = recognizer.listen(
                source,
                timeout=timeout,
                phrase_time_limit=phrase_limit,
            )

        if engine == "vosk":
            assert vosk_model is not None
            model = _get_vosk_model(vosk_model)
            raw = recognizer.recognize_vosk(audio, model)
            data = json.loads(raw) if raw else {}
            text = (data.get("text") or "").strip()
            if not text:
                return {"ok": False, "error": "Anlasilamadi, tekrar deneyin"}
            return {"ok": True, "text": text, "engine": "vosk"}

        text = recognizer.recognize_google(audio, language=language)
        return {"ok": True, "text": text.strip(), "engine": "google"}
    except sr.WaitTimeoutError:
        return {"ok": False, "error": "Ses algilanmadi (zaman asimi)"}
    except sr.UnknownValueError:
        return {"ok": False, "error": "Anlasilamadi, tekrar deneyin"}
    except Exception as e:
        msg = str(e)
        if "pyaudio" in msg.lower() or "microphone" in msg.lower():
            msg += " — pip install pyaudio veya ses_kur.bat calistirin"
        if engine == "google" and ("connection" in msg.lower() or "network" in msg.lower()):
            msg += " — offline icin Vosk modeli kurun (stt_engine: vosk)"
        return {"ok": False, "error": msg}


def tts_available() -> bool:
    try:
        import pyttsx3  # noqa: F401

        return True
    except ImportError:
        return False


def _clean_for_speech(text: str) -> str:
    t = re.sub(r"\[DIR\]\s*", "", text)
    t = re.sub(r"[#*_`]", "", t)
    t = re.sub(r"https?://\S+", "link", t)
    t = re.sub(r"\s+", " ", t).strip()
    if len(t) > 800:
        t = t[:800] + "..."
    return t


def voice_status(cfg: dict | None = None) -> str:
    parts = []
    parts.append(f"Sesli yanit (TTS): {'hazir' if tts_available() else 'pyttsx3 eksik'}")
    if not _mic_available():
        parts.append("Sesli komut (STT): SpeechRecognition/pyaudio eksik")
        return "\n".join(parts)

    engine = _resolve_engine(cfg)
    if engine == "vosk":
        path = resolve_vosk_model_path(cfg)
        parts.append(f"Sesli komut (STT): yerel Vosk ({path})")
    elif (cfg or {}).get("stt_engine") == "vosk":
        parts.append("Sesli komut (STT): Vosk secili ama model bulunamadi")
    else:
        parts.append("Sesli komut (STT): Google (internet gerekir)")
        if offline_stt_ready(cfg):
            parts.append("  Not: Vosk modeli mevcut — stt_engine: auto ile otomatik kullanilir")
    return "\n".join(parts)
