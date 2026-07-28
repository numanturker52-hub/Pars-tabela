@echo off
REM Windows baslangicina PC Agent zamanlayiciyi ekler
set AGENT=E:\Agent
set STARTUP=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup
set LINK=%STARTUP%\PC Agent Zamanlayici.bat

echo @echo off > "%LINK%"
echo cd /d "%AGENT%" >> "%LINK%"
echo wscript.exe //nologo "%AGENT%\daemon_hidden.vbs" >> "%LINK%"

echo Baslangica eklendi:
echo   %LINK%
echo.
echo Kaldirmak icin bu dosyayi silin.
pause
