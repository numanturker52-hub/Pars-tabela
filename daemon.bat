@echo off
cd /d "%~dp0"
wscript.exe //nologo "%~dp0daemon_hidden.vbs"
