@echo off
setlocal
cd /d "%~dp0"
where pythonw >nul 2>nul
if errorlevel 1 (
    echo Python 3 is required. Please install Python 3.10+ first.
    pause
    exit /b 1
)
start "" pythonw "%~dp0app.py"
