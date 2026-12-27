"""Shared tray + hotkey runner for Remii."""
from concurrent.futures import ThreadPoolExecutor
import threading
import time

import keyboard
import pystray
from PIL import Image, ImageDraw

COLORS = {"idle": (74, 144, 217), "recording": (229, 72, 77),
          "thinking": (245, 166, 35), "violet": (124, 92, 217)}


def make_icon(color, letter) -> Image.Image:
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse([4, 4, 60, 60], fill=color + (255,))
    d.text((24, 16), letter, fill="white")
    return img


def _parse_hotkey(hotkey: str) -> tuple[list[str], str]:
    parts = [p.strip().lower() for p in hotkey.split("+") if p.strip()]
    if not parts:
        return [], "space"
    return parts[:-1], parts[-1]


class TrayApp:
    """Hotkey gesture hooks + tray icon state and menu."""

    def __init__(self, app: str, hotkey: str, letter: str, idle_color, menu_items, command_hotkey: str = ""):
        self.app = app
        self.letter = letter
        self.idle_color = idle_color
        self._state = "idle"
        self._lock = threading.Lock()
        self._hooks: list = []
        self._dispatch = ThreadPoolExecutor(max_workers=1)
        self.on_key_press = None
        self.on_key_release = None
        self.on_command_press = None
        self.on_command_release = None
        self.on_escape = None
        self.on_quit = None
        self._icon = pystray.Icon(
            app, make_icon(idle_color, letter),
            f"{app} (Python) — {hotkey} to act",
            menu=pystray.Menu(*menu_items, pystray.MenuItem("Quit", self._quit)))
        self._bind_hotkey(hotkey, command_hotkey)

    def set_state(self, state: str, note: str = ""):
        with self._lock:
            self._state = state
        color = {"recording": COLORS["recording"], "thinking": COLORS["thinking"]}.get(state, self.idle_color)
        try:
            self._icon.icon = make_icon(color, self.letter)
            self._icon.title = f"{self.app} (Python) — {note}"
        except Exception:
            pass

    def notify(self, title: str, message: str, error: bool = False):
        try:
            self._icon.notify(message, title)
        except Exception:
            pass

    def _bind_hotkey(self, hotkey: str, command_hotkey: str = ""):
        """Dictation on `hotkey`, voice commands on `command_hotkey` ("" for none)."""
        for h in self._hooks:
            try:
                keyboard.unhook(h)
            except Exception:
                pass
        self._hooks.clear()

        by_trigger: dict[str, list[tuple[list[str], str]]] = {}
        for keys, kind in ((hotkey, "key"), (command_hotkey, "command")):
            if keys and not (kind == "command" and keys == hotkey):
                mods, trigger = _parse_hotkey(keys)
                by_trigger.setdefault(trigger, []).append((mods, kind))

        def on_esc(_evt):
            if self.on_escape:
                self._dispatch.submit(self.on_escape)

        # One hook per key for both directions: `keyboard` can only remove the last hook on
        # a key, so separate ones would leave the old trigger half active after a change.
        for trigger, choices in by_trigger.items():
            self._hooks.append(keyboard.hook_key(trigger, self._key_handler(choices)))
        self._hooks.append(keyboard.on_press_key("esc", on_esc))

    def _key_handler(self, choices: list[tuple[list[str], str]]):
        held = None  # the kind ("key" or "command") whose press is under way

        def handle(evt):
            nonlocal held
            # The real key time goes along: opening the mic can delay the handler
            at = time.monotonic()
            if evt.event_type == "up":
                if held:
                    cb, held = getattr(self, f"on_{held}_release", None), None
                    if cb:
                        self._dispatch.submit(cb, at)
                return
            if held:
                return  # auto-repeat
            pressed = [c for c in choices if all(keyboard.is_pressed(m) for m in c[0])]
            if not pressed:
                return
            held = max(pressed, key=lambda c: len(c[0]))[1]
            cb = getattr(self, f"on_{held}_press", None)
            if cb:
                self._dispatch.submit(cb, at)

        return handle

    def set_hotkeys(self, hotkey: str, command_hotkey: str = ""):
        self._bind_hotkey(hotkey, command_hotkey)

    def _quit(self, icon, item):
        import os
        try:
            icon.stop()
            if self.on_quit:
                self.on_quit()
        finally:
            os._exit(0)

    def run(self):
        self._icon.run()


def simple_menu(pairs):
    return [pystray.MenuItem(label, action) for label, action in pairs]
