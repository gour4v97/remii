"""Tests for gesture wiring, mic capture/lag fixes, local prompt, SHA-256, and UI IPC."""
import hashlib
import importlib.util
import io
import json
import struct
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from voicecore import asr, config, models
from voicecore.ui_server import UiBridge

HAS_NUMPY = importlib.util.find_spec("numpy") is not None


class FixesTests(unittest.TestCase):
    @unittest.skipUnless(HAS_NUMPY, "numpy not installed")
    def test_peak_amplitude_numpy_and_edge_cases(self) -> None:
        self.assertEqual(asr.peak_amplitude(b""), 0)
        self.assertEqual(asr.peak_amplitude(b"\x01"), 0)
        pcm = struct.pack("<3h", -32768, 1234, -500)
        self.assertEqual(asr.peak_amplitude(pcm), 32768)

    def test_local_server_receives_prompt(self) -> None:
        captured = {}

        class FakeResp(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def fake_urlopen(req, timeout=300):
            captured["body"] = req.data
            return FakeResp(json.dumps({"text": "Namaste Remii"}).encode("utf-8"))

        with tempfile.TemporaryDirectory() as tmp:
            wav = Path(tmp) / "test.wav"
            wav.write_bytes(b"RIFF\x00\x00\x00\x00WAVE")
            with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
                out = asr._transcribe_server(wav, 9177, "hinglish", prompt="Namaste, Remii")
        self.assertEqual(out, "Namaste Remii")
        self.assertIn(b'name="prompt"', captured["body"])
        self.assertIn(b"Namaste, Remii", captured["body"])

    @unittest.skipUnless(HAS_NUMPY, "numpy not installed")
    def test_mic_capture_keep_open_discards_when_idle(self) -> None:
        import numpy as np

        if importlib.util.find_spec("sounddevice") is None and "sounddevice" not in sys.modules:
            sys.modules["sounddevice"] = types.ModuleType("sounddevice")
        from voicecore.capture import MicCapture

        opened = []

        class FakeStream:
            def __init__(self, **kw):
                self.cb = kw["callback"]
                self.closed = False
                opened.append(self)

            def start(self):
                pass

            def stop(self):
                pass

            def close(self):
                self.closed = True

        with mock.patch("sounddevice.InputStream", side_effect=lambda **kw: FakeStream(**kw), create=True):
            cap = MicCapture()
            cap.warm()
            self.assertEqual(len(opened), 1)
            # Audio arriving before start() is discarded
            opened[0].cb(np.array([[100], [200]], dtype=np.int16), 2, None, None)
            cap.start()
            opened[0].cb(np.array([[300], [400]], dtype=np.int16), 2, None, None)
            pcm = cap.stop_and_read(keep_open=True)
            self.assertFalse(opened[0].closed)
            self.assertEqual(struct.unpack("<2h", pcm), (300, 400))
            # Audio after stop is also discarded
            opened[0].cb(np.array([[500]], dtype=np.int16), 1, None, None)
            cap.start()
            pcm2 = cap.stop_and_read(keep_open=False)
            self.assertEqual(pcm2, b"")
            self.assertTrue(opened[0].closed)

    def test_model_download_sha256_verification(self) -> None:
        data = b"ggml-fake-model-bytes"
        good = hashlib.sha256(data).hexdigest()

        class FakeResp(io.BytesIO):
            status = 200
            headers = {"Content-Length": str(len(data))}

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "ggml-tiny.bin"
            with mock.patch("urllib.request.urlopen", return_value=FakeResp(data)):
                self.assertTrue(models.download_resumable("https://example.com/m.bin", target, expected_sha256=good))
            self.assertEqual(target.read_bytes(), data)

            bad_target = Path(tmp) / "ggml-bad.bin"
            with mock.patch("urllib.request.urlopen", return_value=FakeResp(data)):
                with self.assertRaises(RuntimeError):
                    models.download_resumable("https://example.com/m.bin", bad_target, expected_sha256="0" * 64)
            self.assertFalse(bad_target.exists())

    def test_ui_bridge_handles_legacy_commands(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            orig_app, orig_loc = config.APPDATA, config.LOCALAPPDATA
            config.APPDATA = Path(tmp) / "app"
            config.LOCALAPPDATA = Path(tmp) / "loc"
            try:
                bridge = UiBridge("remii-py", config.load("remii-py"))
                for cmd in ("drag_overlay", "overlay_layout", "overlay_layout_drawn", "open_permission_settings"):
                    self.assertIsNone(bridge.handle(cmd, {}))
            finally:
                config.APPDATA, config.LOCALAPPDATA = orig_app, orig_loc


if __name__ == "__main__":
    unittest.main()
