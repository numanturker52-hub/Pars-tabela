@echo off
title Ollama Kurulum Yardimcisi
echo Ollama kuruluyor (winget)...
winget install Ollama.Ollama --accept-package-agreements --accept-source-agreements
echo.
echo Kurulum bitince yeni terminal acin ve calistirin:
echo   ollama pull llama3.2:3b
echo.
pause
