# Remi Suite roadmap: matching VoxFlow

Goal: make Remi Suite (Python, Windows) match [VoxFlow](https://github.com/gour4v97/voxflow) feature by feature, then add macOS and Linux.
Status key: [x] done, [~] done but not yet tested on a real Windows PC, [ ] not started.

## Already the same as VoxFlow (before this roadmap)
- [x] Hold-a-key dictation that types into the focused app
- [x] Groq + Deepgram cloud transcription, merged into one transcript
- [x] Local whisper.cpp transcription (CUDA build on NVIDIA GPUs, CPU fallback)
- [x] Spoken formatting ("new line", "bullet point"), custom words, formal/informal tone, Hinglish output
- [x] Hold or double-tap hands-free gesture, Esc to cancel
- [x] Voice-controlled browser commands over Chrome DevTools Protocol
- [x] Same Svelte UI as VoxFlow's Windows app (settings, setup, What's new, overlay)
- [x] Parity tests (`python/tests/test_voxflow_parity.py`)

## Completed in this round
- [x] **Credit and licence**: README says Remi Suite is a Python port of VoxFlow; LICENSE also names Jit Saikia (confirm the name is right)
- [x] **Secure API key storage**: Windows Credential Manager through `keyring`, private-file fallback, old `secrets.json` keys migrate automatically. Files: `voicecore/secrets_store.py`, `voicecore/cloud_asr.py`, `requirements.txt`, `tests/test_secrets_store.py`. Tests pass (fake keyring); real Credential Manager still to be checked on Windows.
- [~] **Installer and packaging**: PyInstaller spec (`python/build/remi-suite.spec`), one-command build (`python/build/build.bat`), Inno Setup installer (`installer/remi-suite.iss`), frozen-aware paths and autostart (`voicecore/paths.py`, `voicecore/autostart.py`, `voicecore/ui_server.py`), icon, tests (`tests/test_packaging.py`). Not yet built on Windows; expect to fix small problems on the first build.

## Remaining, in the order I would do them
1. [ ] **Auto-update from GitHub Releases**: check once a day, show "Update available" and the What's new dialog after updating (the UI already has the dialog). Needs the installer from the item above first. Size: medium.
2. [ ] **Consented Install for local models**: show the model name and download size, ask before downloading, resume a stopped download, "Recommended for this computer" based on GPU. Today models are borrowed from another folder or downloaded by a command. Size: medium.
3. [ ] **One app instead of two**: merge Voice Trans and Remi Browser into a single tray app with one hotkey setup (VoxFlow is one app). Size: medium.
4. [ ] **Overlay polish**: drag anywhere, save with a check mark, cancel with a cross, Reset puts it back at the bottom centre. Size: small to medium.
5. [ ] **Docs and project files**: Windows guide, command reference, SECURITY.md, CONTRIBUTING.md, issue template. Size: small.
6. [ ] **Code signing and release automation**: GitHub Actions that build the installer and publish a Release. Code signing needs a paid certificate. Size: small to medium.
7. [ ] **macOS support**: hotkey, audio capture, paste, Keychain, menu-bar app, .dmg. Size: large.
8. [ ] **Linux support**: systemd user services, terminal interface, Wayland and X11 paste, packages (Fedora, Arch, apt). Size: large.

## Known limits right now
- Built `.exe` files have no console window, so CLI commands such as `remi.exe say "open youtube"` print nothing; use `py remi.py ...` from the source.
- The installer will not be code-signed, so Windows SmartScreen will warn on first run (VoxFlow has the same limit).
- whisper.cpp binaries still download on first use.
- Windows only until items 7 and 8.
