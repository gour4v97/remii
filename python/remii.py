"""Remii — unified Windows voice dictation + voice-controlled browser tray app.

Hold the Trigger Key and speak:
- When voice_browser_commands is enabled and the transcript matches a browser
  command, it runs over Chrome DevTools Protocol with optional spoken feedback.
- Otherwise it types/pastes the formatted transcript into the focused app.
Hold the Command Key and speak: it only runs commands and never types.
"""
import argparse
import sys
import threading
import time

from voicecore import asr, autostart, browser, cloud_asr, config, history, models, router, skills, tts
from voicecore.app import TrayApp, COLORS
from voicecore.formatting import apply_boost_words, apply_formatting_commands
from voicecore.gesture import GestureTracker
from voicecore.overlay import PillOverlay
from voicecore.tone import apply_tone
from voicecore.translit import smart_writing, to_roman
from voicecore.ui_server import UiBridge, UiServer, open_ui_window

APP = "remii-py"
HOTKEY_DEFAULT = "ctrl+alt+space"
LETTER, IDLE_COLOR = "R", COLORS["violet"]

# "kind" is what the recording under way is for: "dictation" or "command"
_state = {"capturing": None, "busy": False, "mic": None, "timer": None, "kind": "dictation"}
_lock = threading.Lock()
_gesture = GestureTracker()
_gestures = {"dictation": _gesture, "command": GestureTracker()}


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


def _transcribe(pcm: bytes, cfg: dict, terms: list[str]) -> str:
    lang = cfg.get("language", "hinglish")
    prompt = ", ".join(terms[:20])
    if cfg.get("mode", "local") == "cloud":
        try:
            return cloud_asr.transcribe_cloud(pcm, language=lang, prompt=prompt)
        except Exception:
            if not cfg.get("cloud_fallback_to_local", True):
                raise
    return asr.transcribe_pcm(pcm, cfg["local_model"], lang, cfg, prompt=prompt)


def _run_command(raw: str, cfg, bridge: UiBridge | None, overlay: PillOverlay | None, started: float) -> None:
    text = router.from_speech(raw)
    if not text:
        raise RuntimeError("Empty transcript.")
    if bridge:
        bridge.set_last_transcript(text)
    outcome = router.run(text, cfg)
    entry = {"transcript": text, "detail": outcome.detail, "ok": outcome.ok,
             "ms": int((time.time() - started) * 1000)}
    if not outcome.ok:
        entry["error"] = outcome.spoken
    history.append(APP, entry)
    if bridge:
        bridge.set_phase("idle")
    if overlay:
        overlay.show("done" if outcome.ok else "error", outcome.spoken[:48])
    tts.say(outcome.spoken if outcome.ok else f"Sorry, {outcome.spoken}", cfg.get("voice_feedback", True))


def process(pcm: bytes, cfg, tray: TrayApp, bridge: UiBridge | None = None, overlay: PillOverlay | None = None,
            kind: str = "dictation"):
    started = time.time()
    try:
        if bridge:
            bridge.set_phase("processing")
        if overlay:
            overlay.show("processing")
        if not pcm:
            raise RuntimeError("No sound from the microphone. Check it is connected and allowed in "
                               "Windows privacy settings, then try again.")
        if len(pcm) < 9600:  # 0.3 s of 16 kHz 16-bit mono
            raise RuntimeError(f"Recording too short ({len(pcm) / 32000:.1f} s). Hold the keys while you speak.")
        if asr.peak_amplitude(pcm) <= 32:
            raise RuntimeError("Silent recording — is the right mic selected?")
        terms = load_dictionary()
        text = _transcribe(pcm, cfg, terms)
        if kind == "command":
            _run_command(text, cfg, bridge, overlay, started)
            return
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
            # Skills are for the Command Key: here they could swallow a dictated sentence
            outcome = router.run(text, cfg, use_skills=False)
            if outcome.ok:
                history.append(APP, {"transcript": text, "detail": f"cdp:{outcome.detail}", "ok": True,
                                     "ms": int((time.time() - started) * 1000)})
                tts.say(outcome.spoken, cfg.get("voice_feedback", True))
                if bridge:
                    bridge.set_phase("idle")
                if overlay:
                    overlay.show("done", outcome.spoken)
                return

        from voicecore import delivery
        mode = "clipboard" if not cfg.get("auto_paste", True) else cfg.get("delivery_mode", "type")
        if mode == "clipboard":
            delivery.set_clipboard(text)
            detail = "clipboard"
        else:
            delivery.set_clipboard(text)  # recoverability guarantee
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
        tray.notify("Remii failed", str(ex), error=True)


def _keep_mic_ready(cfg: dict) -> bool:
    return cfg.get("keep_mic_ready", "while_running") == "while_running"


def _get_mic():
    if _state["mic"] is None:
        from voicecore.capture import MicCapture
        _state["mic"] = MicCapture()
    return _state["mic"]


def _cancel_timer() -> None:
    t = _state.get("timer")
    if t is not None:
        t.cancel()
        _state["timer"] = None


def _reset_gestures() -> None:
    for g in _gestures.values():
        g.state = "idle"


def _start_capture(tray: TrayApp, cfg: dict, bridge: UiBridge | None = None, overlay: PillOverlay | None = None,
                   kind: str = "dictation") -> bool:
    if _state["busy"] or _state["capturing"] is not None:
        return False
    try:
        cap = _get_mic()
        cap.start()
    except Exception as ex:
        _reset_gestures()
        tray.notify("Microphone", str(ex), error=True)
        return False
    _state["capturing"] = cap
    _state["kind"] = kind
    max_secs = int(cfg.get("max_recording_seconds", 120) or 0)
    if max_secs > 0:
        t = threading.Timer(max_secs, _on_max_duration, args=(tray, cfg, bridge, overlay))
        t.daemon = True
        t.start()
        _state["timer"] = t
    tray.set_state("recording", cfg.get("hotkey", HOTKEY_DEFAULT))
    if bridge:
        bridge.set_phase("recording")
    if overlay:
        overlay.show("recording", "Say a command..." if kind == "command" else None)
    return True


def _stop_and_process(tray: TrayApp, cfg: dict, bridge: UiBridge | None = None, overlay: PillOverlay | None = None) -> None:
    _cancel_timer()
    cap = _state["capturing"]
    if cap is None:
        return
    _state["capturing"] = None
    _state["busy"] = True
    pcm = cap.stop_and_read(keep_open=_keep_mic_ready(cfg))
    _state["busy"] = False
    tray.set_state("idle", cfg.get("hotkey", HOTKEY_DEFAULT))
    threading.Thread(target=process, args=(pcm, cfg, tray, bridge, overlay, _state["kind"]), daemon=True).start()


def _cancel_capture(tray: TrayApp, cfg: dict, bridge: UiBridge | None = None, overlay: PillOverlay | None = None) -> None:
    _cancel_timer()
    cap = _state["capturing"]
    if cap is None:
        return
    _state["capturing"] = None
    cap.discard(keep_open=_keep_mic_ready(cfg))
    tray.set_state("idle", cfg.get("hotkey", HOTKEY_DEFAULT))
    if bridge:
        bridge.set_phase("idle")
    if overlay:
        overlay.show("idle")


def _on_max_duration(tray: TrayApp, cfg: dict, bridge: UiBridge | None = None, overlay: PillOverlay | None = None) -> None:
    with _lock:
        if _state["capturing"] is None:
            return
        _reset_gestures()
        _stop_and_process(tray, cfg, bridge, overlay)


def on_press_gesture(tray: TrayApp, cfg: dict, bridge: UiBridge | None = None, overlay: PillOverlay | None = None,
                     at: float | None = None, kind: str = "dictation") -> None:
    with _lock:
        if _state["capturing"] is not None and _state["kind"] != kind:
            return  # the other key's recording is under way
        action = _gestures[kind].on_press(at)
        if action in ("start", "hands_free"):
            _start_capture(tray, cfg, bridge, overlay, kind)
        elif action == "stop":
            _stop_and_process(tray, cfg, bridge, overlay)


def on_release_gesture(tray: TrayApp, cfg: dict, bridge: UiBridge | None = None, overlay: PillOverlay | None = None,
                       at: float | None = None, kind: str = "dictation") -> None:
    with _lock:
        action = _gestures[kind].on_release(at)
        if action == "stop":
            _stop_and_process(tray, cfg, bridge, overlay)
        elif action == "cancel":
            _cancel_capture(tray, cfg, bridge, overlay)


def on_escape_gesture(tray: TrayApp, cfg: dict, bridge: UiBridge | None = None, overlay: PillOverlay | None = None) -> None:
    with _lock:
        if "cancel" in [g.on_escape() for g in _gestures.values()]:
            _cancel_capture(tray, cfg, bridge, overlay)


def toggle(tray: TrayApp, cfg, bridge: UiBridge | None = None, overlay: PillOverlay | None = None,
           kind: str = "dictation"):
    with _lock:
        if _state["capturing"] is None:
            _gestures[kind].state = "hands_free"
            _start_capture(tray, cfg, bridge, overlay, kind)
        else:
            _reset_gestures()
            _stop_and_process(tray, cfg, bridge, overlay)


CATALOG = models.CATALOG


def model_cmd(args) -> int:
    sub = args.payload or "list"
    rec = models.recommended_model()
    if sub == "list":
        print(f"models dir: {config.LOCALAPPDATA / 'models'} (borrows voice-trans models when present)")
        for name, mb in sorted(CATALOG.items()):
            mark = "installed" if config.model_path(name).exists() else "        "
            tag = "  (Recommended for this computer)" if name == rec else ""
            print(f"  {name:22} {mark}  ~{mb} MB{tag}")
        return 0
    if sub == "download-cuda":
        ok = asr.ensure_cuda()
        print("CUDA build ready:", asr.WHISPER_SERVER_CUDA if ok else "unavailable (no NVIDIA GPU or download failed)")
        return 0 if ok else 1
    if sub.startswith("download"):
        parts = [p for p in (args.payload or "").split() if p not in ("-y", "--yes")]
        auto_yes = "-y" in (args.payload or "") or "--yes" in (args.payload or "")
        name = parts[1] if len(parts) > 1 else (parts[0] if parts and parts[0] != "download" else rec)
        if name not in CATALOG:
            print(f"unknown model '{name}'. available: {', '.join(sorted(CATALOG))}")
            return 1
        if config.model_path(name).exists():
            print(f"{name} already installed")
            return 0
        note = " (Recommended for this computer)" if name == rec else ""
        if not auto_yes and sys.stdin.isatty():
            ans = input(f"Download ggml-{name}.bin (~{CATALOG[name]} MB){note}? [y/N]: ").strip().lower()
            if ans not in ("y", "yes"):
                print("Cancelled.")
                return 1
        target = config.LOCALAPPDATA / "models" / f"ggml-{name}.bin"
        print(f"downloading ggml-{name}.bin (~{CATALOG[name]} MB) ...")
        models.download_resumable(
            models.model_url(name),
            target,
            on_progress=lambda d, t: print(f"\r  {min(100, d * 100 // t):3}%  {d / 1048576:.0f} MB", end="") if t else None,
            expected_sha256=models.MODEL_SHA256.get(name),
        )
        print(f"\ninstalled: {target}")
        return 0
    if sub in CATALOG:
        if not config.model_path(sub).exists():
            print(f"'{sub}' not installed — run: python remii.py model download {sub}")
            return 1
        cfg2 = config.load(APP)
        cfg2["local_model"] = sub
        config.save(APP, cfg2)
        print(f"local_model = {sub}  (picked up at the next command)")
        return 0
    print("usage: python remii.py model list | model download <name> | model <name>")
    return 1


def say_text(text: str) -> int:
    cfg = config.load(APP)
    outcome = router.run(text, cfg)
    history.append(APP, {"transcript": text, "detail": outcome.detail, "ok": outcome.ok, "ms": 0})
    print(f"command : {outcome.ok}")
    print(f"result  : {outcome.spoken}")
    print(f"detail  : {outcome.detail}")
    return 0 if outcome.ok else 2


def say_audio(path: str) -> int:
    import wave
    import numpy as np
    cfg = config.load(APP)
    with wave.open(path, "rb") as w:
        rate, ch, width = w.getframerate(), w.getnchannels(), w.getsampwidth()
        raw = w.readframes(w.getnframes())
    if width != 2:
        raise RuntimeError("only 16-bit WAV supported")
    samples = np.frombuffer(raw, dtype=np.int16)
    if ch > 1:
        samples = samples.reshape(-1, ch).mean(axis=1).astype(np.int16)
    if rate != 16000:
        from voicecore.capture import _resample_16k
        pcm = _resample_16k(samples.tobytes(), rate)
    else:
        pcm = samples.tobytes()
    text = router.from_speech(asr.transcribe_pcm(pcm, cfg["local_model"], "hinglish", cfg))
    print(f"heard    : {text}")
    outcome = router.run(text, cfg)
    history.append(APP, {"transcript": text, "detail": outcome.detail, "ok": outcome.ok, "ms": 0})
    print(f"command  : {outcome.ok}")
    print(f"result   : {outcome.spoken}")
    print(f"detail   : {outcome.detail}")
    return 0 if outcome.ok else 2


def skills_cmd() -> int:
    mine, problems = skills.load_user()
    for title, items in (("yours", mine), ("built in", skills.BUILTIN)):
        print(f"{title}:")
        for s in items:
            print(f'  {s.name:18} say "{s.triggers[0]}"')
    for p in problems:
        print(f"cannot use {p}")
    print(f"add your own in: {skills.user_dir()}")
    return 1 if problems else 0


def build_tray(cfg, ui_url: str, bridge: UiBridge, overlay: PillOverlay) -> TrayApp:
    import pystray
    hotkey = cfg.get("hotkey") or HOTKEY_DEFAULT

    def toggle_action(icon, item):
        toggle(tray, cfg, bridge, overlay)

    def command_action(icon, item):
        toggle(tray, cfg, bridge, overlay, "command")

    def open_settings(icon, item):
        open_ui_window(ui_url)

    def start_browser(icon, item):
        exe = browser.find_browser_exe()
        if not exe:
            tray.notify("Remii", "No Edge/Chrome found", error=True)
            return
        profile = None if cfg.get("browser_profile", "remii") == "default" else str(config.LOCALAPPDATA / "browser-profile")
        ok = browser.launch(exe, cfg["cdp_port"], profile)
        tray.notify("Remii", "Browser started with voice control." if ok else "Debug port did not respond.", not ok)

    def set_mode(mode: str):
        def action(icon, item):
            cfg["delivery_mode"] = mode
            cfg["auto_paste"] = mode != "clipboard"
            config.save(APP, cfg)
            bridge.emit("state-changed", None)
        return action

    def toggle_browser_cmds(icon, item):
        cfg["voice_browser_commands"] = not cfg.get("voice_browser_commands", False)
        config.save(APP, cfg)
        bridge.emit("state-changed", None)

    def toggle_feedback(icon, item):
        cfg["voice_feedback"] = not cfg.get("voice_feedback", True)
        config.save(APP, cfg)

    menu = [
        pystray.MenuItem("Open Remii", open_settings, default=True),
        pystray.MenuItem("Start / stop dictation", toggle_action),
        pystray.MenuItem("Start / stop a voice command", command_action),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem(lambda item: f"Delivery: type  {'✓' if cfg.get('delivery_mode','type')=='type' else ''}",
                         set_mode("type")),
        pystray.MenuItem(lambda item: f"Delivery: clipboard  {'✓' if cfg.get('delivery_mode')=='clipboard' else ''}",
                         set_mode("clipboard")),
        pystray.MenuItem(lambda item: f"Voice browser commands  {'✓' if cfg.get('voice_browser_commands', False) else ''}",
                         toggle_browser_cmds),
        pystray.MenuItem("Start browser (voice control)", start_browser),
        pystray.MenuItem(lambda item: f"Voice feedback  {'✓' if cfg.get('voice_feedback', True) else ''}",
                         toggle_feedback),
    ]
    tray = TrayApp(APP, hotkey, LETTER, IDLE_COLOR, menu, cfg.get("command_hotkey", ""))
    tray.on_key_press = lambda at: on_press_gesture(tray, cfg, bridge, overlay, at)
    tray.on_key_release = lambda at: on_release_gesture(tray, cfg, bridge, overlay, at)
    tray.on_command_press = lambda at: on_press_gesture(tray, cfg, bridge, overlay, at, "command")
    tray.on_command_release = lambda at: on_release_gesture(tray, cfg, bridge, overlay, at, "command")
    tray.on_escape = lambda: on_escape_gesture(tray, cfg, bridge, overlay)
    tray.on_quit = asr.shutdown
    bridge.on_hotkey_change = lambda _key: tray.set_hotkeys(cfg.get("hotkey") or HOTKEY_DEFAULT,
                                                            cfg.get("command_hotkey", ""))
    return tray


def main():
    ap = argparse.ArgumentParser(description="Remii — unified voice dictation & browser control")
    ap.add_argument("cmd", nargs="?", default="start",
                    choices=["start", "say", "say-audio", "history", "doctor", "model", "autostart", "skills"])
    ap.add_argument("payload", nargs="?", help="command text / wav path")
    ap.add_argument("--ui", action="store_true", help="Open the Remii UI window on start")
    args = ap.parse_args()

    cfg = config.load(APP)
    if not cfg.get("hotkey"):
        cfg["hotkey"] = HOTKEY_DEFAULT

    if args.cmd == "say":
        if not args.payload:
            print('usage: remii.py say "open youtube"')
            return 1
        return say_text(args.payload)
    if args.cmd == "say-audio":
        if not args.payload:
            print("usage: remii.py say-audio <file.wav>")
            return 1
        return say_audio(args.payload)
    if args.cmd == "history":
        for e in reversed(history.load(APP, 20)):
            what = e.get("detail", "") if e.get("ok") else f"ERROR: {e.get('error')}"
            print(f"{e.get('at', '')[:19]}  {e.get('transcript', '')[:30]:30}  {what[:60]}")
        return 0
    if args.cmd == "model":
        return model_cmd(args)
    if args.cmd == "skills":
        return skills_cmd()
    if args.cmd == "autostart":
        return autostart.handle_cli(APP, __file__, args.payload)
    if args.cmd == "doctor":
        print(f"model    : {cfg['local_model']} -> {'found' if config.model_path(cfg['local_model']).exists() else 'MISSING'}")
        print(f"browser  : {browser.find_browser_exe() or 'NOT FOUND'}")
        print(f"cdp      : {'up' if browser.is_cdp_up(cfg['cdp_port']) else 'down'} on port {cfg['cdp_port']}")
        return 0

    asr.prewarm(cfg)
    if _keep_mic_ready(cfg):
        threading.Thread(target=lambda: _get_mic().warm(), daemon=True).start()
    overlay = PillOverlay(cfg=cfg)
    bridge = UiBridge(APP, cfg, overlay=overlay)
    server = UiServer(bridge)
    ui_url = server.start()
    print(f"Remii — hotkey: {cfg['hotkey']} — UI: {ui_url}")
    if args.ui:
        open_ui_window(ui_url)
    tray = build_tray(cfg, ui_url, bridge, overlay)
    tray.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
