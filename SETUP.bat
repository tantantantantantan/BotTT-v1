@echo off
setlocal
cd /d "%~dp0"
title Owner setup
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
echo [1/4] Installing required packages...
call install.bat
if errorlevel 1 goto :error

echo [2/4] Signing key: answer the window if one opens...
".venv\Scripts\python.exe" license_admin.py --key
if errorlevel 1 (
  echo The signing key was not set up. Run SETUP.bat again.
  pause
  exit /b 1
)

echo [3/4] Creating desktop icons...
set "TA_DIR=%CD%"
powershell -NoProfile -ExecutionPolicy Bypass -File "make_shortcuts.ps1"
if errorlevel 1 goto :error

echo [4/4] Building the customer programs. This can take several minutes...
call build_release.bat
if errorlevel 1 (
  echo The license program is ready, but the customer ZIP files were not built.
  echo Send a photo of the messages above, then run SETUP.bat again after it is fixed.
  start "" ".venv\Scripts\pythonw.exe" license_admin.py
  pause
  exit /b 1
)

echo.
echo ALL DONE. Use the "License Manager" icon on the Desktop.
start "" ".venv\Scripts\pythonw.exe" license_admin.py
pause
exit /b 0
:error
echo.
echo SETUP FAILED. Send a photo of the messages above.
pause
exit /b 1
