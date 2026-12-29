@echo off
setlocal
cd /d "%~dp0"
".venv\Scripts\python.exe" link_workspace.py
pause
