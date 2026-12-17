@echo off
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 (
  set "PYTHON=python"
) else (
  set "PYTHON=py -3"
)
%PYTHON% --version
if errorlevel 1 (
  echo Install Python 3.10 or newer from https://python.org and select Add Python to PATH.
  pause
  exit /b 1
)
%PYTHON% -m pip install -r requirements.txt
if errorlevel 1 (
  echo Dependency installation failed. Check internet connection and Python setup.
  pause
  exit /b 1
)
start "" http://localhost:8000
%PYTHON% server.py
pause
