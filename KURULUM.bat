@echo off
chcp 65001 >nul
title PC Agent — Hizli Kurulum
cd /d "%~dp0"

echo.
echo  ╔══════════════════════════════════════╗
echo  ║       PC AGENT — HIZLI KURULUM       ║
echo  ╚══════════════════════════════════════╝
echo.

echo [1/4] Python paketleri kuruluyor...
python -m pip install -q -r requirements.txt
if errorlevel 1 ( echo HATA: pip basarisiz & pause & exit /b 1 )

echo [2/4] SQL veritabani hazirlaniyor...
python -c "from agent.config import load_config; from agent.db.database import Database; c=load_config(); Database(c['database']); print('DB OK')"
if errorlevel 1 ( echo HATA: veritabani & pause & exit /b 1 )

echo [3/4] Masaustu kisayollari...
cscript //Nologo "%~dp0kisayol_olustur.vbs"

echo [4/4] Windows baslangicina zamanlayici ekleniyor (gorunmez)...
copy /Y "%~dp0daemon_hidden.vbs" "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\PC Agent Zamanlayici.vbs" >nul
if exist "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\PC Agent Zamanlayici.bat" del /q "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\PC Agent Zamanlayici.bat"

echo.
echo  ══════════════════════════════════════
echo   KURULUM TAMAM
echo  ══════════════════════════════════════
echo.
echo   Veritabani : %~dp0agent.db
echo   Talimat    : Masaustu ^> PC Agent.lnk
echo   Zamanlayici: Oturum acilinca otomatik baslar
echo.
echo   Ollama (dogal dil) icin: ollama_kur.bat calistirin
echo.
python status.py
echo.
pause
