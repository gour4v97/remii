"""Local HTTP + SSE server bridging Remii's Svelte UI to Python voicecore."""
from __future__ import annotations

import json
import mimetypes
import os
import queue
import secrets
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qs, urlsplit

from voicecore import asr, autostart, cloud_asr, config, history, models, paths, skills, updater
from voicecore.star_prompt import StarPrompt

UI_DIR = paths.resource_dir() / "ui"

TRIGGER_PRESETS = [
    {"key": "ctrl+alt+space", "name": "Ctrl+Alt+Space"},
    {"key": "ctrl+win", "name": "Ctrl+Win"},
    {"key": "ctrl+`", "name": "Ctrl+`"},
    {"key": "right ctrl", "name": "Right Ctrl"},
    {"key": "caps lock", "name": "Caps Lock"},
    {"key": "ctrl+shift+space", "name": "Ctrl+Shift+Space"},
]

COMMAND_KEYS = [
    {"key": "ctrl+alt+b", "name": "Ctrl+Alt+B"},
    {"key": "ctrl+alt+r", "name": "Ctrl+Alt+R"},
    {"key": "ctrl+alt+v", "name": "Ctrl+Alt+V"},
    {"key": "", "name": "Off"},
]


def _model_name(choice: str) -> str:
    """Whisper model for a UI choice (auto, fast, accurate) or a plain model name."""
    if choice == "auto":
        return models.recommended_model()
    return {"fast": "base", "accurate": "large-v3-turbo-q5_0"}.get(choice, choice)


def _tier_id(name: str) -> str:
    return "accurate" if "large" in name else "fast"


class UiBridge:

    def __init__(self, app_name: str, cfg: dict[str, Any], on_hotkey_change: Callable[[str], None] | None = None, overlay: Any = None):
        self.app_name = app_name
        self.cfg = cfg
        self.on_hotkey_change = on_hotkey_change
        self.overlay = overlay
        self.lock = threading.Lock()
        self.last_text: str | None = None
        self.phase: dict[str, Any] | None = None
        self.update_info: dict[str, Any] | None = None
        self.overlay_moving = False
        self.last_overlay_move = 0
        self._dl = {"active": False, "tier": None, "downloaded": 0, "total": 0, "error": None}
        self._dl_cancel = threading.Event()
        self.star = StarPrompt()
        self._subscribers: list[queue.Queue[str]] = []
        self._sub_lock = threading.Lock()

    def emit(self, event: str, payload: Any = None) -> None:
        msg = f"data: {json.dumps({'event': event, 'payload': payload})}\n\n"
        with self._sub_lock:
            dead: list[queue.Queue[str]] = []
            for q in self._subscribers:
                try:
                    q.put_nowait(msg)
                except Exception:
                    dead.append(q)
            for q in dead:
                self._subscribers.remove(q)

    def set_phase(self, state: str, message: str | None = None) -> None:
        self.phase = None if state == "idle" else {"state": state, "elapsedMs": 0}
        self.emit("recording-state", {"state": state, "message": message})

    def set_last_transcript(self, text: str) -> None:
        self.last_text = text
        self.emit("state-changed", None)

    def _dict_path(self) -> Path:
        p = config.APPDATA.parent / "voice-trans" / "dictionary.txt"
        return p if p.exists() else (config.APPDATA / "dictionary.txt")

    def _read_boost_words(self) -> list[str]:
        p = self._dict_path()
        if not p.exists():
            return ["Remii"]
        out: list[str] = []
        for line in p.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if s and not s.startswith("#"):
                s = s.split(" #")[0].strip()
                if s:
                    out.append(s)
        return out

    def _write_boost_words(self, words: list[str]) -> list[str]:
        cleaned: list[str] = []
        seen: set[str] = set()
        for w in words:
            s = str(w).strip()
            if s and s.lower() not in seen:
                seen.add(s.lower())
                cleaned.append(s)
        p = self._dict_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("# one term per line\n" + "\n".join(cleaned) + "\n", encoding="utf-8")
        return cleaned

    def _local_ui(self) -> dict[str, Any]:
        model_name = self.cfg.get("local_model", "large-v3-turbo-q5_0")
        installed = config.model_path(model_name).exists()
        has_gpu = asr.has_nvidia()
        return {
            "available": True,
            "detecting": False,
            "device": "NVIDIA CUDA" if has_gpu else "CPU",
            "onGpu": has_gpu,
            "model": _tier_id(model_name),
            "autoTier": "accurate" if has_gpu else "fast",
            "activeTier": _tier_id(model_name) if installed else None,
            "tiers": [
                {
                    "id": "fast",
                    "name": "Fast",
                    "modelName": "base",
                    "installed": config.model_path("base").exists(),
                    "bytes": 148_000_000,
                    "note": "Runs well on CPU.",
                },
                {
                    "id": "accurate",
                    "name": "Accurate",
                    "modelName": "large-v3-turbo-q5_0",
                    "installed": config.model_path("large-v3-turbo-q5_0").exists(),
                    "bytes": 574_000_000,
                    "note": "Best accuracy; fastest on NVIDIA GPU.",
                },
            ],
            "engine": "ready" if installed else "idle",
            "engineTier": _tier_id(model_name),
            "engineDevice": "cuda" if has_gpu else "cpu",
            "installed": installed,
            "downloading": self._dl["tier"] if self._dl["active"] else None,  # a tier id
            "downloaded": self._dl["downloaded"],
            "total": self._dl["total"],
            "error": self._dl["error"],
            "cloudUntilDownloaded": False,
        }

    def get_state(self) -> dict[str, Any]:
        hotkey = self.cfg.get("hotkey") or "ctrl+alt+space"
        return {
            "groqSaved": cloud_asr.has_key("groq"),
            "deepgramSaved": cloud_asr.has_key("deepgram"),
            "autostart": bool(autostart.autostart_status(self.app_name)),
            "version": cloud_asr.APP_VERSION,
            "autoPaste": bool(self.cfg.get("auto_paste", True)),
            "overlayPosition": self._overlay_pos(),
            "overlayMoving": self.overlay_moving,
            "lastOverlayMove": self.last_overlay_move,
            "boostWords": self._read_boost_words(),
            "tone": self.cfg.get("tone", "formal"),
            "language": self.cfg.get("language", "hinglish"),
            "keepMicReady": self.cfg.get("keep_mic_ready", "while_running"),
            "trigger": {"key": hotkey, "label": hotkey.title(), "warnings": [], "isDefault": True},
            "triggerPresets": TRIGGER_PRESETS,
            "commandKey": self._command_key(),
            "commandKeyPresets": COMMAND_KEYS,
            "hookOk": True,
            "platform": "mac" if sys.platform == "darwin" else ("linux" if sys.platform.startswith("linux") else "windows"),
            "permissions": None,
            "updateVersion": self.update_info.get("version") if self.update_info else None,
            "updateNotes": self.update_info.get("notes") if self.update_info else None,
            "seenVersion": self.cfg.get("seen_version", cloud_asr.APP_VERSION),
            "starPrompt": bool(self.cfg.get("star_prompt", True)),
            "showStar": self.star.show(enabled=bool(self.cfg.get("star_prompt", True))),
            "phase": self.phase,
            "mode": self.cfg.get("mode", "local"),
            "cloudFallbackToLocal": bool(self.cfg.get("cloud_fallback_to_local", True)),
            "voiceBrowserCommands": bool(self.cfg.get("voice_browser_commands", False)),
            "local": self._local_ui(),
        }

    def _command_key(self) -> dict[str, str]:
        key = self.cfg.get("command_hotkey", "")
        return {"key": key, "label": key.title()}

    def _overlay_pos(self) -> dict[str, float] | None:
        x = float(self.cfg.get("overlay_x", -1.0))
        y = float(self.cfg.get("overlay_y", -1.0))
        if 0.0 <= x <= 1.0 and 0.0 <= y <= 1.0:
            return {"x": x, "y": y}
        return None

    def _save_cfg(self) -> None:
        config.save(self.app_name, self.cfg)
        self.emit("state-changed", None)

    def handle(self, cmd: str, args: dict[str, Any]) -> Any:
        with self.lock:
            if cmd == "get_state":
                return self.get_state()
            if cmd == "last_transcript":
                if self.last_text:
                    return self.last_text
                recent = history.load(self.app_name)
                return next((e["transcript"] for e in reversed(recent) if e.get("transcript")), None)
            if cmd == "save_keys":
                res: dict[str, Any] = {"saved": False, "groq": None, "deepgram": None}
                ok_any = True
                for prov in ("groq", "deepgram"):
                    val = args.get(prov)
                    if val is not None:
                        ok, msg = cloud_asr.validate_key(prov, str(val))
                        res[prov] = {"state": "ok" if ok else "error", "message": msg}
                        if ok:
                            cloud_asr.save_key(prov, str(val))
                        else:
                            ok_any = False
                res["saved"] = ok_any
                self.emit("state-changed", None)
                return res
            if cmd == "set_autostart":
                enabled = bool(args.get("enabled", False))
                script = Path(__file__).resolve().parent.parent / ("remii.py" if "remii" in self.app_name else "voice_trans.py")
                autostart.set_autostart(self.app_name, str(script), enabled)
                return bool(autostart.autostart_status(self.app_name))
            if cmd == "set_auto_paste":
                self.cfg["auto_paste"] = bool(args.get("enabled", True))
                self.cfg["delivery_mode"] = "type" if self.cfg["auto_paste"] else "clipboard"
                self._save_cfg()
                return self.cfg["auto_paste"]
            if cmd == "set_boost_words":
                words = self._write_boost_words(args.get("words") or [])
                self.emit("state-changed", None)
                return words
            if cmd == "set_tone":
                tone = args.get("tone", "formal")
                self.cfg["tone"] = tone if tone in ("formal", "informal") else "formal"
                self._save_cfg()
                return self.cfg["tone"]
            if cmd == "set_language":
                lang = args.get("language", "hinglish")
                self.cfg["language"] = lang if lang in ("en", "hi", "hinglish") else "hinglish"
                self._save_cfg()
                return self.cfg["language"]
            if cmd == "set_cloud_fallback_to_local":
                self.cfg["cloud_fallback_to_local"] = bool(args.get("enabled", True))
                self._save_cfg()
                return self.cfg["cloud_fallback_to_local"]
            if cmd == "set_voice_browser_commands":
                self.cfg["voice_browser_commands"] = bool(args.get("enabled", False))
                self._save_cfg()
                return self.cfg["voice_browser_commands"]
            if cmd == "set_keep_mic_ready":
                mode = args.get("mode", "while_running")
                self.cfg["keep_mic_ready"] = mode
                self._save_cfg()
                return {"mode": mode, "saved": True}
            if cmd == "set_trigger_key":
                key = str(args.get("key", "")).strip().lower()
                if not key:
                    raise ValueError("Trigger key cannot be empty.")
                if key == self.cfg.get("command_hotkey"):
                    raise ValueError("That is already the Command Key.")
                self.cfg["hotkey"] = key
                self._save_cfg()
                if self.on_hotkey_change:
                    self.on_hotkey_change(key)
                return {"key": key, "label": key.title(), "warnings": [], "isDefault": False}
            if cmd == "set_command_key":
                key = str(args.get("key", "")).strip().lower()
                if key not in [k["key"] for k in COMMAND_KEYS]:
                    raise ValueError("Remii doesn't know that Command Key.")
                if key and key == self.cfg.get("hotkey"):
                    raise ValueError("That is already the Trigger Key.")
                self.cfg["command_hotkey"] = key
                self._save_cfg()
                if self.on_hotkey_change:
                    self.on_hotkey_change(key)
                return self._command_key()
            if cmd == "open_skills_folder":
                skills.user_dir().mkdir(parents=True, exist_ok=True)
                os.startfile(str(skills.user_dir()))
                return None
            if cmd == "set_mode":
                mode = args.get("mode", "local")
                self.cfg["mode"] = mode if mode in ("local", "cloud") else "local"
                self._save_cfg()
                return self.cfg["mode"]
            if cmd == "set_local_model":
                model = args.get("model", "accurate")
                self._use_local_model(_model_name(str(model)))
                return model
            if cmd == "set_star_prompt":
                self.cfg["star_prompt"] = bool(args.get("enabled", True))
                self._save_cfg()
                return self.cfg["star_prompt"]
            if cmd == "mark_version_seen":
                self.cfg["seen_version"] = cloud_asr.APP_VERSION
                self._save_cfg()
                return None
            if cmd == "check_update":
                info = updater.check_for_update(force=bool(args.get("force", True)))
                self.update_info = info
                self.emit("state-changed", None)
                return info
            if cmd == "install_update":
                info = self.update_info or updater.check_for_update(force=False)
                if not info:
                    raise RuntimeError("No update available.")
                updater.install_update(info.get("asset_url"), expected_sha256=info.get("asset_sha256"))
                asr.shutdown()
                threading.Timer(0.25, lambda: os._exit(0)).start()
                return None
            if cmd == "open_logs":
                config.ensure_dirs()
                os.startfile(str(config.LOCALAPPDATA))
                return None
            if cmd == "star_on_github":
                self.star.mark_starred()
                webbrowser.open("https://github.com/gour4v97/remii")
                self.emit("state-changed", None)
                return None
            if cmd == "open_guide":
                webbrowser.open("https://github.com/gour4v97/remii")
                return None
            if cmd == "open_key_page":
                prov = args.get("provider", "groq")
                url = "https://console.groq.com/keys" if prov == "groq" else "https://console.deepgram.com/"
                webbrowser.open(url)
                return None
            if cmd == "download_local_model":
                model = args.get("model") or self.cfg.get("local_model", "large-v3-turbo-q5_0")
                name = _model_name(str(model))
                if not self._dl["active"]:
                    self._start_model_download(name, use_after=bool(args.get("model")))
                return None
            if cmd == "remove_local_model":
                model = args.get("model") or self.cfg.get("local_model", "large-v3-turbo-q5_0")
                name = _model_name(str(model))
                p = config.LOCALAPPDATA / "models" / f"ggml-{name}.bin"
                if p.exists():
                    p.unlink()
                self.emit("state-changed", None)
                return None
            if cmd == "close_star_banner":
                self.star.close()
                self.emit("state-changed", None)
                return None
            if cmd == "cancel_local_download":
                self._dl_cancel.set()
                return None
            if cmd == "start_overlay_move":
                self.overlay_moving = True
                self.last_overlay_move += 1
                if self.overlay:
                    def _on_save(x: float, y: float) -> None:
                        with self.lock:
                            self.cfg["overlay_x"], self.cfg["overlay_y"] = x, y
                            self.overlay_moving = False
                            self.last_overlay_move += 1
                            self._save_cfg()
                    def _on_cancel() -> None:
                        with self.lock:
                            self.overlay_moving = False
                            self.last_overlay_move += 1
                            self.emit("state-changed", None)
                    self.overlay.start_move(_on_save, _on_cancel)
                self.emit("state-changed", None)
                return None
            if cmd == "finish_overlay_move":
                if args.get("x") is not None and args.get("y") is not None:
                    self.cfg["overlay_x"] = float(args["x"])
                    self.cfg["overlay_y"] = float(args["y"])
                self.overlay_moving = False
                self.last_overlay_move += 1
                if self.overlay:
                    self.overlay.finish_move()
                self._save_cfg()
                return None
            if cmd == "reset_overlay_position":
                self.cfg["overlay_x"] = -1.0
                self.cfg["overlay_y"] = -1.0
                self.overlay_moving = False
                self.last_overlay_move += 1
                if self.overlay:
                    self.overlay.finish_move()
                self._save_cfg()
                return None
            if cmd in ("drag_overlay", "overlay_layout", "overlay_layout_drawn", "open_permission_settings"):
                return None
            raise ValueError(f"Unknown command: {cmd}")

    def _use_local_model(self, name: str) -> None:
        self.cfg["local_model"] = name
        self._save_cfg()
        if config.model_path(name).exists():
            asr.prewarm(self.cfg)  # load it now, not at the next dictation

    def _start_model_download(self, name: str, use_after: bool = False) -> None:
        self._dl_cancel.clear()
        self._dl.update({"active": True, "tier": _tier_id(name), "downloaded": 0, "total": 0, "error": None})
        self.emit("state-changed", None)

        def worker() -> None:
            url = models.model_url(name)
            target = config.LOCALAPPDATA / "models" / f"ggml-{name}.bin"
            try:
                last_emit = 0.0

                def prog(done: int, total: int) -> None:
                    nonlocal last_emit
                    self._dl["downloaded"] = done
                    if total > 0:
                        self._dl["total"] = total
                    if time.monotonic() - last_emit >= 1:  # called for every 64 KB
                        last_emit = time.monotonic()
                        self.emit("state-changed", None)

                done = models.download_resumable(
                    url,
                    target,
                    on_progress=prog,
                    cancel_event=self._dl_cancel,
                    expected_sha256=models.MODEL_SHA256.get(name),
                )
                if done and use_after:
                    with self.lock:
                        self._use_local_model(name)
            except Exception as ex:
                self._dl["error"] = str(ex)
            finally:
                self._dl["active"] = False
                self.emit("state-changed", None)

        threading.Thread(target=worker, daemon=True).start()


class UiServer:
    """Background ThreadingHTTPServer hosting the Svelte UI and /api/invoke.

    Any website open in the user's browser can send requests to 127.0.0.1, so the
    API needs the per-run token carried by the URL that start() returns.
    """

    def __init__(self, bridge: UiBridge, port: int = 0):
        self.bridge = bridge
        self.token = secrets.token_urlsafe(32)
        self.server = ThreadingHTTPServer(("127.0.0.1", port), BaseHTTPRequestHandler)
        self.port = self.server.server_address[1]
        self.server.RequestHandlerClass = self._make_handler()  # needs the real port
        self._thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def start(self) -> str:
        self._thread.start()
        if not os.environ.get("REMII_NO_UPDATE_CHECK"):
            def _on_found(info: dict[str, Any]) -> None:
                self.bridge.update_info = info
                self.bridge.emit("state-changed", None)
            updater.start_background_check(_on_found)
        return f"http://127.0.0.1:{self.port}/index.html?token={self.token}"

    def stop(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def _make_handler(self):
        bridge = self.bridge
        token = self.token.encode()
        hosts = {f"127.0.0.1:{self.port}", f"localhost:{self.port}"}
        origins = {f"http://{h}" for h in hosts}

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:
                return

            def _send_json(self, status: int, body: dict[str, Any]) -> None:
                raw = json.dumps(body).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def _local_request(self) -> bool:
                """Rejects DNS rebinding (foreign Host) and other sites (foreign Origin)."""
                origin = self.headers.get("Origin")
                return self.headers.get("Host") in hosts and (origin is None or origin in origins)

            def _has_token(self, given: str | None) -> bool:
                return secrets.compare_digest((given or "").encode("utf-8", "replace"), token)

            def do_POST(self) -> None:
                if not self._local_request() or not self._has_token(self.headers.get("X-Remii-Token")):
                    self._send_json(403, {"error": "Forbidden"})
                    return
                if self.path != "/api/invoke":
                    self.send_error(HTTPStatus.NOT_FOUND)
                    return
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length) if length else b"{}"
                try:
                    req = json.loads(raw.decode("utf-8"))
                    result = bridge.handle(req.get("cmd", ""), req.get("args") or {})
                    self._send_json(200, {"result": result})
                except Exception as ex:
                    self._send_json(400, {"error": str(ex)})

            def do_GET(self) -> None:
                url = urlsplit(self.path)
                if not self._local_request():
                    self._send_json(403, {"error": "Forbidden"})
                    return
                if url.path == "/api/events":
                    if not self._has_token(parse_qs(url.query).get("token", [""])[0]):
                        self._send_json(403, {"error": "Forbidden"})
                        return
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream")
                    self.send_header("Cache-Control", "no-cache")
                    self.send_header("Connection", "keep-alive")
                    self.end_headers()
                    q: queue.Queue[str] = queue.Queue(maxsize=64)
                    with bridge._sub_lock:
                        bridge._subscribers.append(q)
                    try:
                        while True:
                            try:
                                msg = q.get(timeout=15)
                                self.wfile.write(msg.encode("utf-8"))
                                self.wfile.flush()
                            except queue.Empty:
                                self.wfile.write(b": keepalive\n\n")
                                self.wfile.flush()
                    except Exception:
                        pass
                    finally:
                        with bridge._sub_lock:
                            if q in bridge._subscribers:
                                bridge._subscribers.remove(q)
                    return

                rel = url.path.lstrip("/") or "index.html"
                target = (UI_DIR / rel).resolve()
                if not str(target).startswith(str(UI_DIR.resolve())) or not target.is_file():
                    self.send_error(HTTPStatus.NOT_FOUND)
                    return
                ctype, _ = mimetypes.guess_type(str(target))
                data = target.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", ctype or "application/octet-stream")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Referrer-Policy", "no-referrer")  # the page URL holds the token
                self.end_headers()
                self.wfile.write(data)

        return Handler


def open_ui_window(url: str) -> None:
    """Open the Remii UI in Edge/Chrome app mode (frameless desktop window) or default browser."""
    if sys.platform == "win32":
        candidates = (
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            shutil.which("msedge") or "",
            shutil.which("chrome") or "",
        )
    elif sys.platform == "darwin":
        candidates = (
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        )
    else:
        candidates = tuple(
            shutil.which(b) or ""
            for b in ("google-chrome", "chromium", "chromium-browser", "microsoft-edge")
        )
    for exe in candidates:
        if exe and os.path.exists(exe):
            try:
                subprocess.Popen([exe, f"--app={url}", "--window-size=860,640"])
                return
            except Exception:
                pass
    webbrowser.open(url)
