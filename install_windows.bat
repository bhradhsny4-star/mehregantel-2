@echo off
setlocal
cd /d "%~dp0"
title Mehregan Tel - Installer

echo ============================================
echo       MEHREGAN TEL - INSTALLER
echo ============================================
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 -m venv .venv
) else (
  python -m venv .venv
)
if not exist ".venv\Scripts\python.exe" (
  echo ERROR: Python 3 was not found or virtual environment creation failed.
  echo Install Python 3.11 or newer and enable Add Python to PATH.
  pause
  exit /b 1
)
.venv\Scripts\python.exe -m pip install --upgrade pip
if errorlevel 1 goto failed
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto failed

echo.
echo INSTALLATION COMPLETED.
echo Now double-click run_windows.bat
echo.
pause
exit /b 0
:failed
echo.
echo INSTALLATION FAILED. Check your internet connection and Python installation.
pause
exit /b 1
