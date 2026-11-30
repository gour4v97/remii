"""GitHub star prompt state machine (20 dictations across 3 days, 30-day snooze)."""
from __future__ import annotations

import json
import os
from datetime import date, timedelta
from pathlib import Path

from voicecore import config

DICTATIONS_NEEDED = 20
DAYS_NEEDED = 3
SECOND_CHANCE_AFTER_DAYS = 30
CLOSES_FOR_GOOD = 2


class StarPrompt:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or (config.APPDATA / "star.json")
        self.dictations = 0
        self.days: list[str] = []
        self.answered = False
        self.notified = False
        self.closes = 0
        self.returns_on: str | None = None
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            self.dictations = int(data.get("dictations", 0))
            self.days = [str(d) for d in data.get("days", [])][:DAYS_NEEDED]
            self.answered = bool(data.get("answered", False))
            self.notified = bool(data.get("notified", False))
            self.closes = int(data.get("closes", 0))
            self.returns_on = data.get("returns_on")
        except Exception:
            pass

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(
                {
                    "dictations": self.dictations,
                    "days": self.days,
                    "answered": self.answered,
                    "notified": self.notified,
                    "closes": self.closes,
                    "returns_on": self.returns_on,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        os.replace(tmp, self.path)

    def record_dictation(self, today: date | None = None) -> None:
        today = today or date.today()
        if self.dictations < DICTATIONS_NEEDED:
            self.dictations += 1
        ds = today.isoformat()
        if ds not in self.days and len(self.days) < DAYS_NEEDED:
            self.days.append(ds)
        self._save()

    def show(self, today: date | None = None, enabled: bool = True) -> bool:
        if not enabled or self.answered or self.closes >= CLOSES_FOR_GOOD:
            return False
        if self.dictations < DICTATIONS_NEEDED or len(self.days) < DAYS_NEEDED:
            return False
        if self.returns_on:
            today = today or date.today()
            if today.isoformat() < self.returns_on:
                return False
        return True

    def close(self, today: date | None = None) -> None:
        today = today or date.today()
        self.closes = min(CLOSES_FOR_GOOD, self.closes + 1)
        if self.closes == 1:
            self.returns_on = (today + timedelta(days=SECOND_CHANCE_AFTER_DAYS)).isoformat()
        else:
            self.returns_on = None
        self._save()

    def mark_starred(self) -> None:
        self.answered = True
        self._save()
