@echo off
setlocal
cd /d "%~dp0"
echo ========================================
echo Issue CUSTOMER license - owner only
echo ========================================
if not exist "owner_tools\private_key.pem" (
  echo ERROR: owner_tools\private_key.pem not found
  goto :error
)

set "TA_CUSTOMER="
set "TA_MACHINE="
set "TA_DAYS="
set /p "TA_CUSTOMER=Customer name: "
set /p "TA_MACHINE=Machine ID (XXXX-XXXX-XXXX-XXXX): "
set /p "TA_DAYS=Valid for how many days: "

py -c "import cryptography" 2>nul || py -m pip install cryptography
py issue_license.py
if errorlevel 1 goto :error
pause
exit /b 0
:error
echo.
echo LICENSE FAILED
pause
exit /b 1
