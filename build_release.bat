@echo off
setlocal
cd /d "%~dp0"
echo ========================================
echo Customer programs - build ZIP files
echo ========================================
if not exist ".venv\Scripts\python.exe" (
  echo ERROR: Run SETUP.bat first.
  goto :error
)
".venv\Scripts\python.exe" -m pip install -q -r requirements_build.txt
if errorlevel 1 goto :error
".venv\Scripts\python.exe" build_release.py
if errorlevel 1 goto :error
echo.
echo BUILD OK: see the release folder
if not defined NOPAUSE pause
exit /b 0
:error
echo.
echo BUILD FAILED
if not defined NOPAUSE pause
exit /b 1
