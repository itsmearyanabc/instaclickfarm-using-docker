@echo off
echo ============================================================
echo   InstaPy Pro - Click Farm Control Center (Local)
echo ============================================================
echo.
echo [1/3] Checking dependencies...
python -c "import fastapi, uvicorn, selenium, redis, psutil, webdriver_manager" >nul 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo [!] Missing dependencies. Running pip install...
    pip install -r requirements.txt
    pip install redis psutil webdriver_manager
) else (
    echo [OK] Dependencies verified.
)

echo [2/3] Initializing data folders...
if not exist "data" mkdir "data"
if not exist "logs" mkdir "logs"

echo [3/3] Starting Control Center...
echo.
echo Dashboard will be available at: http://localhost:8000/dashboard
echo Press Ctrl+C to stop the farm.
echo.
python backend.py
pause
