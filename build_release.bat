@echo off
setlocal
cd /d "%~dp0"
echo ========================================
echo Ticket Assistant - CUSTOMER RELEASE build
echo ========================================
if not exist ".venv\Scripts\python.exe" py -m venv .venv
if not exist ".venv\Scripts\python.exe" (
  echo ERROR: could not create .venv
  goto :error
)
set "PY=.venv\Scripts\python.exe"
"%PY%" -m pip install -r requirements_build.txt
if errorlevel 1 goto :error

set "VER="
for /f %%v in ('call "%PY%" -c "from config.app_info import APP_VERSION; print(APP_VERSION)"') do set "VER=%%v"
if not defined VER goto :error

"%PY%" -m PyInstaller --noconfirm --clean --distpath build\release_dist TicketAssistant_release.spec
if errorlevel 1 goto :error

set "NAME=TicketAssistant_v%VER%"
set "OUT=release\%NAME%"
if exist "%OUT%" rmdir /s /q "%OUT%"
mkdir "%OUT%"
rem Only these files go to customers. No license and no owner tools.
copy /Y build\release_dist\TicketAssistant.exe "%OUT%\" >nul || goto :error
copy /Y run_chrome.bat "%OUT%\" >nul || goto :error
copy /Y customer\*.txt "%OUT%\" >nul || goto :error

powershell -NoProfile -Command "Compress-Archive -Force -Path '%OUT%' -DestinationPath 'release\%NAME%.zip'"
if errorlevel 1 goto :error
echo.
echo BUILD OK: release\%NAME%.zip
echo Send this ZIP to customers. Issue each license with make_customer_license.bat
if not defined NOPAUSE pause
exit /b 0
:error
echo.
echo BUILD FAILED
if not defined NOPAUSE pause
exit /b 1
