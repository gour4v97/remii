"""API key storage: Windows Credential Manager first, private file as a fallback.

Mirrors VoxFlow's behaviour: keys live in the OS credential store; if that is
unavailable VoxFlow warns and uses a private file. Existing plaintext keys in
secrets.json are moved into the credential store the first time they are read.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from voicecore import config

SERVICE = "remii-suite-py"


def _secrets_path() -> Path:
    return config.APPDATA / "secrets.json"


def _keyring():
    """Return the keyring module if a real backend is usable, else None."""
    try:
        import keyring
        from keyring.backends import fail

        if isinstance(keyring.get_keyring(), fail.Keyring):
            return None
        return keyring
    except Exception:
        return None


def _read_file() -> dict[str, str]:
    p = _secrets_path()
    if not p.exists():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return {k: v for k, v in data.items() if isinstance(k, str) and isinstance(v, str)}
    except Exception:
        return {}


def _write_file(secrets: dict[str, str]) -> None:
    p = _secrets_path()
    if not secrets:
        p.unlink(missing_ok=True)
        return
    config.ensure_dirs()
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(secrets, indent=2), encoding="utf-8")
    try:
        os.chmod(tmp, 0o600)  # best effort; mainly matters on non-Windows
    except OSError:
        pass
    os.replace(tmp, p)


def uses_credential_store() -> bool:
    return _keyring() is not None


def load_key(provider: str) -> str | None:
    kr = _keyring()
    if kr is not None:
        try:
            val = (kr.get_password(SERVICE, provider) or "").strip()
            if val:
                return val
        except Exception:
            pass
    file_secrets = _read_file()
    val = file_secrets.get(provider, "").strip()
    if not val:
        return None
    if kr is not None:  # migrate plaintext -> credential store
        try:
            kr.set_password(SERVICE, provider, val)
            file_secrets.pop(provider, None)
            _write_file(file_secrets)
        except Exception:
            pass
    return val


def has_key(provider: str) -> bool:
    return load_key(provider) is not None


def save_key(provider: str, key: str) -> None:
    key = key.strip()
    kr = _keyring()
    if kr is not None:
        try:
            kr.set_password(SERVICE, provider, key)
            file_secrets = _read_file()
            if provider in file_secrets:  # drop any old plaintext copy
                file_secrets.pop(provider)
                _write_file(file_secrets)
            return
        except Exception:
            pass
    file_secrets = _read_file()
    file_secrets[provider] = key
    _write_file(file_secrets)


def delete_key(provider: str) -> None:
    kr = _keyring()
    if kr is not None:
        try:
            kr.delete_password(SERVICE, provider)
        except Exception:
            pass
    file_secrets = _read_file()
    if file_secrets.pop(provider, None) is not None:
        _write_file(file_secrets)
