@echo off
REM Double-click to launch the live dashboard using the project's virtual env.
REM Uses the DEMO synthetic feed so it works with no broker. Change DEMO to MT5
REM or OANDA below once your real feed is configured.

cd /d "%~dp0"

if not exist "venv\Scripts\python.exe" (
    echo Virtual environment not found at venv\Scripts\python.exe
    echo Create it first:  python -m venv venv  ^&^&  venv\Scripts\python -m pip install -r requirements.txt
    pause
    exit /b 1
)

set DATA_SOURCE=DEMO
echo Starting dashboard ^(DATA_SOURCE=%DATA_SOURCE%^) ...
"venv\Scripts\python.exe" dashboard.py

echo.
echo Dashboard stopped.
pause
