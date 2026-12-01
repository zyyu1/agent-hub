@echo off
REM agent-hub: Codex with its own CODEX_HOME, so the Codex desktop app's login
REM (in %USERPROFILE%\.codex) is never read or changed.
REM First time only, log in inside that folder:
REM   set CODEX_HOME=%USERPROFILE%\.agent-hub\codex
REM   codex login --device-auth
cd /d "%~dp0.."

REM Auto-create venv and install deps on first run
if not exist ".venv" (
    python -m venv .venv
    .venv\Scripts\pip install -q -r requirements.txt >nul 2>nul
)
call .venv\Scripts\activate.bat

set "CODEX_HOME=%USERPROFILE%\.agent-hub\codex"
if not exist "%CODEX_HOME%" mkdir "%CODEX_HOME%"

where codex >nul 2>&1
if %errorlevel% neq 0 (
    echo.
    echo   Error: "codex" was not found on PATH. Install it with: npm install -g @openai/codex
    echo.
    pause
    exit /b 1
)

if not exist "%CODEX_HOME%\auth.json" (
    echo.
    echo   Codex is not logged in for agent-hub yet. Run these two lines once, then start again:
    echo     set CODEX_HOME=%USERPROFILE%\.agent-hub\codex
    echo     codex login --device-auth
    echo   This login is separate from the Codex desktop app.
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

python wrapper.py codex
if %errorlevel% neq 0 (
    echo.
    echo   Agent exited unexpectedly. Check the output above.
    pause
)
