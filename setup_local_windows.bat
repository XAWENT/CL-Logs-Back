@echo off
setlocal
cd /d "%~dp0"

echo.
echo ==========================================
echo   CL-Logs - local Windows setup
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
echo Installing and checking all required dependencies...
".venv\Scripts\python.exe" -m ensurepip --upgrade
if errorlevel 1 (
    echo ERROR: pip is unavailable in this Python environment.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" scripts\ensure_windows_deps.py
if errorlevel 1 (
    echo.
    echo ERROR: Dependency installation failed. See windows_install.log.
    pause
    exit /b 1
)

if not exist "server_config.env" (
    copy "server_config.local.env.example" "server_config.env" >nul
    echo Created server_config.env from the local example.
) else (
    echo Existing server_config.env was preserved.
)

if not exist "%LOCALAPPDATA%\CL-Logs\data" mkdir "%LOCALAPPDATA%\CL-Logs\data"

echo.
echo Generate APP_SECRET:
echo   python -c "import secrets; print(secrets.token_urlsafe(48))"
echo.
echo Generate DATA_ENCRYPTION_KEY:
echo   python -c "import secrets,base64; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())"
echo.
echo Now edit server_config.env: set both keys, SMTP_EMAIL, SMTP_USERNAME and SMTP_PASSWORD.
echo For x4went@yandex.ru, SMTP_USERNAME is x4went.
echo SMTP_PASSWORD must be a Yandex Mail app password.
echo Data will be stored under %%LOCALAPPDATA%%\CL-Logs\data.
echo.
notepad "server_config.env"

echo.
echo Setup finished. Run start_local_windows.bat.
pause
