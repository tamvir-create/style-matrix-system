@echo off
setlocal
cd /d "%~dp0"
title Style Matrix System - Setup
echo ============================================================
echo   Style Matrix System - first-time setup
echo ============================================================
echo.

set "PY="
where py >nul 2>nul
if not errorlevel 1 set "PY=py -3"
if not defined PY (
  where python >nul 2>nul
  if not errorlevel 1 set "PY=python"
)
if not defined PY (
  echo [ERROR] Python was not found.
  echo Install Python 3.11 or 3.12 from https://www.python.org/downloads/windows/
  echo During installation tick "Add python.exe to PATH", then run setup.bat again.
  goto :fail
)

%PY% -c "import sys; sys.exit(0 if (3, 10) <= sys.version_info[:2] <= (3, 13) else 1)" >nul 2>nul
if errorlevel 1 (
  echo [WARNING] Your Python version is not 3.10 - 3.13. If packages fail to install,
  echo           install Python 3.12 from python.org, delete the .venv folder, run setup.bat again.
  echo.
)

echo [1/5] Creating the Python environment (.venv)...
if not exist ".venv\Scripts\python.exe" (
  %PY% -m venv .venv
  if errorlevel 1 goto :fail
)

echo [2/5] Installing required packages (needs internet, one time)...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto :fail

echo [3/5] Creating your settings file (.env)...
if not exist ".env" (
  copy ".env.example" ".env" >nul
  echo       .env created. Open it in Notepad to change the admin password.
) else (
  echo       .env already exists - kept as it is.
)

echo [4/5] Saving Tailwind CSS locally for offline use...
".venv\Scripts\python.exe" scripts\setup_assets.py

echo [5/5] Checking Ollama and the qwen3:0.6b model...
where ollama >nul 2>nul
if errorlevel 1 (
  echo       Ollama is not installed. Chatbot search still works without it.
  echo       For AI notes install it from https://ollama.com/download/windows
  echo       then run:  ollama pull qwen3:0.6b
) else (
  ollama pull qwen3:0.6b
)

echo.
echo Setup finished. Start the app by double-clicking run.bat
echo.
pause
exit /b 0

:fail
echo.
echo Setup stopped because of an error. See the Troubleshooting section in README.md
echo.
pause
exit /b 1
