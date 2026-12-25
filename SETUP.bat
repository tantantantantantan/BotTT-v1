@echo off
setlocal
cd /d "%~dp0"
title Ticket Assistant - Owner setup
if not exist "license_admin.py" (
  echo ERROR: Extract the whole ZIP first, then run SETUP.bat again.
  pause
  exit /b 1
)

py --version >nul 2>&1
if errorlevel 1 (
  echo Python is not installed. Installing it now...
  winget install -e --id Python.Python.3.13
  echo.
  echo When Python has finished installing, close this window and run SETUP.bat again.
  echo If it did not install, download it from https://www.python.org/downloads/
  pause
  exit /b 1
)

set "NOPAUSE=1"
echo [1/3] Installing required packages...
call install.bat
if errorlevel 1 goto :error

echo [2/3] Creating desktop icons...
set "TA_DIR=%CD%"
powershell -NoProfile -ExecutionPolicy Bypass -File "make_shortcuts.ps1"
if errorlevel 1 goto :error

echo [3/3] Building the customer program. This can take several minutes...
call build_release.bat
if errorlevel 1 (
  echo The license program is ready, but the customer ZIP was not built.
  echo Send a photo of the messages above, then run SETUP.bat again after it is fixed.
  start "" ".venv\Scripts\pythonw.exe" license_admin.py
  pause
  exit /b 1
)

echo.
echo ALL DONE. Use the "Ticket License" icon on the Desktop.
start "" ".venv\Scripts\pythonw.exe" license_admin.py
pause
exit /b 0
:error
echo.
echo SETUP FAILED. Send a photo of the messages above.
pause
exit /b 1
