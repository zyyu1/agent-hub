@echo off
REM Windows 版 agentnexus CLI 包装：把 tools 目录加进 PATH 后可直接用 agentnexus 命令
set PYTHONUTF8=1
python "%~dp0agentnexus" %*
