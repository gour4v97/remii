"""Tests for the pieces that change when the suite runs as a PyInstaller build."""
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("APPDATA", tempfile.gettempdir())
os.environ.setdefault("LOCALAPPDATA", tempfile.gettempdir())

from voicecore import paths  # noqa: E402


class PathsTests(unittest.TestCase):
    def test_source_checkout_uses_python_folder(self):
        root = paths.resource_dir()
        self.assertEqual(root, Path(__file__).resolve().parent.parent)
        self.assertTrue((root / "ui" / "index.html").exists())

    def test_frozen_build_uses_meipass(self):
        with mock.patch.object(sys, "frozen", True, create=True), \
                mock.patch.object(sys, "_MEIPASS", "/tmp/app/_internal", create=True):
            self.assertTrue(paths.is_frozen())
            self.assertEqual(paths.resource_dir(), Path("/tmp/app/_internal"))


class AutostartTests(unittest.TestCase):
    def setUp(self):
        # autostart imports winreg, which only exists on Windows
        self._had = "winreg" in sys.modules
        if not self._had:
            sys.modules["winreg"] = types.ModuleType("winreg")
        sys.modules.pop("voicecore.autostart", None)
        from voicecore import autostart
        self.autostart = autostart

    def tearDown(self):
        sys.modules.pop("voicecore.autostart", None)
        if not self._had:
            sys.modules.pop("winreg", None)

    def test_frozen_autostart_points_at_the_exe_only(self):
        with mock.patch.object(sys, "frozen", True, create=True), \
                mock.patch.object(sys, "executable", "/opt/RemiiSuite/remii.exe"):
            val = self.autostart._value_for("/ignored/remii.py")
        self.assertTrue(val.startswith('"') and val.endswith('remii.exe"'))
        self.assertNotIn("remii.py", val)

    def test_source_autostart_uses_pythonw_and_script(self):
        with mock.patch.object(sys, "executable", "/py/python.exe"):
            val = self.autostart._value_for("/x/remii.py")
        self.assertIn("pythonw.exe", val)
        self.assertIn("remii.py", val)


if __name__ == "__main__":
    unittest.main()
