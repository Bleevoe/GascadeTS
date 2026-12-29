@echo off
setlocal
title GascadeTS - Live Warframe log
cd /d "%~dp0"
"C:\Program Files\LibreOffice\program\python.exe" -u "%~dp0start_local.py"
pause
