@echo off
setlocal
cd /d "%~dp0"

echo ========================================
echo Ticket Assistant - Install
echo ========================================

py --version
if errorlevel 1 (
    echo ERROR: Python launcher "py" not found. Install Python from python.org
    echo and tick "Add python.exe to PATH" and "py launcher".
    if not defined NOPAUSE pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    py -m venv .venv
    if errorlevel 1 (
        echo ERROR: could not create .venv
        if not defined NOPAUSE pause
        exit /b 1
    )
)

".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
    echo.
    echo ERROR: package installation failed. See the messages above.
    if not defined NOPAUSE pause
    exit /b 1
)

".venv\Scripts\python.exe" -c "import PySide6, playwright, cryptography, requests; print(\"Packages OK\")"
if errorlevel 1 (
    echo ERROR: packages did not import correctly.
    if not defined NOPAUSE pause
    exit /b 1
)

echo.
echo Installation complete.
if not defined NOPAUSE pause
