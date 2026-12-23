"""Tests for recovering a dead microphone, trigger rebinding, and key timing."""
import importlib
import importlib.util
import sys
import types
import unittest
from unittest import mock


class FakeStream:
    opened: list = []

    def __init__(self, **kw):
        self.cb = kw["callback"]
        self.active = True
        self.closed = False
        FakeStream.opened.append(self)

    def start(self):
        pass

    def stop(self):
        pass

    def close(self):
        self.closed = True


@unittest.skipUnless(importlib.util.find_spec("numpy"), "numpy not installed")
class DeadMicTests(unittest.TestCase):
    def setUp(self):
        FakeStream.opened = []
        self.sd = types.ModuleType("sounddevice")
        self.sd.InputStream = FakeStream
        self.sd._terminate = mock.Mock()
        self.sd._initialize = mock.Mock()
        with mock.patch.dict(sys.modules, {"sounddevice": self.sd}):
            sys.modules.pop("voicecore.capture", None)
            self.capture = importlib.import_module("voicecore.capture")
        self.addCleanup(sys.modules.pop, "voicecore.capture", None)
        self.now = 100.0
        p = mock.patch.object(self.capture, "time", types.SimpleNamespace(monotonic=lambda: self.now))
        p.start()
        self.addCleanup(p.stop)
        self.mic = self.capture.MicCapture()
        self.mic.warm()

    def _audio(self, stream):
        import numpy as np
        stream.cb(np.array([[7]], dtype=np.int16), 1, None, None)

    def test_live_stream_is_reused(self):
        self.now += 60
        self._audio(FakeStream.opened[0])  # idle audio is discarded but shows the mic works
        self.now += 0.1
        self.mic.start()
        self.assertEqual(len(FakeStream.opened), 1)

    def test_silent_stream_is_reopened(self):
        self.now += 60
        self.mic.start()
        self.assertEqual(len(FakeStream.opened), 2)
        self.assertTrue(FakeStream.opened[0].closed)
        self.sd._initialize.assert_called_once()
        self._audio(FakeStream.opened[1])
        self.assertEqual(self.mic.stop_and_read(keep_open=True), b"\x07\x00")

    def test_stopped_stream_is_reopened(self):
        FakeStream.opened[0].active = False
        self.mic.start()
        self.assertEqual(len(FakeStream.opened), 2)


class FakeKeyboard(types.ModuleType):
    """Copies the `keyboard` package's bookkeeping: only the last hook on a key can be removed."""

    def __init__(self):
        super().__init__("keyboard")
        self.store, self._hooks = {}, {}

    def hook_key(self, key, callback):
        self.store.setdefault(key, []).append(callback)

        def remove():
            del self._hooks[callback]
            del self._hooks[key]
            del self._hooks[remove]
            self.store[key].remove(callback)

        self._hooks[callback] = self._hooks[key] = self._hooks[remove] = remove
        return remove

    def on_press_key(self, key, cb):
        return self.hook_key(key, lambda e: e.event_type == "up" or cb(e))

    def on_release_key(self, key, cb):
        return self.hook_key(key, lambda e: e.event_type == "down" or cb(e))

    def unhook(self, h):
        self._hooks[h]()

    def is_pressed(self, key):
        return True

    def send(self, key, kind):
        for cb in list(self.store.get(key, [])):
            cb(types.SimpleNamespace(event_type=kind))


class HotkeyTests(unittest.TestCase):
    def setUp(self):
        self.kb = FakeKeyboard()
        stubs = {m: types.ModuleType(m) for m in ("pystray", "PIL", "PIL.Image", "PIL.ImageDraw")}
        stubs["PIL"].Image, stubs["PIL"].ImageDraw = stubs["PIL.Image"], stubs["PIL.ImageDraw"]
        stubs["PIL.Image"].Image = object
        with mock.patch.dict(sys.modules, {**stubs, "keyboard": self.kb}):
            sys.modules.pop("voicecore.app", None)
            app = importlib.import_module("voicecore.app")
        self.addCleanup(sys.modules.pop, "voicecore.app", None)
        self.calls = []
        self.tray = app.TrayApp.__new__(app.TrayApp)
        self.tray._hooks = []
        self.tray._dispatch = types.SimpleNamespace(submit=lambda fn, *a: fn(*a))
        self.tray.on_key_press = lambda at: self.calls.append(("press", at))
        self.tray.on_key_release = lambda at: self.calls.append(("release", at))
        self.tray.on_escape = None

    def test_old_trigger_is_fully_removed(self):
        self.tray._bind_hotkey("ctrl+alt+space")
        self.tray._bind_hotkey("ctrl+win")
        self.assertEqual(self.kb.store["space"], [])
        self.kb.send("win", "down")
        self.kb.send("space", "up")  # must not end the recording
        self.assertEqual([c[0] for c in self.calls], ["press"])
        self.kb.send("win", "up")
        self.assertEqual([c[0] for c in self.calls], ["press", "release"])

    def test_handlers_get_the_time_of_the_key_event(self):
        self.tray._bind_hotkey("ctrl+win")
        self.kb.send("win", "down")
        self.kb.send("win", "down")  # auto-repeat
        self.kb.send("win", "up")
        (_, down), (_, up) = self.calls
        self.assertLessEqual(down, up)


if __name__ == "__main__":
    unittest.main()
