@echo off
title PC Agent — Ses Paketleri
cd /d "%~dp0"
echo Sesli komut ve sesli yanit paketleri kuruluyor...
python -m pip install -q pyttsx3 SpeechRecognition vosk ddgs
echo.
echo Offline STT icin Vosk Turkce modeli indirin:
echo   https://alphacephei.com/vosk/models
echo   models\vosk-tr klasorune cikartin (ornek: vosk-model-small-tr-0.3)
echo.
echo PyAudio (mikrofon) kuruluyor...
python -m pip install -q pyaudio 2>nul
if errorlevel 1 (
    echo PyAudio pip ile kurulamadi, pipwin deneniyor...
    python -m pip install -q pipwin
    python -m pip install -q pipwin
    pipwin install pyaudio 2>nul
)
echo.
python -c "import sys; sys.path.insert(0,r'.'); from agent.voice import voice_status; print(voice_status())"
echo.
pause
