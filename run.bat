@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"
set "CHECK=import sys, struct; sys.exit(not (sys.version_info[:2] == (3, 12) and struct.calcsize('P') == 8))"
if exist ".venv\Scripts\python.exe" goto check_venv
py -3.12-64 -c "%CHECK%" >nul 2>&1
if not errorlevel 1 (
    py -3.12-64 -m venv ".venv"
    if errorlevel 1 exit /b 1
    goto check_venv
)
set "PY312=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if exist "%PY312%" (
    "%PY312%" -c "%CHECK%" >nul 2>&1
    if not errorlevel 1 (
        "%PY312%" -m venv ".venv"
        if errorlevel 1 exit /b 1
        goto check_venv
    )
)
echo Python 3.12 x64 not found. Install it with the Windows Python Launcher.
exit /b 1
:check_venv
".venv\Scripts\python.exe" -c "%CHECK%"
if errorlevel 1 (
    echo The existing .venv is not Python 3.12 x64. Rename it and run again.
    exit /b 1
)
".venv\Scripts\python.exe" main.py %*
exit /b %errorlevel%
