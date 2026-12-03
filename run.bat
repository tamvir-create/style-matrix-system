@echo off
setlocal
cd /d "%~dp0"
title Style Matrix System

if not exist ".venv\Scripts\python.exe" (
  echo First run detected - running setup...
  call setup.bat
)
if not exist ".venv\Scripts\python.exe" exit /b 1
if not exist ".env" copy ".env.example" ".env" >nul

echo Starting Style Matrix System... keep this window open while people use it.
".venv\Scripts\python.exe" run.py
echo.
echo The server stopped. Scroll up to read the error message, if any.
pause
