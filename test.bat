@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo Virtual environment not found - running setup first...
  call setup.bat
  if errorlevel 1 exit /b 1
)

".venv\Scripts\python.exe" -m pytest -v
pause
