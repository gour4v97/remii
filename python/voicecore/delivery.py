"""Text delivery: Windows SendInput, macOS Cmd+V paste, Linux Wayland/X11 paste + clipboard."""
import ctypes
import os
import shutil
import subprocess
import sys
import time

import pyperclip

if sys.platform == "win32":
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", ctypes.c_ushort), ("wScan", ctypes.c_ushort),
                    ("dwFlags", ctypes.c_uint), ("time", ctypes.c_uint),
                    ("dwExtraInfo", ctypes.c_void_p)]

    class _INPUTUNION(ctypes.Union):
        _fields_ = [("ki", KEYBDINPUT)]

    class INPUT(ctypes.Structure):
        _fields_ = [("type", ctypes.c_uint), ("u", _INPUTUNION)]

    KEYEVENTF_UNICODE = 0x0004
    KEYEVENTF_KEYUP = 0x0002
    INPUT_KEYBOARD = 1

    def _key(vk: int, scan: int, flags: int) -> INPUT:
        inp = INPUT()
        inp.type = INPUT_KEYBOARD
        inp.u.ki = KEYBDINPUT(vk, scan, flags, 0, None)
        return inp

    def type_text(text: str):
        """Types text into the focused window (works for Devanagari too)."""
        time.sleep(0.15)
        inputs = []
        for ch in text:
            if ch == "\r":
                continue
            if ch == "\n":
                inputs.append(_key(0x0D, 0, 0))
                inputs.append(_key(0x0D, 0, KEYEVENTF_KEYUP))
                continue
            inputs.append(_key(0, ord(ch), KEYEVENTF_UNICODE))
            inputs.append(_key(0, ord(ch), KEYEVENTF_UNICODE | KEYEVENTF_KEYUP))
        if not inputs:
            return
        arr = (INPUT * len(inputs))(*inputs)
        sent = user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))
        if sent != len(inputs):
            raise RuntimeError(f"SendInput delivered {sent}/{len(inputs)} — focused window may be elevated")

    def foreground_hwnd() -> int:
        return user32.GetForegroundWindow()

else:
    def type_text(text: str):
        """Copy text to clipboard and trigger paste on macOS or Linux (Wayland/X11)."""
        set_clipboard(text)
        time.sleep(0.1)
        if sys.platform == "darwin":
            subprocess.run(
                ["osascript", "-e", 'tell application "System Events" to keystroke "v" using command down'],
                check=True,
            )
            return
        if os.environ.get("WAYLAND_DISPLAY"):
            if shutil.which("wtype"):
                subprocess.run(["wtype", text], check=True)
                return
            if shutil.which("ydotool"):
                subprocess.run(["ydotool", "key", "29:1", "47:1", "47:0", "29:0"], check=True)
                return
        if shutil.which("xdotool"):
            subprocess.run(["xdotool", "key", "--clearmodifiers", "ctrl+v"], check=True)
            return
        raise RuntimeError("No paste helper found (install wtype/ydotool for Wayland or xdotool for X11).")

    def foreground_hwnd() -> int:
        return 0


def set_clipboard(text: str):
    pyperclip.copy(text)
