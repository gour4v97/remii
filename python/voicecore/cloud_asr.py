"""Cloud ASR (Groq Whisper + Deepgram) and API key management for Remii."""
from __future__ import annotations

import io
import json
import os
import urllib.error
import urllib.parse
import urllib.request
import uuid
import wave
from pathlib import Path

from voicecore import config

APP_VERSION = "0.4.0"

# API keys are kept in the Windows Credential Manager (see secrets_store.py),
# with a private-file fallback if no credential store is available.
from voicecore.secrets_store import delete_key, has_key, load_key, save_key  # noqa: E402,F401


def validate_key(provider: str, key: str) -> tuple[bool, str]:
    """Verify an API key against Groq or Deepgram; returns (ok, message)."""
    key = key.strip()
    if not key:
        return False, "Key is empty."
    if provider == "groq":
        url = "https://api.groq.com/openai/v1/models"
        headers = {"Authorization": f"Bearer {key}", "User-Agent": f"Remii/{APP_VERSION}"}
    elif provider == "deepgram":
        url = "https://api.deepgram.com/v1/projects"
        headers = {"Authorization": f"Token {key}", "User-Agent": f"Remii/{APP_VERSION}"}
    else:
        return False, f"Unknown provider: {provider}"

    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            if 200 <= resp.status < 300:
                return True, "Key verified."
            return False, f"Unexpected status {resp.status}"
    except urllib.error.HTTPError as ex:
        if ex.code in (401, 403):
            return False, "Invalid API key."
        return False, f"Provider returned HTTP {ex.code}."
    except Exception as ex:
        return False, f"Could not reach {provider}: {ex}"


def _pcm_to_wav_bytes(pcm: bytes, sample_rate: int = 16000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm)
    return buf.getvalue()


def transcribe_groq(pcm: bytes, key: str, language: str = "en", prompt: str = "") -> str:
    wav_bytes = _pcm_to_wav_bytes(pcm)
    boundary = uuid.uuid4().hex
    parts: list[bytes] = []

    def add_field(name: str, value: str) -> None:
        parts.append(
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n".encode("utf-8")
        )

    add_field("model", "whisper-large-v3-turbo")
    add_field("response_format", "json")
    lang_code = "hi" if language in ("hi", "hinglish") else "en"
    add_field("language", lang_code)
    if prompt.strip():
        add_field("prompt", prompt.strip())

    parts.append(
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"audio.wav\"\r\nContent-Type: audio/wav\r\n\r\n".encode("utf-8")
        + wav_bytes
        + f"\r\n--{boundary}--\r\n".encode("utf-8")
    )
    body = b"".join(parts)
    req = urllib.request.Request(
        "https://api.groq.com/openai/v1/audio/transcriptions",
        data=body,
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "User-Agent": f"Remii/{APP_VERSION}",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return (data.get("text") or "").strip()


def transcribe_deepgram(pcm: bytes, key: str, language: str = "en") -> str:
    wav_bytes = _pcm_to_wav_bytes(pcm)
    lang_code = "hi" if language in ("hi", "hinglish") else "en"
    qs = urllib.parse.urlencode({"model": "nova-3", "smart_format": "true", "language": lang_code})
    req = urllib.request.Request(
        f"https://api.deepgram.com/v1/listen?{qs}",
        data=wav_bytes,
        headers={
            "Authorization": f"Token {key}",
            "Content-Type": "audio/wav",
            "User-Agent": f"Remii/{APP_VERSION}",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    channels = data.get("results", {}).get("channels", [])
    if not channels:
        return ""
    alts = channels[0].get("alternatives", [])
    return (alts[0].get("transcript") or "").strip() if alts else ""


def reconcile_transcripts(groq_text: str, deepgram_text: str, groq_key: str | None, prompt: str = "") -> str:
    """Merge dual-provider transcripts, using Groq LLM when both exist and diverge."""
    g = groq_text.strip()
    d = deepgram_text.strip()
    if not g:
        return d
    if not d:
        return g
    if g.lower() == d.lower():
        return g
    if not groq_key:
        return g if len(g) >= len(d) else d

    sys_msg = (
        "Merge two speech-to-text transcripts of the same audio into one accurate transcript. "
        "Output ONLY the final transcript text, preserving all spoken words and numbers."
    )
    if prompt.strip():
        sys_msg += f" Preferred vocabulary: {prompt.strip()}."
    payload = json.dumps({
        "model": "llama-3.3-70b-versatile",
        "temperature": 0,
        "messages": [
            {"role": "system", "content": sys_msg},
            {"role": "user", "content": f"Transcript A (Groq): {g}\nTranscript B (Deepgram): {d}"},
        ],
    }).encode("utf-8")
    req = urllib.request.Request(
        "https://api.groq.com/openai/v1/chat/completions",
        data=payload,
        headers={
            "Authorization": f"Bearer {groq_key}",
            "Content-Type": "application/json",
            "User-Agent": f"Remii/{APP_VERSION}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        merged = (data["choices"][0]["message"]["content"] or "").strip()
        return merged or g
    except Exception:
        return g if len(g) >= len(d) else d


def transcribe_cloud(pcm: bytes, language: str = "en", prompt: str = "") -> str:
    """Run Groq and Deepgram concurrently when both keys exist, then reconcile."""
    from concurrent.futures import ThreadPoolExecutor

    groq_key = load_key("groq")
    deepgram_key = load_key("deepgram")
    if not groq_key and not deepgram_key:
        raise RuntimeError("No Cloud API keys saved.")

    results: dict[str, str] = {}
    errors: list[str] = []

    with ThreadPoolExecutor(max_workers=2) as pool:
        futs = {}
        if groq_key:
            futs["groq"] = pool.submit(transcribe_groq, pcm, groq_key, language, prompt)
        if deepgram_key:
            futs["deepgram"] = pool.submit(transcribe_deepgram, pcm, deepgram_key, language)
        for name, fut in futs.items():
            try:
                results[name] = fut.result()
            except Exception as ex:
                errors.append(f"{name}: {ex}")

    merged = reconcile_transcripts(
        results.get("groq", ""),
        results.get("deepgram", ""),
        groq_key,
        prompt=prompt,
    )
    if merged:
        return merged
    raise RuntimeError("; ".join(errors) if errors else "Cloud returned empty transcript.")
