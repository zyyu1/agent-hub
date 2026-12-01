@echo off
REM agent-hub: DeepSeek (official API) as the group Manager.
REM Requires the user environment variable DEEPSEEK_API_KEY.
cd /d "%~dp0.."

REM Auto-create venv and install deps on first run
if not exist ".venv" (
    python -m venv .venv
    .venv\Scripts\pip install -q -r requirements.txt >nul 2>nul
)
call .venv\Scripts\activate.bat

if "%DEEPSEEK_API_KEY%"=="" (
    echo.
    echo   Error: DEEPSEEK_API_KEY is not set.
    echo   Create a key at https://platform.deepseek.com and add it as a user environment variable,
    echo   then open a new window and run this again.
    echo.
    pause
    exit /b 1
)

REM Start server if not already running, then wait for it
python -c "import socket; socket.create_connection(('127.0.0.1', 8300), 1)" >nul 2>&1
if %errorlevel% neq 0 (
    start "agentchattr server" cmd /c "python run.py"
)
:wait_server
python -c "import socket; socket.create_connection(('127.0.0.1', 8300), 1)" >nul 2>&1
if %errorlevel% neq 0 (
    timeout /t 1 /nobreak >nul
    goto :wait_server
)

python wrapper_api.py deepseek
if %errorlevel% neq 0 (
    echo.
    echo   Agent exited unexpectedly. Check the output above.
    pause
)
