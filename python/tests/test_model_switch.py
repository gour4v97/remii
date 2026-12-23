"""Tests for switching the local model, stopping the speech server, and the last transcript."""
import sys
import tempfile
import threading
import types
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

from voicecore import asr, config, history, models
from voicecore.ui_server import UiBridge


class FakeWhisper:
    """Stands in for whisper-server: answers GET / and records POST /load bodies."""

    def __init__(self):
        self.loads = []
        self.load_status = 200
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _reply(self, status):
                self.send_response(status)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def do_GET(self):
                self._reply(200)

            def do_POST(self):
                outer.loads.append((self.path, self.rfile.read(int(self.headers["Content-Length"]))))
                self._reply(outer.load_status)

        self.httpd = HTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()


class TempDirs(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        for name, path in (("APPDATA", root / "app"), ("LOCALAPPDATA", root / "local"), ("VT_MODELS", root / "vt")):
            p = mock.patch.object(config, name, path)
            p.start()
            self.addCleanup(p.stop)
        self.cfg = config.load("test-app")

    def install(self, name):
        p = config.model_path(name)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"model")
        return p


class SwitchModelTests(TempDirs):
    def setUp(self):
        super().setUp()
        self.server = FakeWhisper()
        self.addCleanup(self.server.stop)
        self.cfg.update(asr_port=self.server.port, local_model="base")
        p = mock.patch.object(asr, "ensure_binaries")
        p.start()
        self.addCleanup(p.stop)

    def test_running_server_loads_the_chosen_model_once(self):
        base, large = self.install("base"), self.install("large-v3-turbo-q5_0")
        self.assertTrue(asr.start_server(self.cfg))  # started by someone else: model unknown
        self.assertTrue(asr.start_server(self.cfg))
        self.assertEqual(len(self.server.loads), 1)
        self.assertEqual(self.server.loads[0][0], "/load")
        self.assertIn(str(base).encode(), self.server.loads[0][1])
        self.cfg["local_model"] = "large-v3-turbo-q5_0"
        self.assertTrue(asr.start_server(self.cfg))
        self.assertEqual(len(self.server.loads), 2)
        self.assertIn(str(large).encode(), self.server.loads[1][1])

    def test_keeps_loaded_model_until_the_new_one_is_downloaded(self):
        self.assertTrue(asr.start_server(self.cfg))
        self.assertEqual(self.server.loads, [])

    def test_failed_switch_does_not_use_the_wrong_model(self):
        self.install("base")
        self.server.load_status = 400
        self.assertFalse(asr.start_server(self.cfg))
        self.assertIsNone(asr._loaded_model(self.server.port))


class BridgeTests(TempDirs):
    def setUp(self):
        super().setUp()
        self.bridge = UiBridge("test-app", self.cfg)

    def test_choosing_a_model_saves_and_loads_it(self):
        self.install("base")
        with mock.patch.object(asr, "prewarm") as prewarm:
            self.bridge.handle("set_local_model", {"model": "fast"})
        prewarm.assert_called_once_with(self.cfg)
        self.assertEqual(config.load("test-app")["local_model"], "base")

    def test_auto_picks_the_recommended_model(self):
        with mock.patch.object(models, "recommended_model", return_value="base"):
            self.bridge.handle("set_local_model", {"model": "auto"})
        self.assertEqual(self.cfg["local_model"], "base")

    def _download(self, completed):
        finished = threading.Event()
        emit = self.bridge.emit

        def watch(event, payload=None):
            emit(event, payload)
            if not self.bridge._dl["active"]:
                finished.set()

        def fake_download(url, target, **kw):
            if completed:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(b"model")
            return completed

        with mock.patch.object(models, "download_resumable", side_effect=fake_download), \
                mock.patch.object(asr, "prewarm") as prewarm, \
                mock.patch.object(self.bridge, "emit", side_effect=watch):
            self.bridge.handle("download_local_model", {"model": "fast"})
            self.assertTrue(finished.wait(5))
        return prewarm

    def test_downloaded_model_becomes_active(self):
        self._download(True).assert_called_once_with(self.cfg)
        self.assertEqual(self.cfg["local_model"], "base")

    def test_download_state_names_the_tier(self):
        """The UI looks the tier up by id; anything else breaks the Dictation page."""
        self.assertIsNone(self.bridge.get_state()["local"]["downloading"])
        self.assertIsNone(self.bridge.get_state()["local"]["activeTier"])
        seen = []

        def fake_download(url, target, on_progress, **kw):
            on_progress(10, 100)
            seen.append(self.bridge._local_ui())
            return False

        started = []
        with mock.patch.object(models, "download_resumable", side_effect=fake_download), \
                mock.patch.object(threading, "Thread", side_effect=lambda target, daemon: started.append(target) or mock.Mock()):
            self.bridge.handle("download_local_model", {"tier": "accurate", "model": "accurate"})
        with mock.patch.object(models, "download_resumable", side_effect=fake_download):
            started[0]()
        self.assertEqual(seen[0]["downloading"], "accurate")
        self.assertEqual((seen[0]["downloaded"], seen[0]["total"]), (10, 100))
        self.assertIsNone(self.bridge._local_ui()["downloading"])

    def test_cancelled_download_keeps_the_old_model(self):
        self._download(False).assert_not_called()
        self.assertEqual(self.cfg["local_model"], "large-v3-turbo-q5_0")

    def test_last_transcript_comes_from_history(self):
        self.assertIsNone(self.bridge.handle("last_transcript", {}))
        history.append("test-app", {"transcript": "hello", "ok": True})
        history.append("test-app", {"transcript": "", "ok": False})
        self.assertEqual(self.bridge.handle("last_transcript", {}), "hello")


class QuitTests(unittest.TestCase):
    def test_quit_runs_cleanup_before_exiting(self):
        stubs = {m: types.ModuleType(m) for m in ("keyboard", "pystray", "PIL", "PIL.Image", "PIL.ImageDraw")}
        stubs["PIL"].Image, stubs["PIL"].ImageDraw = stubs["PIL.Image"], stubs["PIL.ImageDraw"]
        stubs["PIL.Image"].Image = object
        with mock.patch.dict(sys.modules, stubs):
            sys.modules.pop("voicecore.app", None)
            from voicecore.app import TrayApp
        self.addCleanup(sys.modules.pop, "voicecore.app", None)
        calls = []
        tray = TrayApp.__new__(TrayApp)
        tray.on_quit = lambda: calls.append("cleanup")
        with mock.patch("os._exit", side_effect=lambda code: calls.append("exit")):
            tray._quit(mock.Mock(), None)
        self.assertEqual(calls, ["cleanup", "exit"])


if __name__ == "__main__":
    unittest.main()
