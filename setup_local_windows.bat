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
    py -3 -m venv .venv
    if errorlevel 1 (
        echo ERROR: Could not create .venv.
        echo Install Python 3.12 or newer and enable the Python Launcher.
        pause
        exit /b 1
    )
)

echo Installing Python dependencies...
".venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 (
    echo ERROR: pip upgrade failed.
    pause
    exit /b 1
)

".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
    echo ERROR: dependency installation failed.
    pause
    exit /b 1
)

if not exist "server_config.env" (
    copy "server_config.local.env.example" "server_config.env" >nul
    echo Created server_config.env from the local example.
) else (
    echo Existing server_config.env was preserved.
)

if not exist "data-local" mkdir "data-local"

echo.
echo Generate APP_SECRET:
echo   py -3 -c "import secrets; print(secrets.token_urlsafe(48))"
echo.
echo Generate DATA_ENCRYPTION_KEY:
echo   py -3 -c "import secrets,base64; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())"
echo.
echo Now edit server_config.env: set both keys, SMTP_EMAIL and SMTP_PASSWORD.
echo SMTP_PASSWORD must be a Yandex Mail app password.
echo.
notepad "server_config.env"

echo.
echo Setup finished. After saving server_config.env run start_local_windows.bat.
pause
