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
| `skills` | List your skills and the built-in ones, and say what is wrong with any skill file it can't use |
| `autostart on\|off\|status` | Manage login autostart |

## Tray & Voice Modes
- **Dictation**: Hold or double-tap `Ctrl+Alt+Space` (`Esc` to cancel), speak, and the formatted transcript is typed into the focused app.
- **Voice commands**: Hold or double-tap `Ctrl+Alt+B`, the Command Key, and say a command. It never types what you say. Change it or turn it off in Settings → Dictation.
- **Browser commands on the Trigger Key too**: Off by default. When on, dictation that matches a browser command runs it instead of being typed. Skills only work on the Command Key.

## What you can say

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
| open that again / reopen it (the last page Remii opened since it started) | wapas kholo, phir se kholo |
| what time is it / what date is today (spoken locally, no browser) | kitne baje hain, date batao |

## Skills

Built in, on the Command Key:

| Say | What happens |
|---|---|
| calculator kholo, open notepad, paint, file explorer, task manager, windows settings | Opens the Windows app |
| open hacker news / hugging face / stack overflow / arxiv | Opens the site; add words to search it, e.g. `stack overflow python list` |
| morning digest / aaj ki khabar | Opens Google News top stories |

### Add your own

Choose **Open my skills folder** in Settings → Dictation and save a file there ending in `.toml`, for example `cricket.toml`. It works from the next command, without a restart.

```toml
name = "cricket"
triggers = ["cricket score", "score batao"]

[action]
type = "open_url"
url = "https://www.cricbuzz.com"
search_url = "https://www.google.com/search?q=cricket+{query}"   # optional: used when you say more words
spoken = "opening cricket scores"
```

- `type` is `open_url`, `open_app` (with `app = "calculator"`, `notepad`, `paint`, `file explorer`, `task manager` or `windows settings`) or `speak` (it says `spoken`).
- Your skills are checked first, so they can replace a built-in command.
- `enabled = false` turns a skill off.
- Skills can't run other programs.
