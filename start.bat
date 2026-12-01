@echo off
REM Windows 启动 AgentNexus 看板（端口 8766）
chcp 65001 >nul
set PYTHONUTF8=1
REM DeepSeek 托管成员（dsh headless）配置
set DSH_CLI=%APPDATA%\npm\node_modules\@deepseek-ai\dsh\lib\bin.js
set DSH_PROFILE_TEMPLATE=agentnexus-dsh
set DSH_PROVIDER=deepseek-official
set DSH_DEFAULT_MODEL=deepseek-flash
cd /d "%~dp0"
start "" http://localhost:8766
python server.py 8766
