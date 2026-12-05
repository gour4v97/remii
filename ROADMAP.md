# Remii Suite roadmap: matching VoxFlow

Goal: make Remii Suite (Python, Windows) match [VoxFlow](https://github.com/gour4v97/voxflow) feature by feature on Windows.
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
- [x] **Credit and licence**: README says Remii Suite is a Python port of VoxFlow; LICENSE also names Jit Saikia (confirm the name is right)
- [x] **Secure API key storage**: Windows Credential Manager through `keyring`, private-file fallback, old `secrets.json` keys migrate automatically. Files: `voicecore/secrets_store.py`, `voicecore/cloud_asr.py`, `requirements.txt`, `tests/test_secrets_store.py`. Tests pass (fake keyring); real Credential Manager still to be checked on Windows.
- [~] **Installer and packaging**: PyInstaller spec (`python/build/remii-suite.spec`), one-command build (`python/build/build.bat`), Inno Setup installer (`installer/remii-suite.iss`), frozen-aware paths and autostart (`voicecore/paths.py`, `voicecore/autostart.py`, `voicecore/ui_server.py`), icon, tests (`tests/test_packaging.py`). Not yet built on Windows; expect to fix small problems on the first build.

## Remaining, in the order I would do them
1. [x] **Auto-update from GitHub Releases**: check once a day, show "Update available" and the What's new dialog after updating (`voicecore/updater.py`, `tests/test_updater.py`).
2. [x] **Consented Install for local models**: show the model name and download size, ask before downloading, resume a stopped download, "Recommended for this computer" based on GPU (`voicecore/models.py`, `tests/test_models.py`).
3. [x] **One app instead of two**: merged Voice Trans and Remii Browser into `remii.py` with `voice_trans.py` compatibility shim (`tests/test_overlay.py`).
4. [x] **Overlay polish**: drag anywhere, save with a check mark, cancel with a cross, Reset puts it back at the bottom centre (`voicecore/overlay.py`, `tests/test_overlay.py`).
5. [x] **Docs and project files**: `docs/WINDOWS.md`, `docs/COMMANDS.md`, `SECURITY.md`, `CONTRIBUTING.md`, `.github/ISSUE_TEMPLATE/bug_report.md`.
6. [~] **Code signing and release automation**: `.github/workflows/release.yml` (runs tests, builds PyInstaller + Inno Setup installer, optional `signtool` if `WINDOWS_CERT_PFX` secret is set).

## Known limits right now
- `remii.exe` has no console window (tray app); use `remii-cli.exe` for CLI subcommands (`say`, `doctor`, `model`, etc.).
- The installer will not be code-signed until a Windows code-signing certificate is configured, so Windows SmartScreen will warn on first run.
- whisper.cpp binaries still download on first use (SHA-256 verified).
- Windows only.
