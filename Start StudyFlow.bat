@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Creating the StudyFlow Python environment...
    python -m venv .venv || goto :fail
)
".venv\Scripts\python.exe" -c "import flask, dotenv, pymongo, pypdf, reportlab, olefile, defusedxml, PIL, argon2, pypdfium2, onnxruntime, numpy" >nul 2>&1
if errorlevel 1 (
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto :fail
)
".venv\Scripts\python.exe" launch.py
if errorlevel 1 goto :fail
exit /b 0
:fail
echo Startup failed. See README.md for setup instructions.
pause
exit /b 1
