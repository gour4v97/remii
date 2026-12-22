# Command Reference

## CLI Commands (`py remii.py <cmd>`)
In the installed app, use `remii-cli.exe` instead of `py remii.py`.

| Command | Description |
|---|---|
| `start` (default) | Start the Remii tray app (`--ui` opens the settings window) |
| `say "<text>"` | Run a browser voice command from text, e.g. `say "open youtube"` |
| `say-audio <file.wav>` | Transcribe a 16-bit WAV and run it as a browser command |
| `history` | Show the last 20 transcripts/commands |
| `doctor` | Check local model, browser executable, and CDP port |
| `model list` | List Whisper models and show the GPU-recommended model |
| `model download [<name>] [-y]` | Download a model with resumable transfer |
| `model <name>` | Set the active `local_model` |
| `model download-cuda` | Download the CUDA whisper build (also automatic on NVIDIA) |
| `autostart on\|off\|status` | Manage login autostart |

## Tray & Voice Modes
- **Dictation**: Hold or double-tap `Ctrl+Alt+Space` (`Esc` to cancel), speak, and the formatted transcript is typed into the focused app.
- **Voice browser commands**: Enable in Settings or the tray menu to route matching commands to Chrome/Edge over CDP, with spoken confirmations.

## What you can say (browser)

| English | Hinglish |
|---|---|
| open youtube / open gmail / open chatgpt / go to example.com | youtube kholo, gmail khol do |
| open history / downloads / settings / bookmarks / extensions | history kholo |
| search nvidia rtx 4050 price / youtube lofi beats | dhundo nvidia rtx 4050 |
| scroll down / up / top / bottom / left / right | niche, upar, sabse niche |
| new tab / close tab / next tab / previous tab / duplicate tab | naya tab, tab band karo, agla tab |
| refresh / go back / forward / read title | refresh karo, wapas jao, title batao |
| play / pause / volume up / volume down / mute | chalao, roko, awaaz badhao |
| zoom in / zoom out / reset zoom | bada karo, chhota karo |
| find text / print / select all / copy / fullscreen / exit fullscreen | page me dhundo |
| type hello world (focused input) / click subscribe | likho hello world, dabao subscribe |
| what time / what date (spoken locally, no browser) | kitne baje hain, date batao |
