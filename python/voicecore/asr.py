"""Local ASR for the suite, optimized: a persistent whisper.cpp HTTP server keeps the
model warm so dictations take seconds instead of a fresh 20-30 s model load each time.

- whisper-server.exe is bootstrapped (with whisper-cli.exe) from the official release
- one shared server per port (both suite apps reuse it); prewarm() starts it at daemon boot
- if the server can't run, transcription falls back to the one-shot whisper-cli.exe
"""
import hashlib
import json
import re
import shutil
import subprocess
import threading
import time
import urllib.request
import uuid
import wave
import zipfile
from pathlib import Path

from . import config

WHISPER_ZIP_URL = "https://github.com/ggerganov/whisper.cpp/releases/download/b5454/whisper-bin-x64.zip"
WHISPER_ZIP_SHA256 = "6ba69e3482d7826214f90a6a9c84ca07782aec1e1d0c6a7c30c994fd5d816ccb"
CUDA_ZIP_URL = "https://github.com/ggerganov/whisper.cpp/releases/download/b5454/whisper-bin-win-cuda-12.4.0-x64.zip"
CUDA_ZIP_SHA256 = "afef0b881c500958921c3f5523b50e59ee2ec9b6f5cbd25b324c51ed308a957a"
WHISPER_CLI = config.BIN_DIR / "whisper-cli.exe"
WHISPER_SERVER = config.BIN_DIR / "whisper-server.exe"          # CPU build
CUDA_DIR = config.LOCALAPPDATA / "bin-cuda"
WHISPER_SERVER_CUDA = CUDA_DIR / "whisper-server.exe"           # GPU build (~80x faster)
DEFAULT_ASR_PORT = 9177

_bin_lock = threading.Lock()
_server_lock = threading.Lock()
_server_proc: subprocess.Popen | None = None
_spawned_by_us = False


def _verify_sha256(path: Path, expected: str) -> None:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    actual = h.hexdigest().lower()
    if actual != expected.lower():
        path.unlink(missing_ok=True)
        raise RuntimeError(f"SHA-256 mismatch for {path.name}: expected {expected}, got {actual}")


def ensure_binaries() -> None:
    with _bin_lock:
        if WHISPER_CLI.exists() and WHISPER_SERVER.exists():
            return
        config.ensure_dirs()
        print(f"downloading whisper.cpp binaries (~2 MB) from {WHISPER_ZIP_URL} …")
        zip_path = config.BIN_DIR / "whisper-bin.zip"
        urllib.request.urlretrieve(WHISPER_ZIP_URL, zip_path)
        _verify_sha256(zip_path, WHISPER_ZIP_SHA256)
        with zipfile.ZipFile(zip_path) as z:
            for info in z.infolist():
                if info.is_dir():
                    continue
                name = Path(info.filename).name  # flatten — CLI/server need their DLL siblings
                if name.lower().endswith((".exe", ".dll")):
                    (config.BIN_DIR / name).write_bytes(z.read(info))
        zip_path.unlink(missing_ok=True)
        if not WHISPER_CLI.exists():
            raise RuntimeError("whisper-cli.exe not found in the downloaded archive")


def model_path(name: str) -> Path:
    p = config.model_path(name)
    if not p.exists():
        raise FileNotFoundError(
            # The overlay shows only the first 48 characters
            f"Model not downloaded: open Remii > Dictation to download it, or run: remii-cli model download {name}")
    return p


# persistent server

def server_port(cfg: dict) -> int:
    return int(cfg.get("asr_port", DEFAULT_ASR_PORT))


def server_up(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=2) as r:
            return r.status == 200
    except Exception:
        return False


def has_nvidia() -> bool:
    import os
    return os.path.exists("C:/Windows/System32/nvidia-smi.exe") or shutil.which("nvidia-smi") is not None


def ensure_cuda() -> bool:
    """Downloads the CUDA whisper build once (only on NVIDIA machines)."""
    if WHISPER_SERVER_CUDA.exists():
        return True
    if not has_nvidia():
        return False
    config.ensure_dirs()
    CUDA_DIR.mkdir(parents=True, exist_ok=True)
    print("downloading whisper.cpp CUDA build (~250 MB) for GPU transcription ...")
    zip_path = CUDA_DIR / "cuda.zip"
    try:
        urllib.request.urlretrieve(CUDA_ZIP_URL, zip_path)
        _verify_sha256(zip_path, CUDA_ZIP_SHA256)
        with zipfile.ZipFile(zip_path) as z:
            for info in z.infolist():
                if info.is_dir():
                    continue
                name = Path(info.filename).name
                if name.lower().endswith((".exe", ".dll")):
                    (CUDA_DIR / name).write_bytes(z.read(info))
        zip_path.unlink(missing_ok=True)
    except Exception as ex:
        print(f"CUDA download failed ({ex}) - staying on CPU")
        return False
    return WHISPER_SERVER_CUDA.exists()


def _marker_path() -> Path:
    return config.LOCALAPPDATA / "asr-server.json"


def _loaded_model(port: int) -> str | None:
    """Model the server on *port* was last given. In a file because processes share the server."""
    try:
        data = json.loads(_marker_path().read_text(encoding="utf-8"))
        return data["model"] if data["port"] == port else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _remember_model(port: int, model: Path) -> None:
    _marker_path().write_text(json.dumps({"port": port, "model": str(model)}), encoding="utf-8")


def _switch_model(port: int, model: Path) -> bool:
    """Swaps the model inside the running server, whoever started it."""
    print(f"loading model {model.name} ...")
    _marker_path().unlink(missing_ok=True)  # unknown until the load succeeds
    try:
        _post_form(f"http://127.0.0.1:{port}/load", [("model", str(model))], timeout=120)
    except Exception as ex:
        print(f"model switch failed ({ex})")
        return False
    _remember_model(port, model)
    return True


def start_server(cfg: dict, wait_s: int = 90) -> bool:
    """Gets whisper-server running with the configured model; returns True when it is ready."""
    global _server_proc, _spawned_by_us
    port = server_port(cfg)
    name = cfg.get("local_model", "large-v3-turbo-q5_0")
    if server_up(port):
        wanted = config.model_path(name)
        # keep using the loaded model until the chosen one has been downloaded
        if not wanted.exists() or _loaded_model(port) == str(wanted):
            return True
    ensure_binaries()
    model = model_path(name)
    lang = {"en": "en", "hi": "hi"}.get(cfg.get("language", "hinglish"), "auto")
    with _server_lock:
        if server_up(port):
            if _loaded_model(port) == str(model) or _switch_model(port, model):
                return True
            shutdown()  # restart our own server; someone else's stays, and we use the CLI
            if server_up(port):
                return False
        exe = WHISPER_SERVER_CUDA if ensure_cuda() else WHISPER_SERVER
        label = "GPU" if exe == WHISPER_SERVER_CUDA else "CPU"
        print(f"starting whisper server ({label}, model {model.name}, port {port}) ...")
        _server_proc = subprocess.Popen(
            [str(exe), "--model", str(model), "-t", "8",
             "--port", str(port), "-l", lang],
            creationflags=subprocess.CREATE_NO_WINDOW,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            cwd=str(exe.parent))  # CUDA build needs its bundled DLLs on the search path
        _spawned_by_us = True
        deadline = time.time() + wait_s
        while time.time() < deadline:
            if server_up(port):
                _remember_model(port, model)
                print(f"whisper server ready ({label}).")
                return True
            time.sleep(0.5)
        return False


def prewarm(cfg: dict) -> None:
    """Loads the model in the background right after the daemon starts."""
    threading.Thread(target=lambda: _safe_start(cfg), daemon=True).start()


def _safe_start(cfg: dict):
    try:
        start_server(cfg)
    except Exception as ex:
        print(f"whisper server prewarm failed ({ex}) — will use CLI fallback")


def shutdown():
    """Explicit cleanup for tray-app quit; CLI runs intentionally leave the server warm."""
    if _spawned_by_us and _server_proc is not None:
        try:
            _server_proc.terminate()
            _server_proc.wait(timeout=5)
        except Exception:
            pass


# transcription

def transcribe_pcm(pcm: bytes, model: str, language: str = "hinglish", cfg: dict | None = None, prompt: str = "") -> str:
    """pcm = 16 kHz mono s16le. Tries the warm server first, falls back to whisper-cli."""
    cfg = cfg or {"asr_port": DEFAULT_ASR_PORT, "local_model": model, "language": language}
    wav_path = config.LOCALAPPDATA / "utterance.wav"
    wav_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(wav_path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(pcm)

    port = server_port(cfg)
    if start_server(cfg):
        try:
            return _transcribe_server(wav_path, port, language, prompt=prompt)
        except Exception as ex:
            print(f"server transcription failed ({ex}) — falling back to CLI")

    return _transcribe_cli(wav_path, model, language, prompt=prompt)


def _post_form(url: str, fields: list[tuple[str, str]], file: Path | None = None, timeout: int = 300) -> bytes:
    boundary = "----remii" + uuid.uuid4().hex
    parts = []
    if file is not None:
        parts.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{file.name}"\r\n'
            f'Content-Type: audio/wav\r\n\r\n'.encode() + file.read_bytes() + b"\r\n")
    for field, value in fields:
        parts.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{field}"\r\n\r\n{value}\r\n'.encode())
    parts.append(f"--{boundary}--\r\n".encode())
    body = b"".join(parts)

    req = urllib.request.Request(
        url, data=body, method="POST",
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _transcribe_server(wav_path: Path, port: int, language: str, prompt: str = "") -> str:
    fields = [
        ("response-format", "json"),
        ("temperature", "0.0"),
        ("language", {"en": "en", "hi": "hi"}.get(language, "auto")),
    ]
    if prompt.strip():
        fields.append(("prompt", prompt.strip()))
    data = json.loads(_post_form(f"http://127.0.0.1:{port}/inference", fields, file=wav_path).decode("utf-8"))
    return data.get("text", "").strip()


def _transcribe_cli(wav_path: Path, model: str, language: str, prompt: str = "") -> str:
    ensure_binaries()
    model_file = model_path(model)
    lang = "en" if language == "en" else "hi" if language == "hi" else "auto"
    cmd = [str(WHISPER_CLI), "--model", str(model_file), "--file", str(wav_path),
           "--language", lang, "--no-gpu", "-t", "8"]
    if prompt.strip():
        cmd.extend(["--prompt", prompt.strip()])
    proc = subprocess.run(cmd, capture_output=True, timeout=900)
    if proc.returncode != 0:
        raise RuntimeError(f"whisper-cli failed: {proc.stderr.decode(errors='replace')[-300:]}")
    out = []
    for line in proc.stdout.decode(errors="replace").splitlines():
        m = re.match(r"^\[[^\]]+\]\s*(.*)$", line.strip())
        if m and m.group(1):
            out.append(m.group(1))
    return "".join(out)


def peak_amplitude(pcm: bytes) -> int:
    if len(pcm) < 2:
        return 0
    import numpy as np
    samples = np.frombuffer(pcm[:len(pcm) - (len(pcm) % 2)], dtype=np.int16)
    return int(np.abs(samples.astype(np.int32)).max()) if len(samples) else 0
