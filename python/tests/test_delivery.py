"""Tests for the Win32 keyboard input structures and text typing."""
import ctypes
import importlib
import sys
import types
import unittest
from unittest import mock

from voicecore import cloud_asr, config


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        # delivery needs user32 and pyperclip at import; neither is used for real here
        fake_clip = types.SimpleNamespace(copy=lambda text: None)
        with mock.patch.object(ctypes, "windll", mock.MagicMock(), create=True), \
                mock.patch.dict(sys.modules, {"pyperclip": fake_clip}):
            sys.modules.pop("voicecore.delivery", None)
            self.delivery = importlib.import_module("voicecore.delivery")
        self.addCleanup(sys.modules.pop, "voicecore.delivery", None)

    def _typed(self, text):
        sent = []

        def send_input(count, arr, size):
            sent.extend((i.u.ki.wVk, i.u.ki.wScan, i.u.ki.dwFlags) for i in arr)
            return count

        self.delivery.user32 = types.SimpleNamespace(SendInput=send_input)
        with mock.patch.object(self.delivery.time, "sleep"):
            self.delivery.type_text(text)
        return sent

    def test_input_struct_has_win32_size(self):
        expected = 40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28
        self.assertEqual(ctypes.sizeof(self.delivery.INPUT), expected)

    def test_types_utf16_units(self):
        self.assertEqual(self._typed("a"), [(0, 0x61, 4), (0, 0x61, 6)])
        self.assertEqual(self._typed("\u0928"), [(0, 0x928, 4), (0, 0x928, 6)])
        self.assertEqual(self._typed("\U0001F600"),
                         [(0, 0xD83D, 4), (0, 0xD83D, 6), (0, 0xDE00, 4), (0, 0xDE00, 6)])
        self.assertEqual(self._typed("\r\n"), [(0x0D, 0, 0), (0x0D, 0, 2)])


class VersionTests(unittest.TestCase):
    def test_fresh_config_has_seen_the_current_version(self):
        self.assertEqual(config.DEFAULTS["seen_version"], cloud_asr.APP_VERSION)


if __name__ == "__main__":
    unittest.main()
