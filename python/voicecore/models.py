"""Local Whisper model catalog, GPU recommendation, and resumable downloads."""
from __future__ import annotations

import os
import threading
import urllib.request
from pathlib import Path
from typing import Callable

from voicecore import asr, config

CATALOG: dict[str, int] = {
    "tiny": 75,
    "base": 142,
    "small": 487,
    "medium": 1527,
    "large-v3-turbo": 1620,
    "large-v3-turbo-q5_0": 574,
}


def recommended_model(has_gpu: bool | None = None) -> str:
    gpu = asr.has_nvidia() if has_gpu is None else has_gpu
    return "large-v3-turbo-q5_0" if gpu else "base"


def model_url(name: str) -> str:
    return f"https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-{name}.bin"


def download_resumable(
    url: str,
    target: Path,
    on_progress: Callable[[int, int], None] | None = None,
    cancel_event: threading.Event | None = None,
    chunk_size: int = 65536,
) -> bool:
    """Download *url* to *target* using a .part file with HTTP Range resume.

    Returns True if completed, False if cancelled (keeping .part for resume).
    """
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_suffix(target.suffix + ".part")
    offset = part.stat().st_size if part.exists() else 0

    req = urllib.request.Request(url, headers={"User-Agent": "remi-suite-py"})
    if offset > 0:
        req.add_header("Range", f"bytes={offset}-")

    with urllib.request.urlopen(req, timeout=30) as resp:
        status = getattr(resp, "status", 200)
        resuming = status == 206 and offset > 0
        if not resuming:
            offset = 0
        cl = resp.headers.get("Content-Length")
        total = (offset + int(cl)) if cl and cl.isdigit() else 0
        if on_progress:
            on_progress(offset, total)

        mode = "ab" if resuming else "wb"
        downloaded = offset
        with open(part, mode) as f:
            while True:
                if cancel_event and cancel_event.is_set():
                    return False
                buf = resp.read(chunk_size)
                if not buf:
                    break
                f.write(buf)
                downloaded += len(buf)
                if on_progress:
                    on_progress(downloaded, total)

    os.replace(part, target)
    return True
