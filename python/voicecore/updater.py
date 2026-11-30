"""Daily GitHub Releases update checker and installer launcher."""
from __future__ import annotations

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
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json", "User-Agent": "remi-suite-py"})
    with urllib.request.urlopen(req, timeout=8) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _pick_installer_url(release: dict[str, Any]) -> str | None:
    assets = release.get("assets") or []
    for asset in assets:
        name = str(asset.get("name", "")).lower()
        if name.endswith(".exe") and ("setup" in name or "remi" in name):
            return asset.get("browser_download_url")
    for asset in assets:
        name = str(asset.get("name", "")).lower()
        if name.endswith(".exe"):
            return asset.get("browser_download_url")
    return None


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
        update = {
            "version": tag,
            "notes": release.get("body") or None,
            "asset_url": _pick_installer_url(release),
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
) -> Path:
    """Download the installer .exe and launch it."""
    if not asset_url:
        raise RuntimeError("No Windows installer asset found in the latest GitHub release.")
    config.ensure_dirs()
    target = config.LOCALAPPDATA / "remi-suite-update.exe"
    tmp = target.with_suffix(".tmp")
    if downloader is not None:
        downloader(asset_url, tmp)
    else:
        urllib.request.urlretrieve(asset_url, tmp)
    os.replace(tmp, target)
    if launcher is not None:
        launcher(target)
    elif sys.platform == "win32":
        subprocess.Popen([str(target), "/SILENT"], close_fds=True)
    return target
