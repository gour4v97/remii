"""Tests for daily GitHub Releases auto-update check and installer launch."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from voicecore import config, updater


class UpdaterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self._orig = config.LOCALAPPDATA
        config.LOCALAPPDATA = Path(self.tmp.name)

    def tearDown(self) -> None:
        config.LOCALAPPDATA = self._orig
        self.tmp.cleanup()

    def test_check_for_update_caches_daily_and_picks_installer(self) -> None:
        calls = 0

        def fake_fetch():
            nonlocal calls
            calls += 1
            return {
                "tag_name": "v9.9.9",
                "body": "Faster Whisper",
                "assets": [
                    {"name": "remii-suite-setup.exe", "browser_download_url": "https://example.com/setup.exe"}
                ],
            }

        first = updater.check_for_update(current_version="0.4.0", fetcher=fake_fetch, now=1000.0)
        self.assertIsNotNone(first)
        self.assertEqual(first["version"], "9.9.9")
        self.assertEqual(first["asset_url"], "https://example.com/setup.exe")
        self.assertEqual(calls, 1)

        # Within 24h: uses cache, no network call
        second = updater.check_for_update(current_version="0.4.0", fetcher=fake_fetch, now=2000.0)
        self.assertEqual(second["version"], "9.9.9")
        self.assertEqual(calls, 1)

        # Same or newer local version: returns None
        none_same = updater.check_for_update(current_version="9.9.9", fetcher=fake_fetch, now=2000.0)
        self.assertIsNone(none_same)

    def test_install_update_downloads_and_launches(self) -> None:
        import hashlib
        launched: list[Path] = []

        def fake_dl(url: str, dst: Path) -> None:
            dst.write_bytes(b"MZ")

        good_sha = hashlib.sha256(b"MZ").hexdigest()
        target = updater.install_update(
            "https://example.com/setup.exe",
            downloader=fake_dl,
            launcher=launched.append,
            expected_sha256=good_sha,
        )
        self.assertTrue(target.exists())
        self.assertEqual(launched, [target])

        with self.assertRaises(RuntimeError):
            updater.install_update(
                "https://example.com/setup.exe",
                downloader=fake_dl,
                launcher=launched.append,
                expected_sha256="0" * 64,
            )

        with self.assertRaises(RuntimeError):
            updater.install_update(
                "https://example.com/setup.exe",
                downloader=fake_dl,
                launcher=launched.append,
            )


if __name__ == "__main__":
    unittest.main()
