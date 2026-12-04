@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo ERROR: Run setup_local_windows.bat first.
    pause
    exit /b 1
)

if not exist "server_config.env" (
    echo ERROR: server_config.env is missing.
    echo Run setup_local_windows.bat first.
    pause
    exit /b 1
)

echo Checking local configuration...
".venv\Scripts\python.exe" scripts\check_config.py
if errorlevel 1 (
    echo.
    echo ERROR: Fix server_config.env and try again.
    pause
    exit /b 1
)

echo.
echo Starting CL-Logs on http://127.0.0.1:8042
echo Keep this window open while using the desktop client.
echo Stop the local backend with Ctrl+C.
echo.
".venv\Scripts\python.exe" run_local.py
pause
