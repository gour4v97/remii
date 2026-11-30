"""Formal vs informal tone formatting (ported from VoxFlow)."""
from __future__ import annotations

import re

_INFORMAL_SUBS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bby the way\b", re.IGNORECASE), "btw"),
    (re.compile(r"\bfor your information\b", re.IGNORECASE), "fyi"),
    (re.compile(r"\bbe right back\b", re.IGNORECASE), "brb"),
    (re.compile(r"\bas soon as possible\b", re.IGNORECASE), "asap"),
    (re.compile(r"\bin my opinion\b", re.IGNORECASE), "imo"),
    (re.compile(r"\bon my way\b", re.IGNORECASE), "omw"),
    (re.compile(r"\bthank you\b", re.IGNORECASE), "thanks"),
]


def apply_tone(text: str, tone: str = "formal") -> str:
    """Apply 'formal' (unchanged) or 'informal' (abbreviations + no trailing period)."""
    if tone != "informal":
        return text
    out = text
    for pat, repl in _INFORMAL_SUBS:
        out = pat.sub(repl, out)
    out = out.strip()
    if out.endswith(".") and not out.endswith("..."):
        out = out[:-1]
    return out
