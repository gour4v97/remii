"""Floating borderless recording pill overlay (tkinter, zero extra deps)."""
from __future__ import annotations

import queue
import threading
from typing import Any, Callable

_COLORS = {
    "recording": ("#E5484D", "Recording..."),
    "handsFree": ("#E5484D", "Hands-free"),
    "processing": ("#F5A623", "Transcribing..."),
    "done": ("#30A46C", "Done"),
    "error": ("#E5484D", "Error"),
    "move": ("#4A90D9", "Drag to move"),
}


def compute_geometry(
    sw: int, sh: int, w: int, h: int, x_frac: float | None = None, y_frac: float | None = None
) -> tuple[int, int]:
    """Return clamped (x, y) pixel top-left for the pill, defaulting to bottom-centre."""
    if x_frac is not None and y_frac is not None and 0.0 <= x_frac <= 1.0 and 0.0 <= y_frac <= 1.0:
        px = int(x_frac * sw - w / 2)
        py = int(y_frac * sh - h / 2)
    else:
        px = (sw - w) // 2
        py = sh - h - 48
    return max(0, min(sw - w, px)), max(0, min(sh - h, py))


class PillOverlay:
    """Thread-safe floating status pill with drag-to-move, save (✓), cancel (✕), and reset."""

    def __init__(self, cfg: dict[str, Any] | None = None) -> None:
        self.cfg = cfg or {}
        self._q: queue.Queue[tuple[str, Any]] = queue.Queue()
        self._started = False
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._on_save: Callable[[float, float], None] | None = None
        self._on_cancel: Callable[[], None] | None = None

    def start(self) -> None:
        if not self._started:
            self._started = True
            self._thread.start()

    def show(self, state: str, text: str | None = None) -> None:
        self.start()
        self._q.put((state, text))

    def start_move(
        self,
        on_save: Callable[[float, float], None] | None = None,
        on_cancel: Callable[[], None] | None = None,
    ) -> None:
        self._on_save = on_save
        self._on_cancel = on_cancel
        self.show("move")

    def finish_move(self) -> None:
        self.show("idle")

    def _saved_fracs(self) -> tuple[float | None, float | None]:
        x = float(self.cfg.get("overlay_x", -1.0))
        y = float(self.cfg.get("overlay_y", -1.0))
        return (x, y) if (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0) else (None, None)

    def _run(self) -> None:
        try:
            import tkinter as tk
        except Exception:
            return
        try:
            root = tk.Tk()
            root.overrideredirect(True)
            root.attributes("-topmost", True)
            root.configure(bg="#18181B")
            dot = tk.Label(root, text="●", fg="#E5484D", bg="#18181B", font=("Segoe UI", 10, "bold"))
            dot.pack(side="left", padx=(12, 6), pady=6)
            lbl = tk.Label(root, text="", fg="#FAFAFA", bg="#18181B", font=("Segoe UI", 10))
            lbl.pack(side="left", padx=(0, 10), pady=6)

            btn_frame = tk.Frame(root, bg="#18181B")
            drag = {"x": 0, "y": 0, "moving": False}

            def on_press(e):
                if drag["moving"]:
                    drag["x"], drag["y"] = e.x_root - root.winfo_x(), e.y_root - root.winfo_y()

            def on_drag(e):
                if drag["moving"]:
                    sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
                    w, h = root.winfo_width(), root.winfo_height()
                    nx = max(0, min(sw - w, e.x_root - drag["x"]))
                    ny = max(0, min(sh - h, e.y_root - drag["y"]))
                    root.geometry(f"+{nx}+{ny}")

            for w_drag in (root, dot, lbl):
                w_drag.bind("<ButtonPress-1>", on_press)
                w_drag.bind("<B1-Motion>", on_drag)

            def save_pos():
                sw, sh = max(1, root.winfo_screenwidth()), max(1, root.winfo_screenheight())
                cx = (root.winfo_x() + root.winfo_width() / 2) / sw
                cy = (root.winfo_y() + root.winfo_height() / 2) / sh
                drag["moving"] = False
                btn_frame.pack_forget()
                root.withdraw()
                if self._on_save:
                    self._on_save(round(cx, 4), round(cy, 4))

            def cancel_pos():
                drag["moving"] = False
                btn_frame.pack_forget()
                root.withdraw()
                if self._on_cancel:
                    self._on_cancel()

            tk.Button(btn_frame, text="✓", command=save_pos, bg="#30A46C", fg="#FFFFFF",
                      bd=0, padx=6, pady=1, font=("Segoe UI", 9, "bold")).pack(side="left", padx=(0, 4))
            tk.Button(btn_frame, text="✕", command=cancel_pos, bg="#E5484D", fg="#FFFFFF",
                      bd=0, padx=6, pady=1, font=("Segoe UI", 9, "bold")).pack(side="left")

            root.withdraw()

            def poll() -> None:
                try:
                    while True:
                        state, custom = self._q.get_nowait()
                        if state == "idle":
                            drag["moving"] = False
                            btn_frame.pack_forget()
                            root.withdraw()
                        else:
                            color, default_txt = _COLORS.get(state, ("#4A90D9", state))
                            dot.config(fg=color)
                            lbl.config(text=custom or default_txt)
                            if state == "move":
                                drag["moving"] = True
                                btn_frame.pack(side="left", padx=(0, 10), pady=4)
                            else:
                                drag["moving"] = False
                                btn_frame.pack_forget()
                            root.update_idletasks()
                            sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
                            w, h = root.winfo_reqwidth(), root.winfo_reqheight()
                            xf, yf = self._saved_fracs()
                            px, py = compute_geometry(sw, sh, w, h, xf, yf)
                            root.geometry(f"{w}x{h}+{px}+{py}")
                            root.deiconify()
                            if state in ("done", "error"):
                                root.after(1600, root.withdraw)
                except queue.Empty:
                    pass
                root.after(60, poll)

            root.after(60, poll)
            root.mainloop()
        except Exception:
            return
