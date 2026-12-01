@echo off
REM agent-hub: start the chat server and the whole team, each agent in its own window.
REM   DeepSeek = Manager (API), Claude Code = design, Codex = build.
REM Close an agent's window to take it offline.
cd /d "%~dp0.."

REM Auto-create venv and install deps on first run
if not exist ".venv" (
    python -m venv .venv
    .venv\Scripts\pip install -q -r requirements.txt >nul 2>nul
)
call .venv\Scripts\activate.bat

if not exist "..\workspace" mkdir "..\workspace"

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

start "agent-hub DeepSeek (Manager)" cmd /c "%~dp0start_deepseek.bat"
start "agent-hub Claude" cmd /c "%~dp0start_claude.bat"
start "agent-hub Codex" cmd /c "%~dp0start_codex_hub.bat"
start "" http://127.0.0.1:8300
echo.
echo   agent-hub is starting. Chat: http://127.0.0.1:8300
echo   Agents open in their own windows. Keep them open while you work.
echo.
pause
