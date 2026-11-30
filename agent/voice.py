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

# Zira/David/Hazel Ingilizce; eski kod "zira"yi Turkce sanip acilista Ingilizce konusuyordu.
_EN_VOICE_MARKERS = (
    "zira",
    "david",
    "mark",
    "hazel",
    "susan",
    "richard",
    "george",
    "en-us",
    "en_us",
    "en-gb",
    "en_gb",
)
_TR_VOICE_MARKERS = ("tolga", "turk", "tr-tr", "tr_tr", "trtr", "041f")
_TR_LCID = 1055
_ONECORE_CAT = r"HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Speech_OneCore\Voices"
_ONECORE_REG = r"SOFTWARE\Microsoft\Speech_OneCore\Voices\Tokens"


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


def _voice_blob(voice: object) -> str:
    langs = getattr(voice, "languages", None) or []
    lang_s = " ".join(str(x) for x in langs)
    return f"{getattr(voice, 'name', '')} {getattr(voice, 'id', '')} {lang_s}".lower()


def _langs_are_turkish(langs: object) -> bool:
    items = langs if isinstance(langs, (list, tuple)) else ()
    for item in items:
        if item in (_TR_LCID, 0x041F):
            return True
        if isinstance(item, (bytes, bytearray)) and len(item) >= 2:
            if int.from_bytes(item[:2], "little") == _TR_LCID:
                return True
        text = str(item).lower().replace("_", "-")
        if text in {"tr", "tr-tr"} or text.startswith("tr-"):
            return True
    return False


def _is_turkish_voice_blob(blob: str) -> bool:
    compact = blob.lower().replace("-", "").replace("_", "")
    return any(m.replace("-", "").replace("_", "") in compact for m in _TR_VOICE_MARKERS)


def _is_english_voice_blob(blob: str) -> bool:
    compact = blob.lower().replace("-", "").replace("_", "")
    return any(m.replace("-", "").replace("_", "") in compact for m in _EN_VOICE_MARKERS)


def pick_tts_voice(voices: list, lang: str = "tr-TR") -> str | None:
    """Masaustu SAPI Turkce sesi sec. Microsoft Zira Ingilizcedir, asla secilmez."""
    if not (lang or "tr-TR").lower().startswith("tr"):
        return None
    turkish: list[object] = []
    for voice in voices or []:
        blob = _voice_blob(voice)
        langs = getattr(voice, "languages", None)
        is_tr = _is_turkish_voice_blob(blob) or _langs_are_turkish(langs)
        if _is_english_voice_blob(blob) and not is_tr:
            continue
        if is_tr:
            turkish.append(voice)
    if not turkish:
        return None
    for voice in turkish:
        if "tolga" in _voice_blob(voice):
            return getattr(voice, "id", None)
    return getattr(turkish[0], "id", None)


def list_onecore_voice_names() -> list[str]:
    try:
        import winreg

        key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _ONECORE_REG)
    except OSError:
        return []
    names: list[str] = []
    i = 0
    while True:
        try:
            names.append(winreg.EnumKey(key, i))
        except OSError:
            break
        i += 1
    try:
        winreg.CloseKey(key)
    except OSError:
        pass
    return names


def onecore_turkish_available() -> bool:
    return any(_is_turkish_voice_blob(name) for name in list_onecore_voice_names())


def _coinitialize() -> None:
    try:
        import pythoncom

        pythoncom.CoInitialize()
        return
    except Exception:
        pass
    try:
        import comtypes

        comtypes.CoInitialize()
    except Exception:
        pass


def _sapi_rate(rate: int) -> int:
    return max(-10, min(10, int((rate - 175) / 15)))


def _iter_onecore_tokens():
    try:
        import comtypes.client

        cat = comtypes.client.CreateObject("SAPI.SpObjectTokenCategory")
        cat.SetId(_ONECORE_CAT, False)
        tokens = cat.EnumerateTokens()
        for i in range(tokens.Count):
            yield tokens.Item(i)
        return
    except Exception:
        pass
    try:
        import win32com.client

        cat = win32com.client.Dispatch("SAPI.SpObjectTokenCategory")
        cat.SetId(_ONECORE_CAT, False)
        tokens = cat.EnumerateTokens()
        for i in range(tokens.Count):
            yield tokens.Item(i)
    except Exception:
        return


def _pick_onecore_turkish_token():
    picked = None
    for token in _iter_onecore_tokens():
        try:
            blob = f"{token.GetDescription()} {token.Id}"
        except Exception:
            continue
        if not _is_turkish_voice_blob(blob):
            continue
        if "tolga" in blob.lower():
            return token
        picked = picked or token
    return picked


def _speak_sapi_token(token: object, text: str, rate: int) -> bool:
    spoken = text[:2500]
    sapi_rate = _sapi_rate(rate)
    try:
        import comtypes.client

        speaker = comtypes.client.CreateObject("SAPI.SpVoice")
        speaker.Voice = token
        speaker.Rate = sapi_rate
        speaker.Speak(spoken)
        return True
    except Exception:
        pass
    try:
        import win32com.client

        speaker = win32com.client.Dispatch("SAPI.SpVoice")
        speaker.Voice = token
        speaker.Rate = sapi_rate
        speaker.Speak(spoken)
        return True
    except Exception:
        return False


def _tts_say(clean: str, rate: int, lang: str = "tr-TR") -> bool:
    want_tr = (lang or "tr-TR").lower().startswith("tr")
    with _tts_lock:
        _speaking.set()
        try:
            if want_tr:
                _coinitialize()
                token = _pick_onecore_turkish_token()
                if token and _speak_sapi_token(token, clean, rate):
                    return True
            try:
                import pyttsx3
            except ImportError:
                return False
            engine = pyttsx3.init()
            engine.setProperty("rate", rate)
            voice_id = pick_tts_voice(engine.getProperty("voices") or [], lang=lang)
            if want_tr and not voice_id:
                # Ingilizce Zira ile Turkce okutma.
                return False
            if voice_id:
                engine.setProperty("voice", voice_id)
            engine.say(clean[:2500])
            engine.runAndWait()
            return True
        finally:
            _speaking.clear()
    return False


def speak(text: str, rate: int = 175) -> dict:
    """Sesli yanit — OneCore Tolga veya yerel SAPI."""
    if not tts_available():
        return {"ok": False, "error": "TTS yok: Turkce ses (OneCore Tolga veya SAPI) gerekli"}

    clean = _clean_for_speech(text)
    if not clean:
        return {"ok": False, "error": "Okunacak metin yok"}

    threading.Thread(target=_tts_say, args=(clean, rate), daemon=True).start()
    return {"ok": True, "spoken_chars": len(clean)}


def speak_sync(text: str, rate: int = 175) -> dict:
    """TTS bitene kadar bekler (sesli onay)."""
    if not tts_available():
        return {"ok": False, "error": "TTS yok: Turkce ses (OneCore Tolga veya SAPI) gerekli"}

    clean = _clean_for_speech(text)
    if not clean:
        return {"ok": False, "error": "Okunacak metin yok"}
    if not _tts_say(clean, rate):
        return {"ok": False, "error": "Turkce TTS sesi yok; Ingilizce sesle okutulmadi"}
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


_tr_tts_ready: bool | None = None


def reset_tts_cache() -> None:
    global _tr_tts_ready
    _tr_tts_ready = None


def tts_available() -> bool:
    """Turkce okuyabilecek bir ses var mi (OneCore Tolga veya SAPI TR)."""
    global _tr_tts_ready
    if _tr_tts_ready is not None:
        return _tr_tts_ready
    if onecore_turkish_available():
        _tr_tts_ready = True
        return True
    try:
        import pyttsx3

        engine = pyttsx3.init()
        _tr_tts_ready = pick_tts_voice(engine.getProperty("voices") or []) is not None
    except Exception:
        _tr_tts_ready = False
    return _tr_tts_ready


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
    if onecore_turkish_available():
        parts.append("Sesli yanit (TTS): Microsoft Tolga (OneCore, Turkce)")
    else:
        parts.append(
            f"Sesli yanit (TTS): {'hazir' if tts_available() else 'Turkce ses yok (pyttsx3/OneCore)'}"
        )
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
