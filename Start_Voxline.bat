@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Creating a Python environment for Voxline...
    where py >nul 2>&1
    if errorlevel 1 (
        python -m venv .venv
    ) else (
        py -3 -m venv .venv
    )
    if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" -c "import fastapi, uvicorn, boto3, awscrt, pydantic" >nul 2>&1
if errorlevel 1 (
    echo Installing required Python packages...
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 goto failed
)
if not defined AWS_PROFILE (
    where aws >nul 2>&1
    if not errorlevel 1 (
        aws configure list-profiles 2>nul | findstr /L /X "voxline" >nul
        if not errorlevel 1 set "AWS_PROFILE=voxline"
    )
)
if defined AWS_PROFILE echo Using your selected AWS profile.
echo Open http://127.0.0.1:8000 in your browser once the server starts.
echo To stop the app, press Ctrl+C in this window.
".venv\Scripts\python.exe" app.py
if errorlevel 1 goto failed
exit /b 0

:failed
echo.
echo Setup or startup failed. Check Python 3.11+, internet access and the README.
pause
exit /b 1
