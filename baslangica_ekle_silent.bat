@echo off
REM Eski .bat yerine VBS kullanin — konsol flasi olmaz
cd /d "%~dp0"
wscript.exe //nologo "%~dp0daemon_hidden.vbs"
