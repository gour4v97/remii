"""Voice Trans (Python port) — push-to-talk dictation for Windows.

Press the hotkey, speak, press again; the transcript is typed into the focused
app. Local Whisper only (whisper.cpp CLI, shared ggml models with the .NET suite).
"""
import argparse
import sys
import threading
import time

import pystray

from voicecore import asr, autostart, cloud_asr, config, delivery, history, router
from voicecore.app import TrayApp, COLORS
from voicecore.formatting import apply_boost_words, apply_formatting_commands
from voicecore.overlay import PillOverlay
from voicecore.tone import apply_tone
from voicecore.translit import smart_writing, to_roman
from voicecore.ui_server import UiBridge, UiServer, open_ui_window

APP = "voice-trans-py"
HOTKEY_DEFAULT = "ctrl+alt+space"
LETTER, IDLE_COLOR = "V", COLORS["idle"]

_state = {"capturing": None, "start": 0.0, "busy": False}
_lock = threading.Lock()


def load_dictionary() -> list[str]:
    """Reuses the .NET suite's dictionary file (same voisu-compatible format)."""
    p = config.APPDATA.parent / "voice-trans" / "dictionary.txt"
    if not p.exists():
        p = config.APPDATA / "dictionary.txt"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("# one term per line; '#' starts a comment (after a space is fine)\nNamaste\n", encoding="utf-8")
    terms = []
    for line in p.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        s = s.split(" #")[0].strip()
        if s:
            terms.append(s)
    return sorted(set(terms), key=len, reverse=True)


def apply_dictionary(text: str, terms: list[str]) -> str:
    import re
    for term in terms:
        text = re.sub(r"(?<![\w" "\u0900-\u097F])" + re.escape(term) + r"(?![\w" "\u0900-\u097F])",
                      term, text, flags=re.IGNORECASE)
    return text


def _transcribe(pcm: bytes, cfg: dict, terms: list[str]) -> str:
    lang = cfg.get("language", "hinglish")
    prompt = ", ".join(terms[:20])
    if cfg.get("mode", "local") == "cloud":
        try:
            return cloud_asr.transcribe_cloud(pcm, language=lang, prompt=prompt)
        except Exception:
            if not cfg.get("cloud_fallback_to_local", True):
                raise
    return asr.transcribe_pcm(pcm, cfg["local_model"], lang, cfg)


def process(pcm: bytes, cfg, tray: TrayApp, bridge: UiBridge | None = None, overlay: PillOverlay | None = None):
    started = time.time()
    try:
        if bridge:
            bridge.set_phase("processing")
        if overlay:
            overlay.show("processing")
        if len(pcm) < 9600:
            raise RuntimeError("Recording too short.")
        if asr.peak_amplitude(pcm) <= 32:
            raise RuntimeError("Silent recording — is the right mic selected?")
        terms = load_dictionary()
        text = _transcribe(pcm, cfg, terms)
        if cfg.get("language", "hinglish") == "hinglish":
            text = to_roman(text)
        text = apply_formatting_commands(text)
        text = smart_writing(text, cfg.get("writing_mode", "smart"))
        text = apply_boost_words(text, terms)
        text = apply_tone(text, cfg.get("tone", "formal"))
        if not text.strip():
            raise RuntimeError("Empty transcript.")

        if bridge:
            bridge.set_last_transcript(text)
            bridge.star.record_dictation()
        if cfg.get("voice_browser_commands", False):
            outcome = router.run(text, cfg)
            if outcome.ok:
                history.append(APP, {"transcript": text, "detail": f"cdp:{outcome.detail}", "ok": True,
                                     "ms": int((time.time() - started) * 1000)})
                if bridge:
                    bridge.set_phase("idle")
                if overlay:
                    overlay.show("done", outcome.spoken)
                return

        mode = "clipboard" if not cfg.get("auto_paste", True) else cfg.get("delivery_mode", "type")
        if mode == "clipboard":
            delivery.set_clipboard(text)
            detail = "clipboard"
        else:
            delivery.set_clipboard(text)  # recoverability guarantee, like the .NET suite
            delivery.type_text(text)
            detail = "type"
        history.append(APP, {"transcript": text, "detail": detail, "ok": True,
                             "ms": int((time.time() - started) * 1000)})
        if bridge:
            bridge.set_phase("idle")
        if overlay:
            overlay.show("done", "Copied" if detail == "clipboard" else "Done")
    except Exception as ex:
        history.append(APP, {"transcript": "", "detail": "error", "ok": False,
                             "error": str(ex), "ms": int((time.time() - started) * 1000)})
        if bridge:
            bridge.set_phase("error", str(ex))
        if overlay:
            overlay.show("error", str(ex)[:48])
        tray.notify("Voice Trans (py) failed", str(ex), error=True)


def toggle(tray: TrayApp, cfg, bridge: UiBridge | None = None, overlay: PillOverlay | None = None):
    with _lock:
        if _state["busy"]:
            return
        if _state["capturing"] is None:
            cap = _start_recording(tray, cfg, bridge, overlay)
            if cap:
                _state["capturing"] = cap
        else:
            cap = _state["capturing"]
            _state["capturing"] = None
            _state["busy"] = True
    if _state["busy"]:
        pcm = cap.stop_and_read()
        _state["busy"] = False
        tray.set_state("idle", cfg.get("hotkey", HOTKEY_DEFAULT))
        threading.Thread(target=process, args=(pcm, cfg, tray, bridge, overlay), daemon=True).start()


def _start_recording(tray: TrayApp, cfg, bridge: UiBridge | None = None, overlay: PillOverlay | None = None):
    try:
        cap = _Mic()
        cap.start()
        tray.set_state("recording", cfg.get("hotkey", HOTKEY_DEFAULT))
        if bridge:
            bridge.set_phase("recording")
        if overlay:
            overlay.show("recording")
        return cap
    except Exception as ex:
        tray.notify("Microphone", str(ex), error=True)
        return None


class _Mic:
    """Thin wrapper over sounddevice matching the C# MicCapture shape."""

    def __init__(self):
        from voicecore.capture import MicCapture
        self._cap = MicCapture()

    def start(self):
        self._cap.start()

    def stop_and_read(self) -> bytes:
        return self._cap.stop_and_read()


def build_tray(cfg, ui_url: str, bridge: UiBridge, overlay: PillOverlay) -> TrayApp:
    hotkey = cfg.get("hotkey") or HOTKEY_DEFAULT

    def toggle_action(icon, item):
        toggle(tray, cfg, bridge, overlay)

    def open_settings(icon, item):
        open_ui_window(ui_url)

    def set_mode(mode):
        def action(icon, item):
            cfg["delivery_mode"] = mode
            cfg["auto_paste"] = mode != "clipboard"
            config.save(APP, cfg)
            bridge.emit("state-changed", None)
        return action

    menu = [
        pystray.MenuItem("Open Remi", open_settings, default=True),
        pystray.MenuItem("Toggle dictation", toggle_action),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem(lambda item: f"Delivery: type  {'✓' if cfg.get('delivery_mode','type')=='type' else ''}",
                         set_mode("type")),
        pystray.MenuItem(lambda item: f"Delivery: clipboard  {'✓' if cfg.get('delivery_mode')=='clipboard' else ''}",
                         set_mode("clipboard")),
        pystray.MenuItem(lambda item: f"Delivery: guarded  {'✓' if cfg.get('delivery_mode')=='guarded' else ''}",
                         set_mode("guarded")),
    ]
    tray = TrayApp(APP, hotkey, LETTER, IDLE_COLOR, menu)
    tray.on_toggle = lambda: toggle(tray, cfg, bridge, overlay)
    bridge.on_hotkey_change = tray.set_hotkey
    return tray


def main():
    ap = argparse.ArgumentParser(description="Voice Trans (Python port)")
    ap.add_argument("cmd", nargs="?", default="start",
                    choices=["start", "history", "model", "autostart"])
    ap.add_argument("payload", nargs="?", default="")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--ui", action="store_true", help="Open the Remi UI window on start")
    args = ap.parse_args()

    cfg = config.load(APP)
    if not cfg.get("hotkey"):
        cfg["hotkey"] = HOTKEY_DEFAULT

    if args.cmd == "model":
        from remi import model_cmd  # shared downloader
        import argparse as _ap
        return model_cmd(_ap.Namespace(payload=args.payload))
    if args.cmd == "autostart":
        return autostart.handle_cli(APP, __file__, args.payload)
    if args.cmd == "history":
        entries = history.load(APP, 20)
        for e in reversed(entries):
            what = e.get("transcript", "") if e.get("ok") else f"ERROR: {e.get('error')}"
            print(f"{e.get('at', '')[:19]}  {what[:90]}")
        return

    asr.prewarm(cfg)
    bridge = UiBridge(APP, cfg)
    server = UiServer(bridge)
    ui_url = server.start()
    overlay = PillOverlay()
    print(f"Voice Trans (Python) — hotkey: {cfg['hotkey']} — UI: {ui_url}")
    if args.ui:
        open_ui_window(ui_url)
    tray = build_tray(cfg, ui_url, bridge, overlay)
    tray.run()


if __name__ == "__main__":
    main()
