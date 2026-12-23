"""Text delivery on Windows: SendInput (Unicode) + clipboard."""
import ctypes
import time

import pyperclip

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", ctypes.c_ushort), ("wScan", ctypes.c_ushort),
                ("dwFlags", ctypes.c_uint), ("time", ctypes.c_uint),
                ("dwExtraInfo", ctypes.c_void_p)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", ctypes.c_int), ("dy", ctypes.c_int),
                ("mouseData", ctypes.c_uint), ("dwFlags", ctypes.c_uint),
                ("time", ctypes.c_uint), ("dwExtraInfo", ctypes.c_void_p)]


class _INPUTUNION(ctypes.Union):
    # MOUSEINPUT is never sent, but it is the largest member: without it INPUT is
    # smaller than Win32 expects and SendInput rejects every call.
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT)]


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
        # wScan holds one UTF-16 unit, so emoji go out as a surrogate pair
        utf16 = ch.encode("utf-16-le", "surrogatepass")
        for i in range(0, len(utf16), 2):
            unit = int.from_bytes(utf16[i:i + 2], "little")
            inputs.append(_key(0, unit, KEYEVENTF_UNICODE))
            inputs.append(_key(0, unit, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP))
    if not inputs:
        return
    arr = (INPUT * len(inputs))(*inputs)
    sent = user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))
    if sent != len(inputs):
        raise RuntimeError(f"SendInput delivered {sent}/{len(inputs)} — focused window may be elevated")


def foreground_hwnd() -> int:
    return user32.GetForegroundWindow()


def set_clipboard(text: str):
    pyperclip.copy(text)
