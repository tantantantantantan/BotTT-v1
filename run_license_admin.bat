@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo ERROR: .venv not found. Run install.bat first.
    pause
    exit /b 1
)

rem Use the venv interpreter directly so the system Python is never used
".venv\Scripts\python.exe" -c "import PySide6, playwright, cryptography" 2>nul
if errorlevel 1 (
    echo ERROR: Required packages are missing in .venv
    echo Run install.bat again and check the messages for errors.
    pause
    exit /b 1
)

".venv\Scripts\python.exe" license_admin.py
pause
