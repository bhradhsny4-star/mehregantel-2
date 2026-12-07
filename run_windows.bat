@echo off
setlocal
cd /d "%~dp0"
title Mehregan Tel - Server
if not exist ".venv\Scripts\python.exe" (
  echo ERROR: Run install_windows.bat first.
  pause
  exit /b 1
)
start "" http://127.0.0.1:8000/admin
.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000
pause
