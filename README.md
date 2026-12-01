# Remi Suite

> **About this project:** Remi Suite is a Windows-only Python port of [VoxFlow](https://github.com/gour4v97/voxflow). The web UI in `ui/` comes from VoxFlow's Windows app, and the settings, tone, spoken formatting, Hinglish and Groq + Deepgram transcription behaviour are matched to it (see `python/tests/test_voxflow_parity.py`).

See [ROADMAP.md](ROADMAP.md) for what is done and what is still to build.

A unified Windows voice dictation and browser-control tray app by **gour4v97**, in pure **Python**:

- **Dictation** 🎙️ — Hold or double-tap `Ctrl+Alt+Space` (`Esc` to cancel), speak, and the formatted transcript is typed into whatever app has focus.
- **Voice browser commands** 🌐 — When enabled, matching commands (40+ in English/Hindi/Hinglish) control Edge/Chrome over Chrome DevTools Protocol with spoken confirmations.

```
[hotkey] → speak → [release / tap] → 🧠 Whisper (GPU: ~0.3 s) → 🖥️ typed / browser action → 🔊 spoken confirmation
```

## Performance

- A **persistent whisper.cpp server** loads the model once and stays warm
- On NVIDIA GPUs it automatically uses the **CUDA build**: transcription drops from ~30 s (CPU) to **~0.3 s**
- No NVIDIA GPU? It transparently falls back to the CPU build — still fully offline
- Cached SAPI TTS engine, so confirmations don't lag either

## Setup (once)

```powershell
py -m pip install -r python/requirements.txt
```

The whisper.cpp binaries + CUDA build download themselves (SHA-256 verified) into `%LOCALAPPDATA%\remi-suite-py\` on first use, or download a model with `py python/remi.py model download large-v3-turbo-q5_0` (or `remi-cli.exe model download large-v3-turbo-q5_0` in the installed app).

## Run

```powershell
cd python
py remi.py --ui             # tray app + settings UI (Ctrl+Alt+Space)
py remi.py autostart on     # start with Windows
```

Full command lists: [`python/README.md`](python/README.md) and [`docs/WINDOWS.md`](docs/WINDOWS.md).

## Repository layout

```
python/          Remi Suite (voicecore engine + remi.py + tests + build)
ui/              Svelte 5 settings UI (built into python/ui/)
installer/       Inno Setup script for Windows
testdata/        sample WAVs for say-audio / pipeline testing
```

## License

MIT — see [LICENSE](LICENSE).
