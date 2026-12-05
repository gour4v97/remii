# Remii Suite — Python

Unified Windows voice dictation and browser-control tray app in pure Python. Transcription runs locally through **whisper.cpp** (`whisper-server.exe` / `whisper-cli.exe`, auto-downloaded and SHA-256 verified on first use) or via Groq + Deepgram cloud ASR.

By **gour4v97**.

## Setup

```powershell
py -m pip install -r requirements.txt
```

## Run

```powershell
# tray app (Ctrl+Alt+Space: hold-to-talk, double-tap hands-free, Esc to cancel)
python remii.py --ui

# CLI helpers (use remii-cli.exe in the installed app)
python remii.py say "open youtube"
python remii.py say-audio somefile.wav
python remii.py history
python remii.py doctor
python remii.py model list
python remii.py autostart on
```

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

## Performance

- One **whisper.cpp server** stays warm (default port 9177) — model loads once, not per command
- On NVIDIA machines the **CUDA build** (`py remii.py model download-cuda`, also automatic) takes transcription from ~30 s to **~0.3 s**
- `whisper-cli.exe` remains as an automatic fallback
- TTS uses a cached engine so confirmations are instant

## Layout

```
voicecore/        shared engine: config, capture (sounddevice), ASR (whisper.cpp),
                  cloud ASR (Groq/Deepgram), gesture state machine, formatting,
                  Devanagari→Roman transliteration, delivery (SendInput/clipboard),
                  CDP client, command router, history, UI server
remii.py           unified tray + CLI entrypoint
```

## Notes

- Python 3.11+ (uses stdlib `tomllib`); developed and tested on 3.13
- TTS feedback uses `pyttsx3` (SAPI); every dictation/command is logged to local JSONL
- The `.en`-suffix models won't help for Hindi — use a multilingual model
