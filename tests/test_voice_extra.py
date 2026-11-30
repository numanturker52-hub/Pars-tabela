import sys
import types
from unittest.mock import MagicMock, patch

from agent.voice import (
    _clean_for_speech,
    _get_vosk_model,
    listen,
    speak,
    stt_available,
    tts_available,
    voice_status,
)


def _fake_sr_module(*, google_text="merhaba", vosk_json='{"text":"lokal"}', listen_exc=None):
    mod = types.ModuleType("speech_recognition")

    class WaitTimeoutError(Exception):
        pass

    class UnknownValueError(Exception):
        pass

    class Recognizer:
        def __init__(self):
            self.dynamic_energy_threshold = False

        def adjust_for_ambient_noise(self, source, duration=0.5):
            return None

        def listen(self, source, timeout=10, phrase_time_limit=15):
            if listen_exc:
                raise listen_exc
            return "audio"

        def recognize_google(self, audio, language="tr-TR"):
            return google_text

        def recognize_vosk(self, audio, model):
            return vosk_json

    class Microphone:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    mod.WaitTimeoutError = WaitTimeoutError
    mod.UnknownValueError = UnknownValueError
    mod.Recognizer = Recognizer
    mod.Microphone = Microphone
    return mod


def test_clean_for_speech():
    text = _clean_for_speech("[DIR] hello **world** https://example.com/page")
    assert "hello" in text
    assert "http" not in text
    assert "[DIR]" not in text


def test_clean_for_speech_truncates():
    text = _clean_for_speech("a" * 2000)
    assert text.endswith("...")
    assert len(text) < 900


@patch("agent.voice._mic_available", return_value=True)
@patch("agent.voice.vosk_available", return_value=False)
def test_stt_available_google_fallback(_v, _m, cfg):
    assert stt_available(cfg) is True


@patch("agent.voice._mic_available", return_value=False)
def test_stt_unavailable_without_mic(_m, cfg):
    assert stt_available(cfg) is False


@patch("agent.voice.tts_available", return_value=True)
def test_voice_status_basic(_tts, cfg):
    with patch("agent.voice._mic_available", return_value=True):
        status = voice_status(cfg)
    assert "TTS" in status or "Sesli" in status


@patch("agent.voice.tts_available", return_value=False)
@patch("agent.voice._mic_available", return_value=False)
def test_voice_status_no_mic(_m, _tts, cfg):
    status = voice_status(cfg)
    assert "pyttsx3" in status or "SpeechRecognition" in status


@patch("agent.voice.tts_available", return_value=True)
@patch("agent.voice._mic_available", return_value=True)
def test_voice_status_vosk_selected_missing(_m, _tts, cfg, tmp_path):
    cfg["stt_engine"] = "vosk"
    cfg["vosk_model_path"] = str(tmp_path / "yok")
    with patch("agent.voice.vosk_available", return_value=True):
        status = voice_status(cfg)
    assert "model bulunamadi" in status or "Vosk" in status


def test_tts_available_callable():
    assert isinstance(tts_available(), bool)


def test_speak_empty():
    assert speak("   ")["ok"] is False


def test_speak_sync_empty():
    from agent.voice import speak_sync

    assert speak_sync("   ")["ok"] is False


def test_speak_without_pyttsx3():
    from agent.voice import reset_tts_cache

    reset_tts_cache()
    with (
        patch("agent.voice.onecore_turkish_available", return_value=False),
        patch("agent.voice.pick_tts_voice", return_value=None),
    ):
        r = speak("merhaba")
    assert r["ok"] is False
    assert "TTS" in r["error"] or "Turkce" in r["error"] or "pyttsx3" in r["error"]


@patch("agent.voice.tts_available", return_value=True)
@patch("agent.voice._tts_lock")
def test_speak_starts_thread(_lock, _tts):
    with patch("threading.Thread") as mock_thread:
        mock_thread.return_value = MagicMock()
        r = speak("merhaba")
        assert r["ok"] is True
        mock_thread.assert_called_once()


def test_speak_sync_silent_without_turkish_voice():
    from agent.voice import reset_tts_cache, speak_sync

    reset_tts_cache()
    with (
        patch("agent.voice.onecore_turkish_available", return_value=True),
        patch("agent.voice.tts_available", return_value=True),
        patch("agent.voice._tts_say", return_value=False),
    ):
        r = speak_sync("merhaba")
    assert r["ok"] is False
    assert "Turkce" in r["error"] or "TTS" in r["error"]


def test_listen_without_speech_recognition(cfg):
    import builtins

    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "speech_recognition":
            raise ImportError("missing")
        return real_import(name, *args, **kwargs)

    with patch("builtins.__import__", side_effect=fake_import):
        r = listen(cfg=cfg)
    assert r["ok"] is False
    assert "speech_recognition" in r["error"]


def test_listen_vosk_missing_model(cfg, tmp_path):
    cfg["stt_engine"] = "vosk"
    cfg["vosk_model_path"] = str(tmp_path / "missing")
    with (
        patch("agent.voice.vosk_available", return_value=True),
        patch("agent.voice._mic_available", return_value=True),
    ):
        r = listen(cfg=cfg)
    assert r["ok"] is False
    assert "model" in r["error"].lower() or "Vosk" in r["error"]


def test_listen_vosk_package_missing(cfg, tmp_path):
    model_dir = tmp_path / "vosk-tr"
    (model_dir / "am").mkdir(parents=True)
    cfg["stt_engine"] = "vosk"
    cfg["vosk_model_path"] = str(model_dir)
    with (
        patch("agent.voice.vosk_available", return_value=False),
        patch("agent.voice._mic_available", return_value=True),
    ):
        r = listen(cfg=cfg)
    assert r["ok"] is False
    assert "vosk" in r["error"].lower()


def test_listen_google_success(cfg):
    cfg["stt_engine"] = "google"
    fake = _fake_sr_module(google_text="  komut  ")
    with patch.dict(sys.modules, {"speech_recognition": fake}):
        r = listen(cfg=cfg)
    assert r["ok"] is True
    assert r["text"] == "komut"
    assert r["engine"] == "google"


def test_listen_vosk_success(cfg, tmp_path):
    model_dir = tmp_path / "vosk-tr"
    (model_dir / "conf").mkdir(parents=True)
    cfg["stt_engine"] = "vosk"
    cfg["vosk_model_path"] = str(model_dir)
    fake = _fake_sr_module(vosk_json='{"text":" ac lambayi "}')
    with (
        patch("agent.voice.vosk_available", return_value=True),
        patch("agent.voice._get_vosk_model", return_value=MagicMock()),
        patch.dict(sys.modules, {"speech_recognition": fake}),
    ):
        r = listen(cfg=cfg)
    assert r["ok"] is True
    assert r["engine"] == "vosk"
    assert "lambayi" in r["text"]


def test_listen_vosk_empty_text(cfg, tmp_path):
    model_dir = tmp_path / "vosk-tr"
    (model_dir / "graph").mkdir(parents=True)
    cfg["stt_engine"] = "vosk"
    cfg["vosk_model_path"] = str(model_dir)
    fake = _fake_sr_module(vosk_json='{"text":""}')
    with (
        patch("agent.voice.vosk_available", return_value=True),
        patch("agent.voice._get_vosk_model", return_value=MagicMock()),
        patch.dict(sys.modules, {"speech_recognition": fake}),
    ):
        r = listen(cfg=cfg)
    assert r["ok"] is False
    assert "Anlasilamadi" in r["error"]


def test_listen_timeout(cfg):
    cfg["stt_engine"] = "google"
    import speech_recognition as real_sr

    fake = _fake_sr_module(listen_exc=real_sr.WaitTimeoutError())
    with patch.dict(sys.modules, {"speech_recognition": fake}):
        # except sr.WaitTimeoutError gercek sinifi bekler
        fake.WaitTimeoutError = real_sr.WaitTimeoutError
        r = listen(cfg=cfg)
    assert r["ok"] is False
    assert "zaman asimi" in r["error"].lower()


def test_listen_unknown_value(cfg):
    cfg["stt_engine"] = "google"
    import speech_recognition as real_sr

    fake = _fake_sr_module()
    fake.UnknownValueError = real_sr.UnknownValueError

    class BadRecognizer(fake.Recognizer):
        def recognize_google(self, audio, language="tr-TR"):
            raise real_sr.UnknownValueError()

    fake.Recognizer = BadRecognizer
    with patch.dict(sys.modules, {"speech_recognition": fake}):
        r = listen(cfg=cfg)
    assert r["ok"] is False
    assert "Anlasilamadi" in r["error"]


def test_listen_microphone_error_hint(cfg):
    cfg["stt_engine"] = "google"
    fake = _fake_sr_module(listen_exc=RuntimeError("No Default Input Device Available microphone"))
    with patch.dict(sys.modules, {"speech_recognition": fake}):
        r = listen(cfg=cfg)
    assert r["ok"] is False
    assert "pyaudio" in r["error"].lower() or "ses_kur" in r["error"]


def test_listen_google_network_hint(cfg):
    cfg["stt_engine"] = "google"
    fake = _fake_sr_module()

    class BadRecognizer(fake.Recognizer):
        def recognize_google(self, audio, language="tr-TR"):
            raise ConnectionError("network down")

    fake.Recognizer = BadRecognizer
    with patch.dict(sys.modules, {"speech_recognition": fake}):
        r = listen(cfg=cfg)
    assert r["ok"] is False
    assert "Vosk" in r["error"] or "offline" in r["error"].lower()


def test_get_vosk_model_caches(tmp_path):
    import agent.voice as voice_mod

    voice_mod._vosk_model = None
    voice_mod._vosk_model_path = None
    model_dir = tmp_path / "m"
    model_dir.mkdir()
    fake_model = MagicMock()
    fake_vosk = types.ModuleType("vosk")
    fake_vosk.Model = MagicMock(return_value=fake_model)
    with patch.dict(sys.modules, {"vosk": fake_vosk}):
        a = _get_vosk_model(model_dir)
        b = _get_vosk_model(model_dir)
    assert a is b
    fake_vosk.Model.assert_called_once()
