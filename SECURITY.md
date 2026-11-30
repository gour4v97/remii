# Security Policy

## Local Data & Credentials
- **Audio**: Local Whisper mode processes all audio on-device; nothing is sent to external servers.
- **Cloud Mode**: Only used when explicitly enabled; audio is sent to Groq / Deepgram using your own API keys.
- **API Keys**: Stored in the OS credential store (Windows Credential Manager, macOS Keychain, or Linux Secret Service) via `keyring`, with a `0600` private-file fallback. Legacy plaintext keys in `secrets.json` are migrated automatically on first read.

## Reporting a Vulnerability
Please open a private security advisory on GitHub (`gour4v97/remii`) rather than posting exploit details in a public issue.
