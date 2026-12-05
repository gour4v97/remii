@echo off
REM Build the Remii Suite installer. Run from anywhere:  python\build\build.bat
REM Needs: Python 3.11+ (py launcher) and, for the installer, Inno Setup 6 (iscc.exe).
setlocal
cd /d "%~dp0\.."

py -m pip install -r requirements.txt pyinstaller || goto :fail
for /f %%v in ('py -c "from voicecore.cloud_asr import APP_VERSION; print(APP_VERSION)"') do set VER=%%v
echo Building Remii Suite %VER% ...

py -m PyInstaller --noconfirm --clean build\remii-suite.spec || goto :fail
echo.
echo App folder ready: python\dist\RemiiSuite\  (run remii.exe or remii-cli.exe)

where iscc >nul 2>nul
if errorlevel 1 (
  if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" (set ISCC="%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe") else if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" (set ISCC="%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe")
) else (set ISCC=iscc)
if not defined ISCC (
  echo Inno Setup 6 not found - skipping the installer. Install it from https://jrsoftware.org/isinfo.php
  goto :eof
)
%ISCC% /DAppVersion=%VER% ..\installer\remii-suite.iss || goto :fail
echo.
echo Installer ready: installer\Output\RemiiSuite-Setup-%VER%.exe
goto :eof

:fail
echo Build failed.
exit /b 1
