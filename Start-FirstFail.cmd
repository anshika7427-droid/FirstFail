@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -m tools.launch
) else (
    python -m tools.launch
)
if errorlevel 1 pause
