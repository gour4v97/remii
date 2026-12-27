# Remii Suite

> **About this project:** Remii Suite is a Python port of [VoxFlow](https://github.com/gour4v97/voxflow), for Windows only. The web UI in `ui/` comes from VoxFlow's Windows app, and the settings, tone, spoken formatting, Hinglish and Groq + Deepgram transcription behaviour are matched to it (see `python/tests/test_voxflow_parity.py`).

See [ROADMAP.md](ROADMAP.md) for what is still to do.

Voice dictation and browser-control tray app by **gour4v97**, in pure **Python**:

- **Dictation** — Hold or double-tap `Ctrl+Alt+Space` (`Esc` to cancel), speak, and the formatted transcript is typed into whatever app has focus.
- **Voice commands** — Hold `Ctrl+Alt+B` and say one of 40+ commands in English, Hindi or Hinglish to control Edge/Chrome or open apps such as Calculator, with spoken confirmations. You can add your own as small skill files. See [`docs/COMMANDS.md`](docs/COMMANDS.md).
- **Private by default** — API keys live in Windows Credential Manager (private-file fallback), local models show their name and download size before downloading and resume a stopped download, and everything else stays on your machine.

```
[Ctrl+Alt+Space] → speak → Whisper (GPU: ~0.3 s) → typed into the focused app
[Ctrl+Alt+B]     → speak → Whisper (GPU: ~0.3 s) → command runs → spoken confirmation
```

## Download

Get the installer from [the latest release](https://github.com/gour4v97/remii/releases/latest). It isn't code-signed yet, so Windows SmartScreen will warn on first run. The app checks GitHub Releases once a day and shows "Update available", with a What's new dialog after updating.

## Performance

- A **persistent whisper.cpp server** loads the model once and stays warm (default port 9177)
- On NVIDIA GPUs it automatically uses the **CUDA build**: transcription drops from ~30 s (CPU) to **~0.3 s**
- No NVIDIA GPU? It falls back to the CPU build — still fully offline. `whisper-cli.exe` remains as an automatic fallback
- Cached SAPI TTS engine, so confirmations don't lag either

## Setup (once)

```powershell
py -m pip install -r python/requirements.txt
```

The whisper.cpp binaries + CUDA build download themselves (SHA-256 verified) into `%LOCALAPPDATA%\remii-suite-py\` on first use, or download a model with `py python/remii.py model download large-v3-turbo-q5_0` (or `remii-cli.exe model download large-v3-turbo-q5_0` in the installed app).

## Run

```powershell
cd python
py remii.py --ui             # tray app + settings UI (Ctrl+Alt+Space)
py remii.py autostart on     # start with Windows
```

CLI and voice commands: [`docs/COMMANDS.md`](docs/COMMANDS.md). Windows install/build/troubleshooting: [`docs/WINDOWS.md`](docs/WINDOWS.md).

## Tests

```powershell
$env:PYTHONPATH = "python"
$env:REMII_NO_UPDATE_CHECK = "1"
py -m unittest discover -s python/tests -v
```

UI tests: `npm ci` then `npm test`, from `ui/`. GitHub Actions runs both on every push.

## Repository layout

```
python/          Remii Suite (voicecore engine + remii.py + tests + build)
ui/              Svelte 5 settings UI source
installer/       Inno Setup script for Windows
docs/            Windows guide, command reference
testdata/        sample WAVs for say-audio / pipeline testing
```

The built UI bundle in `python/ui/` is committed on purpose: the app serves it at runtime and the release build doesn't run Node. After changing anything in `ui/`, rebuild it with `npm run build` from `ui/` (Vite writes into `python/ui/`) and commit the result.

## License

MIT — see [LICENSE](LICENSE).
