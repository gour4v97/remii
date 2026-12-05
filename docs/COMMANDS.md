# Command Reference

## CLI Commands (`py remii.py <cmd>`)
| Command | Description |
|---|---|
| `start` (default) | Start the Remii tray app (`--ui` opens the settings window) |
| `say "<text>"` | Run a browser voice command from text |
| `say-audio <file.wav>` | Transcribe a 16-bit WAV and run it as a browser command |
| `history` | Show the last 20 transcripts/commands |
| `doctor` | Check local model, browser executable, and CDP port |
| `model list` | List Whisper models and show the GPU-recommended model |
| `model download [<name>] [-y]` | Download a model with resumable transfer |
| `model <name>` | Set the active `local_model` |
| `autostart on\|off\|status` | Manage login autostart |

## Tray & Voice Modes
- **Dictation**: Press `Ctrl+Alt+Space`, speak, press again to type/paste into the focused app.
- **Voice browser commands**: Enable in Settings or the tray menu to route matching commands (e.g. `"open youtube"`, `"new tab"`, `"scroll down"`, `"go back"`) to Chrome/Edge over CDP.
