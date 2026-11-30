"""Hold-to-talk, double-tap hands-free, and Esc-to-cancel gesture state machine."""
from __future__ import annotations

import time
from typing import Literal

Action = Literal["start", "confirm_hold", "hands_free", "stop", "cancel", "noop"]

HOLD_CONFIRM_S = 0.25
DOUBLE_TAP_S = 0.40


class GestureTracker:
    """Tracks trigger key press/release and Esc to support hold + hands-free modes."""

    def __init__(self) -> None:
        self.state: Literal["idle", "pending", "hold", "hands_free"] = "idle"
        self._down_at = 0.0
        self._last_tap_at = -1e9

    def on_press(self, now: float | None = None) -> Action:
        now = time.monotonic() if now is None else now
        if self.state == "idle":
            if (now - self._last_tap_at) <= DOUBLE_TAP_S:
                self.state = "hands_free"
                return "hands_free"
            self.state = "pending"
            self._down_at = now
            return "start"
        if self.state == "hands_free":
            self.state = "idle"
            return "stop"
        return "noop"

    def on_release(self, now: float | None = None) -> Action:
        now = time.monotonic() if now is None else now
        if self.state in ("pending", "hold"):
            if (now - self._down_at) < HOLD_CONFIRM_S and self.state == "pending":
                self._last_tap_at = now
                self.state = "idle"
                return "cancel"
            self.state = "idle"
            return "stop"
        return "noop"

    def on_escape(self) -> Action:
        if self.state != "idle":
            self.state = "idle"
            return "cancel"
        return "noop"
