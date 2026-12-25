@echo off
rem Starts the desktop app from the source code. Needs Python 3.12+ and Node.js 22+.
setlocal
cd /d "%~dp0"

echo [1/3] Building the interface
pushd frontend
call npm install --no-audit --no-fund --loglevel error || goto :failed
call npm run build || goto :failed
popd

echo [2/3] Checking Python packages
cd backend
if not exist ".venv-desktop\Scripts\python.exe" (
    python -m venv .venv-desktop || goto :failed
)
".venv-desktop\Scripts\python.exe" -m pip install -q --disable-pip-version-check -r requirements-desktop.txt || goto :failed

echo [3/3] Starting the app
start "" ".venv-desktop\Scripts\pythonw.exe" desktop.py --replace
exit /b 0

:failed
echo.
echo The app did not start, see the message above.
if not defined NO_PAUSE pause
exit /b 1
