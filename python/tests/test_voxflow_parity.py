"""Tests for Python VoxFlow UI parity, tone, translit, and UiServer IPC."""
import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from voicecore import config  # noqa: E402
from voicecore.cloud_asr import reconcile_transcripts  # noqa: E402
from voicecore.formatting import apply_boost_words, apply_formatting_commands  # noqa: E402
from voicecore.gesture import GestureTracker  # noqa: E402
from voicecore.star_prompt import StarPrompt  # noqa: E402
from voicecore.tone import apply_tone  # noqa: E402
from voicecore.translit import to_roman  # noqa: E402
from voicecore.ui_server import UiBridge, UiServer  # noqa: E402


class ParityTests(unittest.TestCase):
    def test_tone_formatting_and_boost_words(self):
        self.assertEqual(apply_tone("By the way, we are ready.", "informal"), "btw, we are ready")
        self.assertEqual(apply_tone("By the way, we are ready.", "formal"), "By the way, we are ready.")
        self.assertEqual(to_roman("नमस्ते।"), "namaste.")
        self.assertEqual(apply_formatting_commands("hello new line bullet point world"), "hello\n\n- world")
        self.assertEqual(apply_boost_words("using deepgrame with remii", ["Deepgram", "Remii"]), "using Deepgram with Remii")
        self.assertEqual(reconcile_transcripts("hello world", "Hello world", None), "hello world")
        self.assertEqual(reconcile_transcripts("", "only deepgram", None), "only deepgram")

    def test_gesture_and_star_prompt(self):
        g = GestureTracker()
        self.assertEqual(g.on_press(0.0), "start")
        self.assertEqual(g.on_release(0.1), "cancel")  # short tap
        self.assertEqual(g.on_press(0.25), "hands_free")  # double-tap
        self.assertEqual(g.on_press(2.0), "stop")
        self.assertEqual(g.on_press(3.0), "start")
        self.assertEqual(g.on_escape(), "cancel")

        from datetime import date, timedelta
        with tempfile.TemporaryDirectory() as tmp:
            sp = StarPrompt(Path(tmp) / "star.json")
            d0 = date(2026, 11, 1)
            for i in range(20):
                sp.record_dictation(d0 + timedelta(days=i % 3))
            self.assertTrue(sp.show(d0 + timedelta(days=3), True))
            sp.close(d0 + timedelta(days=3))
            self.assertFalse(sp.show(d0 + timedelta(days=4), True))
            self.assertTrue(sp.show(d0 + timedelta(days=34), True))
            sp.mark_starred()
            self.assertFalse(sp.show(d0 + timedelta(days=35), True))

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
                            f"http://127.0.0.1:{server.port}/api/invoke",
                            data=json.dumps({"cmd": cmd, "args": args or {}}).encode("utf-8"),
                            headers={"Content-Type": "application/json", "X-Remii-Token": server.token},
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
                    self.assertEqual(invoke("set_boost_words", {"words": ["Remii", "Remii", "Groq"]}), ["Remii", "Groq"])
                finally:
                    server.stop()
            finally:
                config.APPDATA = orig_appdata
                config.LOCALAPPDATA = orig_local

    def test_ui_server_rejects_other_sites(self):
        class Bridge:
            def __init__(self):
                self.calls = []
                self._subscribers = []
                self._sub_lock = threading.Lock()

            def handle(self, cmd, args):
                self.calls.append(cmd)
                return "ok"

        bridge = Bridge()
        server = UiServer(bridge)
        with mock.patch.dict("os.environ", {"REMII_NO_UPDATE_CHECK": "1"}):
            server.start()
        base = f"http://127.0.0.1:{server.port}"

        def status(path, headers, data=None):
            req = urllib.request.Request(base + path, data=data, headers=headers)
            try:
                with urllib.request.urlopen(req, timeout=3) as r:
                    return r.status
            except urllib.error.HTTPError as ex:
                with ex:
                    return ex.code

        body = b'{"cmd": "get_state"}'
        good = {"X-Remii-Token": server.token}
        try:
            self.assertEqual(status("/api/invoke", {}, body), 403)
            self.assertEqual(status("/api/invoke", {"X-Remii-Token": "wrong"}, body), 403)
            self.assertEqual(status("/api/invoke", {**good, "Origin": "https://evil.example"}, body), 403)
            self.assertEqual(status("/api/invoke", {**good, "Host": f"evil.example:{server.port}"}, body), 403)
            self.assertEqual(status("/index.html", {"Host": f"evil.example:{server.port}"}), 403)
            self.assertEqual(status("/api/events", {}), 403)
            self.assertEqual(status("/api/events?token=wrong", {}), 403)
            self.assertEqual(bridge.calls, [])
            self.assertEqual(status("/api/invoke", {**good, "Origin": base}, body), 200)
            self.assertEqual(status(f"/api/events?token={server.token}", {}), 200)
            self.assertEqual(bridge.calls, ["get_state"])
        finally:
            server.stop()


if __name__ == "__main__":
    unittest.main()
