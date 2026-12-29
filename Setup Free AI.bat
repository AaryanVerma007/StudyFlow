@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" setup_local_ai.py
    ".venv\Scripts\python.exe" setup_search.py
) else (
    python setup_local_ai.py
    python setup_search.py
)
pause
