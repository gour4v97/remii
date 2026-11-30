# Windows Guide

## Install from Release
1. Download `remi-suite-setup.exe` from [GitHub Releases](https://github.com/gour4v97/remii/releases).
2. If Windows SmartScreen warns (the installer is unsigned), choose **More info → Run anyway**.
3. Launch **Remi** from the Start Menu. The tray icon appears and listens on `Ctrl+Alt+Space`.

## Run from Source
```powershell
py -m pip install -r python/requirements.txt
cd python
py remi.py --ui
```

## Build the Installer Yourself
Requires Python 3.11+ and [Inno Setup 6](https://jrsoftware.org/isinfo.php):
```powershell
cd python\build
.\build.bat
iscc ..\..\installer\remi-suite.iss
```

## Troubleshooting
- Run `py remi.py doctor` in PowerShell to verify your local Whisper model, browser path, and CDP port (`9222`).
- Built `.exe` files have no console window, so CLI subcommands (`say`, `doctor`, `model`) should be run with `py remi.py ...` from source.
