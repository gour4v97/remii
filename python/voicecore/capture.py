"""Microphone capture via sounddevice → 16 kHz mono s16le bytes."""
import threading
import time

import numpy as np
import sounddevice as sd

from .asr import peak_amplitude  # re-export convenience

# A live stream calls back many times a second, recording or not.
STREAM_DEAD_AFTER_S = 1.0


class MicCapture:
    def __init__(self):
        self._buf = bytearray()
        self._lock = threading.Lock()
        self._open_lock = threading.Lock()  # warm() and start() run on different threads
        self._stream = None
        self._last_data_at = 0.0
        self._native_rate = None
        self._recording = False

    def _open_stream(self):
        with self._open_lock:
            if self._stream is not None:
                if self._stream_alive():
                    return
                # Unplugged, asleep or switched: it will never deliver audio again.
                self.close()
                _refresh_devices()
            self._open_new_stream()
            self._last_data_at = time.monotonic()

    def _stream_alive(self) -> bool:
        return (getattr(self._stream, "active", True)
                and time.monotonic() - self._last_data_at < STREAM_DEAD_AFTER_S)

    def _open_new_stream(self):
        try:
            self._native_rate = None
            self._stream = sd.InputStream(samplerate=16000, channels=1, dtype="int16",
                                          blocksize=0, callback=self._on_data)
            self._stream.start()
        except Exception:
            # device refused 16 kHz — record native rate and resample on stop
            dev = sd.query_devices(kind="input")
            rate = int(dev["default_samplerate"])
            self._native_rate = rate
            self._stream = sd.InputStream(samplerate=rate, channels=1, dtype="int16",
                                          blocksize=0, callback=self._on_data)
            self._stream.start()

    def warm(self):
        """Pre-open the mic stream while discarding audio so start() is instant."""
        self._open_stream()

    def start(self):
        self._open_stream()
        with self._lock:
            self._buf.clear()
            self._recording = True

    def _on_data(self, indata, frames, time_info, status):
        self._last_data_at = time.monotonic()
        if not self._recording:
            return
        with self._lock:
            if self._recording:
                self._buf.extend(indata.tobytes())

    def stop_and_read(self, keep_open: bool = False) -> bytes:
        with self._lock:
            self._recording = False
            raw = bytes(self._buf)
            self._buf.clear()
        if not keep_open:
            self.close()
        if self._native_rate and self._native_rate != 16000:
            raw = _resample_16k(raw, self._native_rate)
        return raw

    def discard(self, keep_open: bool = False):
        with self._lock:
            self._recording = False
            self._buf.clear()
        if not keep_open:
            self.close()

    def close(self):
        if self._stream:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
            self._stream = None


def _refresh_devices() -> None:
    """PortAudio lists devices once at startup; reload it so a new default mic is seen."""
    try:
        sd._terminate()
        sd._initialize()
    except Exception:
        pass


def _resample_16k(pcm: bytes, src_rate: int) -> bytes:
    """Simple linear-interpolation resample (speech-quality MVP)."""
    samples = np.frombuffer(pcm, dtype=np.int16).astype(np.float32)
    if len(samples) == 0:
        return pcm
    duration = len(samples) / src_rate
    target_len = int(duration * 16000)
    x_src = np.linspace(0.0, len(samples) - 1, num=len(samples))
    x_dst = np.linspace(0.0, len(samples) - 1, num=target_len)
    out = np.interp(x_dst, x_src, samples).astype(np.int16)
    return out.tobytes()
