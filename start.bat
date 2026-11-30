@echo off
REM Windows 启动 AgentNexus 看板（端口 8766）
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"
start "" http://localhost:8766
python server.py 8766
