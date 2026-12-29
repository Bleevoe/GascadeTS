@echo off
setlocal
cd /d "%~dp0"

where py >nul 2>&1
if not errorlevel 1 (
    py -3 web_scanner.py %*
    goto finished
)
where python >nul 2>&1
if not errorlevel 1 (
    python web_scanner.py %*
    goto finished
)

echo Python 3.7 or newer is required.
echo Install Python from https://www.python.org/ and enable its PATH option.
:finished
pause


