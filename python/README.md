# Remii Suite — Python

The Python app: `remii.py` entrypoint plus the `voicecore/` engine. Setup, run and performance are in the [top-level README](../README.md); CLI and voice commands are in [`docs/COMMANDS.md`](../docs/COMMANDS.md).

## Layout

```
voicecore/        shared engine: config, capture (sounddevice), ASR (whisper.cpp),
                  cloud ASR (Groq/Deepgram), gesture state machine, formatting,
                  Devanagari→Roman transliteration, delivery (SendInput/clipboard),
                  CDP client, command router, skills, history, UI server
remii.py          tray + CLI entrypoint
ui/               built Svelte UI bundle, served at runtime (see top-level README)
```

## Notes

- Python 3.11+ (uses stdlib `tomllib`); developed and tested on 3.13
- TTS feedback uses `pyttsx3` (SAPI); every dictation/command is logged to local JSONL
- The `.en`-suffix models won't help for Hindi — use a multilingual model
