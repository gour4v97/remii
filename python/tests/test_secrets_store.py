"""Tests for API key storage (credential store + private-file fallback + migration)."""
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("APPDATA", tempfile.gettempdir())
os.environ.setdefault("LOCALAPPDATA", tempfile.gettempdir())

from voicecore import config, secrets_store  # noqa: E402


def install_fake_keyring(working=True):
    """Put a fake `keyring` package in sys.modules; returns its in-memory store."""
    store = {}
    kr = types.ModuleType("keyring")
    backends = types.ModuleType("keyring.backends")
    fail = types.ModuleType("keyring.backends.fail")

    class FailKeyring:  # what keyring uses when no backend is available
        pass

    fail.Keyring = FailKeyring
    backends.fail = fail
    kr.backends = backends
    kr.get_keyring = lambda: object() if working else FailKeyring()
    kr.get_password = lambda s, u: store.get((s, u))
    kr.set_password = lambda s, u, p: store.__setitem__((s, u), p)
    kr.delete_password = lambda s, u: store.pop((s, u), None)
    sys.modules.update({"keyring": kr, "keyring.backends": backends, "keyring.backends.fail": fail})
    return store


class SecretsStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.orig = config.APPDATA
        config.APPDATA = Path(self.tmp.name)
        self.file = config.APPDATA / "secrets.json"

    def tearDown(self):
        config.APPDATA = self.orig
        for m in ("keyring", "keyring.backends", "keyring.backends.fail"):
            sys.modules.pop(m, None)
        self.tmp.cleanup()

    def test_save_goes_to_credential_store_not_file(self):
        store = install_fake_keyring()
        secrets_store.save_key("groq", "  gsk_abc  ")
        self.assertEqual(store[(secrets_store.SERVICE, "groq")], "gsk_abc")
        self.assertFalse(self.file.exists())
        self.assertTrue(secrets_store.has_key("groq"))
        self.assertEqual(secrets_store.load_key("groq"), "gsk_abc")

    def test_plaintext_key_is_migrated_on_first_read(self):
        store = install_fake_keyring()
        self.file.write_text(json.dumps({"groq": "old_key", "deepgram": "dg_key"}), encoding="utf-8")
        self.assertEqual(secrets_store.load_key("groq"), "old_key")
        self.assertEqual(store[(secrets_store.SERVICE, "groq")], "old_key")
        self.assertEqual(json.loads(self.file.read_text()), {"deepgram": "dg_key"})
        self.assertEqual(secrets_store.load_key("deepgram"), "dg_key")
        self.assertFalse(self.file.exists())  # emptied file is removed

    def test_falls_back_to_file_when_no_credential_store(self):
        install_fake_keyring(working=False)
        self.assertFalse(secrets_store.uses_credential_store())
        secrets_store.save_key("groq", "k1")
        self.assertEqual(json.loads(self.file.read_text()), {"groq": "k1"})
        self.assertEqual(secrets_store.load_key("groq"), "k1")

    def test_delete_and_missing(self):
        install_fake_keyring()
        self.assertFalse(secrets_store.has_key("groq"))
        secrets_store.save_key("groq", "k")
        secrets_store.delete_key("groq")
        self.assertIsNone(secrets_store.load_key("groq"))


if __name__ == "__main__":
    unittest.main()
