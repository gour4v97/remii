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

    def __init__(self, app: str, hotkey: str, letter: str, idle_color, menu_items):
        self.app = app
        self.letter = letter
        self.idle_color = idle_color
        self._state = "idle"
        self._lock = threading.Lock()
        self._key_down = False
        self._hooks: list = []
        self._dispatch = ThreadPoolExecutor(max_workers=1)
        self.on_key_press = None
        self.on_key_release = None
        self.on_escape = None
        self.on_quit = None
        self._icon = pystray.Icon(
            app, make_icon(idle_color, letter),
            f"{app} (Python) — {hotkey} to act",
            menu=pystray.Menu(*menu_items, pystray.MenuItem("Quit", self._quit)))
        self._bind_hotkey(hotkey)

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

    def _bind_hotkey(self, hotkey: str):
        for h in self._hooks:
            try:
                keyboard.unhook(h)
            except Exception:
                pass
        self._hooks.clear()
        self._key_down = False
        mods, trigger = _parse_hotkey(hotkey)

        def on_down(_evt):
            if self._key_down:
                return
            if not all(keyboard.is_pressed(m) for m in mods):
                return
            self._key_down = True
            cb = self.on_key_press
            if cb:
                # The real key time: opening the mic can delay the handler
                self._dispatch.submit(cb, time.monotonic())

        def on_up(_evt):
            if not self._key_down:
                return
            self._key_down = False
            if self.on_key_release:
                self._dispatch.submit(self.on_key_release, time.monotonic())

        def on_esc(_evt):
            if self.on_escape:
                self._dispatch.submit(self.on_escape)

        # One hook for both directions: `keyboard` can only remove the last hook on a key,
        # so separate ones would leave the old trigger half active after a change.
        self._hooks.append(keyboard.hook_key(trigger, lambda e: on_up(e) if e.event_type == "up" else on_down(e)))
        self._hooks.append(keyboard.on_press_key("esc", on_esc))

    def set_hotkey(self, new_hotkey: str):
        self._bind_hotkey(new_hotkey)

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
