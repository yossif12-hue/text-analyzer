@echo off
setlocal
cd /d "%~dp0"
echo ============================================
echo  Text Analyzer - first-time setup (Windows)
echo ============================================

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (
  where python >nul 2>nul && set "PY=python"
)
if not defined PY (
  echo [ERROR] Python 3.9+ was not found.
  echo Install it from https://www.python.org/downloads/ and tick "Add python.exe to PATH".
  pause
  exit /b 1
)

%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)"
if errorlevel 1 (
  echo [ERROR] Python 3.9 or newer is required.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo Creating virtual environment...
  %PY% -m venv .venv
  if errorlevel 1 (
    echo [ERROR] Could not create the virtual environment.
    pause
    exit /b 1
  )
)

echo Installing dependencies...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements-dev.txt
if errorlevel 1 (
  echo [ERROR] Dependency installation failed. Check your internet connection.
  pause
  exit /b 1
)

echo Verifying installation...
".venv\Scripts\python.exe" -c "from app.analyzer import analyze; r = analyze('Setup works great!'); print('OK - language:', r['language']['code'])"
if errorlevel 1 (
  echo [ERROR] Verification failed.
  pause
  exit /b 1
)

echo.
echo Setup finished. Double-click run.bat to start the app.
pause
