"""Local Whisper model catalog, GPU recommendation, and resumable downloads."""
from __future__ import annotations

import hashlib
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

MODEL_SHA256: dict[str, str] = {
    "tiny": "be07e048e1e599ad46341c8d2a135645097a538221678b7acdd1b1919c6e1b21",
    "base": "60ed5bc3dd14eea856493d334349b405782ddcaf0028d4b5df4088345fba2efe",
    "small": "1be3a9b2063867b937e64e2ec7483364a79917e157fa98c5d94b5c1fffea987b",
    "medium": "6c14d5adee5f86394037b4e4e8b59f1673b6cee10e3cf0b11bbdbee79c156208",
    "large-v3-turbo": "1fc70f774d38eb169993ac391eea357ef47c88757ef72ee5943879b7e8e2bc69",
    "large-v3-turbo-q5_0": "394221709cd5ad1f40c46e6031ca61bce88931e6e088c188294c6d5a55ffa7e2",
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
    expected_sha256: str | None = None,
) -> bool:
    """Download *url* to *target* using a .part file with HTTP Range resume.

    Returns True if completed, False if cancelled (keeping .part for resume).
    """
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_suffix(target.suffix + ".part")
    offset = part.stat().st_size if part.exists() else 0

    req = urllib.request.Request(url, headers={"User-Agent": "remii-suite-py"})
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

    if expected_sha256:
        h = hashlib.sha256()
        with open(part, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
        actual = h.hexdigest().lower()
        if actual != expected_sha256.lower():
            part.unlink(missing_ok=True)
            raise RuntimeError(f"SHA-256 mismatch for {target.name}: expected {expected_sha256}, got {actual}")

    os.replace(part, target)
    return True
