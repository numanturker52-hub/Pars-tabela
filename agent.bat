@echo off
chcp 65001 >nul
cd /d "%~dp0"

if "%~1"=="--cli" (
    shift
    set PYTHONIOENCODING=utf-8
    python agent.py %*
    exit /b
)

if not "%~1"=="" (
    set PYTHONIOENCODING=utf-8
    python agent.py %*
    exit /b
)

REM Grafik arayuz: Ollama acilir, pencere kapaninca Ollama da kapanir (biz baslattiysak)
pythonw launcher.py
