"""Tests for Python VoxFlow UI parity, tone, translit, and UiServer IPC."""
import json
import sys
import tempfile
import unittest
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from voicecore import config  # noqa: E402
from voicecore.tone import apply_tone  # noqa: E402
from voicecore.translit import to_roman  # noqa: E402
from voicecore.ui_server import UiBridge, UiServer  # noqa: E402


class ParityTests(unittest.TestCase):
    def test_tone_and_translit(self):
        self.assertEqual(apply_tone("By the way, we are ready.", "informal"), "btw, we are ready")
        self.assertEqual(apply_tone("By the way, we are ready.", "formal"), "By the way, we are ready.")
        self.assertEqual(to_roman("नमस्ते।"), "namaste.")

    def test_ui_server_ipc_and_static(self):
        orig_appdata = config.APPDATA
        orig_local = config.LOCALAPPDATA
        with tempfile.TemporaryDirectory() as tmp:
            config.APPDATA = Path(tmp) / "app"
            config.LOCALAPPDATA = Path(tmp) / "local"
            try:
                cfg = config.load("test-app")
                bridge = UiBridge("test-app", cfg)
                server = UiServer(bridge)
                url = server.start()
                try:
                    with urllib.request.urlopen(url, timeout=3) as r:
                        html = r.read().decode("utf-8")
                    self.assertIn("<html", html.lower())

                    def invoke(cmd, args=None):
                        req = urllib.request.Request(
                            url.replace("/index.html", "/api/invoke"),
                            data=json.dumps({"cmd": cmd, "args": args or {}}).encode("utf-8"),
                            headers={"Content-Type": "application/json"},
                            method="POST",
                        )
                        with urllib.request.urlopen(req, timeout=3) as r:
                            return json.loads(r.read().decode("utf-8"))["result"]

                    state = invoke("get_state")
                    self.assertIn("language", state)
                    self.assertIn("cloudFallbackToLocal", state)
                    self.assertIn("voiceBrowserCommands", state)
                    self.assertEqual(invoke("set_language", {"language": "hi"}), "hi")
                    self.assertEqual(invoke("set_tone", {"tone": "informal"}), "informal")
                    self.assertEqual(invoke("set_cloud_fallback_to_local", {"enabled": False}), False)
                    self.assertEqual(invoke("set_voice_browser_commands", {"enabled": True}), True)
                    self.assertEqual(invoke("set_boost_words", {"words": ["Remi", "Remi", "Groq"]}), ["Remi", "Groq"])
                finally:
                    server.stop()
            finally:
                config.APPDATA = orig_appdata
                config.LOCALAPPDATA = orig_local


if __name__ == "__main__":
    unittest.main()
