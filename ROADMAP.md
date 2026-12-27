# Remii Suite roadmap

Goal: make Remii Suite (Python, Windows) match [VoxFlow](https://github.com/gour4v97/voxflow) feature by feature on Windows. Most of that is done; what is left needs a real Windows PC or a signing certificate.

## Still to do

- [ ] Check API key storage against the real Windows Credential Manager (tests use a fake keyring)
- [ ] Code-sign the installer once a Windows code-signing certificate is configured (`WINDOWS_CERT_PFX` secret; the release workflow already signs when it is set) — until then SmartScreen warns on first run

### From [Remi](https://github.com/gour4v97/remi)

The Command Key, "open that again" and skills came from there. Still to decide:

- [ ] Local AI (Ollama and similar) for commands Remii doesn't recognise, on the Command Key only
- [ ] Natural Hindi voice (Kokoro) for spoken confirmations

## Known limits right now

- `remii.exe` has no console window (tray app); use `remii-cli.exe` for CLI subcommands (`say`, `doctor`, `model`, etc.).
- whisper.cpp binaries download on first use (SHA-256 verified).
- Windows only: it does not start on macOS or Linux.
