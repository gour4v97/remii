# Windows Guide

## Install from Release
1. Download `RemiiSuite-Setup-<version>.exe` from [GitHub Releases](https://github.com/gour4v97/remii/releases).
2. If Windows SmartScreen warns (the installer is unsigned), choose **More info → Run anyway**.
3. Launch **Remii** from the Start Menu. The tray icon appears and listens on `Ctrl+Alt+Space`.

## Run from Source
```powershell
py -m pip install -r python/requirements.txt
cd python
py remii.py --ui
```

## Build the Installer Yourself
Requires Python 3.11+ and [Inno Setup 6](https://jrsoftware.org/isinfo.php):
```powershell
cd python\build
.\build.bat
```
(Or run `iscc /DAppVersion=0.4.0 ..\..\installer\remii-suite.iss` after PyInstaller has run.)

## Troubleshooting
- Run `remii-cli.exe doctor` (from the installed folder) or `py remii.py doctor` (from source) in PowerShell to verify your local Whisper model, browser path, and CDP port (`9222`).
- `remii.exe` has no console window (tray app); use `remii-cli.exe` for CLI subcommands (`say`, `doctor`, `model`, `history`, `autostart`).
