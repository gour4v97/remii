"""Tests for consented model install, GPU recommendation, and Range resume."""
import threading
import tempfile
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from voicecore import models


class ModelsTests(unittest.TestCase):
    def test_recommended_model_by_gpu(self) -> None:
        self.assertEqual(models.recommended_model(has_gpu=True), "large-v3-turbo-q5_0")
        self.assertEqual(models.recommended_model(has_gpu=False), "base")

    def test_resumable_download_and_cancel(self) -> None:
        payload = b"0123456789ABCDEF" * 16

        class RangeHandler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                return

            def do_GET(self):
                rng = self.headers.get("Range")
                if rng and rng.startswith("bytes="):
                    start = int(rng.split("=")[1].split("-")[0])
                    chunk = payload[start:]
                    self.send_response(206)
                    self.send_header("Content-Length", str(len(chunk)))
                    self.end_headers()
                    self.wfile.write(chunk)
                else:
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(payload)))
                    self.end_headers()
                    self.wfile.write(payload)

        srv = HTTPServer(("127.0.0.1", 0), RangeHandler)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            url = f"http://127.0.0.1:{srv.server_address[1]}/ggml-base.bin"
            with tempfile.TemporaryDirectory() as td:
                target = Path(td) / "ggml-base.bin"
                part = Path(td) / "ggml-base.bin.part"
                # Simulate interrupted partial download
                part.write_bytes(payload[:40])

                # Cancel before reading
                ev = threading.Event()
                ev.set()
                completed = models.download_resumable(url, target, cancel_event=ev, chunk_size=16)
                self.assertFalse(completed)
                self.assertTrue(part.exists())
                self.assertFalse(target.exists())

                # Resume and complete
                completed = models.download_resumable(url, target, chunk_size=16)
                self.assertTrue(completed)
                self.assertTrue(target.exists())
                self.assertEqual(target.read_bytes(), payload)
                self.assertFalse(part.exists())
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
