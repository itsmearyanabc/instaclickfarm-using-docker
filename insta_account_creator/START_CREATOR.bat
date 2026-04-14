@echo off
echo ============================================================
echo   InstaCreator - Account Factory v1.0
echo   Completely separate from main farm
echo ============================================================
echo.

cd /d "%~dp0"

echo [1/3] Checking dependencies...
python -c "import fastapi, uvicorn, selenium, requests" >nul 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo [!] Installing dependencies...
    pip install -r requirements.txt
    pip install webdriver-manager
) else (
    echo [OK] Dependencies OK.
)

echo [2/3] Creating data folder...
if not exist "data" mkdir "data"

echo [3/3] Launching Account Creator...
echo.
echo Dashboard: http://localhost:8001/dashboard
echo Press Ctrl+C to stop.
echo.
python app.py
pause
