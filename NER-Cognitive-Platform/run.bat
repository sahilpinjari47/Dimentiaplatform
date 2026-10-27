@echo off
setlocal
cd /d "%~dp0"
title NER Cognitive Platform
echo ==== NER Cognitive Platform ====

echo %CD% | findstr /I "OneDrive Dropbox \"Google Drive\"" >nul
if not errorlevel 1 (
  echo.
  echo [WARNING] This folder is inside OneDrive/Dropbox/Google Drive sync.
  echo Cloud-sync tools can briefly lock the database file while syncing,
  echo which can make "Create profile" or game results silently fail to save.
  echo If saving doesn't work, move this whole folder to your Desktop
  echo ^(outside any synced folder^) and run run.bat again from there.
  echo.
)

set PY=
py --version >nul 2>&1 && set PY=py
if not defined PY ( python --version >nul 2>&1 && set PY=python )
if not defined PY (
  echo.
  echo [ERROR] Python is not installed.
  echo Install Python 3.9+ from https://www.python.org/downloads/
  echo IMPORTANT: tick "Add python.exe to PATH" during installation, then run this file again.
  pause & exit /b 1
)

if not exist venv\Scripts\python.exe (
  echo Creating virtual environment ...
  %PY% -m venv venv || goto :err
)
echo Installing requirements (first time only, needs internet) ...
venv\Scripts\python.exe -m pip install -q --upgrade pip
venv\Scripts\python.exe -m pip install -q -r requirements.txt || goto :err

echo Starting server - the browser will open automatically ...
venv\Scripts\python.exe backend\app.py
if errorlevel 1 goto :err
pause & exit /b 0

:err
echo.
echo [ERROR] Something failed. Read the message above, or open logs\app.log
echo Common fix: check your internet connection, then run this file again.
pause & exit /b 1
