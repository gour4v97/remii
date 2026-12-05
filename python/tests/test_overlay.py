"""Tests for overlay geometry/move/reset and unified remii/voice_trans entry."""
import tempfile
import unittest
from pathlib import Path

from voicecore import config, overlay
from voicecore.ui_server import UiBridge


class OverlayAndAppTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self._orig_app = config.APPDATA
        self._orig_loc = config.LOCALAPPDATA
        config.APPDATA = Path(self.tmp.name) / "app"
        config.LOCALAPPDATA = Path(self.tmp.name) / "local"

    def tearDown(self) -> None:
        config.APPDATA = self._orig_app
        config.LOCALAPPDATA = self._orig_loc
        self.tmp.cleanup()

    def test_compute_geometry_default_and_clamped(self) -> None:
        self.assertEqual(overlay.compute_geometry(1920, 1080, 200, 40), (860, 992))
        self.assertEqual(overlay.compute_geometry(1920, 1080, 200, 40, 0.5, 0.5), (860, 520))
        self.assertEqual(overlay.compute_geometry(1920, 1080, 200, 40, 0.0, 0.0), (0, 0))
        self.assertEqual(overlay.compute_geometry(1920, 1080, 200, 40, 1.0, 1.0), (1720, 1040))

    def test_overlay_move_and_reset_ipc(self) -> None:
        cfg = config.load("remii-py")
        bridge = UiBridge("remii-py", cfg)
        self.assertIsNone(bridge.get_state()["overlayPosition"])

        bridge.handle("start_overlay_move", {})
        self.assertTrue(bridge.get_state()["overlayMoving"])

        bridge.handle("finish_overlay_move", {"x": 0.25, "y": 0.3})
        st = bridge.get_state()
        self.assertFalse(st["overlayMoving"])
        self.assertEqual(st["overlayPosition"], {"x": 0.25, "y": 0.3})

        bridge.handle("reset_overlay_position", {})
        self.assertIsNone(bridge.get_state()["overlayPosition"])

    def test_voice_trans_delegates_to_remii(self) -> None:
        import sys
        import types
        stubs = []
        for mod in ("websocket", "keyboard", "pystray", "pyttsx3", "PIL", "PIL.Image", "PIL.ImageDraw"):
            if mod not in sys.modules:
                sys.modules[mod] = types.ModuleType(mod)
                stubs.append(mod)
        if not hasattr(sys.modules["PIL.Image"], "Image"):
            sys.modules["PIL.Image"].Image = object
        try:
            import remii
            import voice_trans
            self.assertIs(voice_trans.main, remii.main)
        finally:
            for mod in stubs:
                sys.modules.pop(mod, None)


if __name__ == "__main__":
    unittest.main()
