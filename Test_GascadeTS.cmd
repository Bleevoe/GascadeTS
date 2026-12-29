@echo off
setlocal
title GascadeTS - DEMO synthetic map
cd /d "%~dp0"
"C:\Program Files\LibreOffice\program\python.exe" -u "%~dp0start_local.py" --demo
pause
