@echo off
setlocal
cd /d "%~dp0"

echo.
echo ==========================================
echo   CL-Logs - Windows local start
echo ==========================================
echo.

if not exist ".venv\Scripts\python.exe" (
    echo Creating Python virtual environment...
    where py >nul 2>nul
    if not errorlevel 1 (
        py -3 -m venv .venv
    ) else (
        where python >nul 2>nul
        if not errorlevel 1 (
            python -m venv .venv
        ) else (
            echo ERROR: Python was not found. Install Python 3.12 or newer.
            pause
            exit /b 1
        )
    )
    if errorlevel 1 (
        echo ERROR: Could not create .venv.
        pause
        exit /b 1
    )
)

".venv\Scripts\python.exe" -c "import sys; print('Using Python', sys.version); raise SystemExit(0 if sys.version_info >= (3,12) else 1)"
if errorlevel 1 (
    echo ERROR: Python 3.12 or newer is required. Install it and recreate .venv.
    pause
    exit /b 1
)

echo.
echo [1/3] Checking and installing Python dependencies...
".venv\Scripts\python.exe" -m ensurepip --upgrade
if errorlevel 1 (
    echo ERROR: pip is unavailable. Re-run setup_local_windows.bat.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" scripts\ensure_windows_deps.py
if errorlevel 1 (
    echo.
    echo ERROR: dependency check/install failed.
    echo See windows_install.log in this folder.
    pause
    exit /b 1
)

if not exist "server_config.env" (
    echo.
    echo Creating local configuration template...
    copy "server_config.local.env.example" "server_config.env" >nul
    echo Edit server_config.env now. Do not share that file: it contains secrets.
    notepad "server_config.env"
)

echo.
echo [2/3] Checking local configuration and SQLite path...
".venv\Scripts\python.exe" scripts\check_config.py
if errorlevel 1 (
    echo.
    echo ERROR: configuration check failed. Fix server_config.env and retry.
    pause
    exit /b 1
)

echo.
echo [3/3] Starting CL-Logs on http://127.0.0.1:8042
echo Keep this window open while using the desktop client.
echo Stop the local backend with Ctrl+C.
echo.
".venv\Scripts\python.exe" run_local.py
if errorlevel 1 (
    echo.
    echo ERROR: backend stopped with an error. Read the traceback above.
)
pause
