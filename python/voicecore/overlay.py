"""Floating borderless recording pill overlay (tkinter, zero extra deps)."""
from __future__ import annotations

import queue
import threading

_COLORS = {
    "recording": ("#E5484D", "Recording..."),
    "handsFree": ("#E5484D", "Hands-free"),
    "processing": ("#F5A623", "Transcribing..."),
    "done": ("#30A46C", "Done"),
    "error": ("#E5484D", "Error"),
}


class PillOverlay:
    """Thread-safe floating status pill at the bottom-centre of the primary screen."""

    def __init__(self) -> None:
        self._q: queue.Queue[tuple[str, str | None]] = queue.Queue()
        self._started = False
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self) -> None:
        if not self._started:
            self._started = True
            self._thread.start()

    def show(self, state: str, text: str | None = None) -> None:
        self.start()
        self._q.put((state, text))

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
            lbl.pack(side="left", padx=(0, 14), pady=6)
            root.withdraw()

            def poll() -> None:
                try:
                    while True:
                        state, custom = self._q.get_nowait()
                        if state == "idle":
                            root.withdraw()
                        else:
                            color, default_txt = _COLORS.get(state, ("#4A90D9", state))
                            dot.config(fg=color)
                            lbl.config(text=custom or default_txt)
                            root.update_idletasks()
                            sw = root.winfo_screenwidth()
                            sh = root.winfo_screenheight()
                            w = root.winfo_reqwidth()
                            h = root.winfo_reqheight()
                            root.geometry(f"{w}x{h}+{(sw - w) // 2}+{sh - h - 48}")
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
