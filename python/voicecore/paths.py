"""Where bundled resources live: source checkout vs. PyInstaller build."""
from __future__ import annotations

import sys
from pathlib import Path


def is_frozen() -> bool:
    """True when running from the PyInstaller-built .exe."""
    return bool(getattr(sys, "frozen", False))


def resource_dir() -> Path:
    """Folder that contains the bundled `ui/` directory."""
    if is_frozen():
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parent.parent
