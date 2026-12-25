"""Daily GitHub Releases update checker and installer launcher."""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any, Callable

from voicecore import cloud_asr, config

RELEASE_API = "https://api.github.com/repos/gour4v97/remii/releases/latest"
CHECK_INTERVAL_SECONDS = 86400  # 24 hours


def parse_version(v: str) -> tuple[int, ...]:
    nums = re.findall(r"\d+", v or "")
    return tuple(int(n) for n in nums) if nums else (0,)


def is_newer(latest: str, current: str) -> bool:
    return parse_version(latest) > parse_version(current)


def _state_path() -> Path:
    return config.LOCALAPPDATA / "update_state.json"


def _read_cache() -> dict[str, Any]:
    p = _state_path()
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _write_cache(data: dict[str, Any]) -> None:
    config.ensure_dirs()
    p = _state_path()
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    os.replace(tmp, p)


def _fetch_latest_release(url: str = RELEASE_API) -> dict[str, Any]:
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json", "User-Agent": "remii-suite-py"})
    with urllib.request.urlopen(req, timeout=8) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _pick_installer_asset(release: dict[str, Any]) -> tuple[str | None, str | None]:
    assets = release.get("assets") or []
    chosen = None
    for asset in assets:
        name = str(asset.get("name", "")).lower()
        if name.endswith(".exe") and ("setup" in name or "remii" in name):
            chosen = asset
            break
    if chosen is None:
        for asset in assets:
            name = str(asset.get("name", "")).lower()
            if name.endswith(".exe"):
                chosen = asset
                break
    if chosen is None:
        return None, None

    url = chosen.get("browser_download_url")
    digest = str(chosen.get("digest") or "").strip()
    if digest.lower().startswith("sha256:"):
        return url, digest.split(":", 1)[1].strip().lower()

    chosen_name = str(chosen.get("name", "")).lower()
    for asset in assets:
        aname = str(asset.get("name", "")).lower()
        if aname == f"{chosen_name}.sha256" or aname == "sha256sums.txt":
            sha_url = asset.get("browser_download_url")
            if sha_url:
                try:
                    req = urllib.request.Request(sha_url, headers={"User-Agent": "remii-suite-py"})
                    with urllib.request.urlopen(req, timeout=8) as r:
                        for line in r.read().decode("utf-8").splitlines():
                            parts = line.strip().split()
                            if parts and len(parts[0]) == 64:
                                if len(parts) == 1 or parts[-1].lower().endswith(chosen_name):
                                    return url, parts[0].lower()
                except Exception:
                    pass
    return url, None


def _pick_installer_url(release: dict[str, Any]) -> str | None:
    return _pick_installer_asset(release)[0]


def check_for_update(
    force: bool = False,
    current_version: str = cloud_asr.APP_VERSION,
    fetcher: Callable[[], dict[str, Any]] = _fetch_latest_release,
    now: float | None = None,
) -> dict[str, Any] | None:
    """Check GitHub Releases at most once a day; return update dict if newer."""
    ts = time.time() if now is None else now
    cache = _read_cache()
    last = cache.get("last_check")
    if not force and last is not None and ts - float(last) < CHECK_INTERVAL_SECONDS:
        cached = cache.get("update")
        if cached and is_newer(cached.get("version", ""), current_version):
            return cached
        return None

    release = fetcher()
    tag = str(release.get("tag_name") or "").lstrip("v")
    update = None
    if tag and is_newer(tag, current_version):
        asset_url, asset_sha256 = _pick_installer_asset(release)
        update = {
            "version": tag,
            "notes": release.get("body") or None,
            "asset_url": asset_url,
            "asset_sha256": asset_sha256,
        }
    _write_cache({"last_check": ts, "update": update})
    return update


def start_background_check(on_found: Callable[[dict[str, Any]], None]) -> None:
    def worker() -> None:
        try:
            info = check_for_update()
            if info:
                on_found(info)
        except Exception:
            pass

    threading.Thread(target=worker, daemon=True).start()


def install_update(
    asset_url: str | None,
    downloader: Callable[[str, Path], None] | None = None,
    launcher: Callable[[Path], None] | None = None,
    expected_sha256: str | None = None,
) -> Path:
    """Download the installer .exe, verify SHA-256, and launch it."""
    if not asset_url:
        raise RuntimeError("No Windows installer asset found in the latest GitHub release.")
    if not expected_sha256:
        raise RuntimeError("Missing SHA-256 checksum for update installer.")
    config.ensure_dirs()
    target = config.LOCALAPPDATA / "remii-suite-update.exe"
    tmp = target.with_suffix(".tmp")
    if downloader is not None:
        downloader(asset_url, tmp)
    else:
        urllib.request.urlretrieve(asset_url, tmp)
    h = hashlib.sha256()
    with open(tmp, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    actual = h.hexdigest().lower()
    if actual != expected_sha256.lower():
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"Update installer SHA-256 mismatch: expected {expected_sha256}, got {actual}")
    os.replace(tmp, target)
    if launcher is not None:
        launcher(target)
    elif sys.platform == "win32":
        # The installer reopens Remii; without this the new copy would inherit
        # PyInstaller's settings from this one.
        env = {**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"}
        subprocess.Popen([str(target), "/SILENT"], close_fds=True, env=env)
    return target
