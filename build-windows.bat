@echo off
rem Builds the installer in backend\dist. Needs Python 3.12+, Node.js 22+ and Inno Setup 6.7+.
setlocal
cd /d "%~dp0"

set "ISCC="
for %%d in ("%ProgramFiles(x86)%" "%ProgramFiles%" "%LOCALAPPDATA%\Programs") do for %%v in (6 7) do (
    if exist "%%~d\Inno Setup %%v\ISCC.exe" set "ISCC=%%~d\Inno Setup %%v\ISCC.exe"
)
if not defined ISCC (
    echo Inno Setup is needed. To install it, run: winget install JRSoftware.InnoSetup
    if not defined NO_PAUSE pause
    exit /b 1
)

echo [1/4] Building the interface
pushd frontend
call npm ci || goto :failed
call npm run build || goto :failed
popd

echo [2/4] Installing Python packages
cd backend
if not exist ".venv-desktop\Scripts\python.exe" (
    python -m venv .venv-desktop || goto :failed
)
".venv-desktop\Scripts\python.exe" -m pip install -q -r requirements-desktop.txt || goto :failed

echo [3/4] Packing the app
".venv-desktop\Scripts\python.exe" -m PyInstaller --noconfirm --log-level WARN desktop.spec || goto :failed

echo [4/4] Making the installer
"%ISCC%" /Q installer.iss || goto :failed

echo.
echo Done, the installer is in %cd%\dist
if not defined NO_PAUSE pause
exit /b 0

:failed
echo.
echo The build failed, see the message above. If the app is open, close it and try again.
if not defined NO_PAUSE pause
exit /b 1
