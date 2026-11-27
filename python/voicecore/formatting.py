"""Spoken formatting commands and phonetic boost-word correction."""
from __future__ import annotations

import re

_FORMAT_RULES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bnew paragraph\b", re.IGNORECASE), "\n\n"),
    (re.compile(r"\b(?:new line|next line)\b", re.IGNORECASE), "\n"),
    (re.compile(r"\bbullet point\s*", re.IGNORECASE), "\n- "),
    (re.compile(r"\bopen quote\b", re.IGNORECASE), '"'),
    (re.compile(r"\bclose quote\b", re.IGNORECASE), '"'),
]


def apply_formatting_commands(text: str) -> str:
    """Convert spoken formatting commands into structural characters."""
    out = text
    for pat, repl in _FORMAT_RULES:
        out = pat.sub(repl, out)
    out = re.sub(r" ?\n ?", "\n", out)
    return out.strip()


def _soundex(word: str) -> str:
    w = re.sub(r"[^a-zA-Z]", "", word).upper()
    if not w:
        return ""
    table = {
        "B": "1", "F": "1", "P": "1", "V": "1",
        "C": "2", "G": "2", "J": "2", "K": "2", "Q": "2", "S": "2", "X": "2", "Z": "2",
        "D": "3", "T": "3",
        "L": "4",
        "M": "5", "N": "5",
        "R": "6",
    }
    first = w[0]
    digits = [table.get(ch, "") for ch in w[1:]]
    dedup: list[str] = []
    prev = table.get(first, "")
    for d in digits:
        if d and d != prev:
            dedup.append(d)
        prev = d
    return (first + "".join(dedup) + "000")[:4]


def apply_boost_words(text: str, terms: list[str]) -> str:
    """Apply exact case-insensitive and phonetic single-word boost-word corrections."""
    if not terms:
        return text
    ordered = sorted({t.strip() for t in terms if t.strip()}, key=len, reverse=True)
    out = text
    for term in ordered:
        out = re.sub(
            r"(?<![\w\u0900-\u097F])" + re.escape(term) + r"(?![\w\u0900-\u097F])",
            term,
            out,
            flags=re.IGNORECASE,
        )
    # Phonetic pass for single-word ASCII boost terms
    single_by_sx: dict[str, str] = {}
    for term in ordered:
        if " " not in term and term.isascii() and len(term) >= 4:
            sx = _soundex(term)
            if sx and sx not in single_by_sx:
                single_by_sx[sx] = term

    if not single_by_sx:
        return out

    def _replace_tok(m: re.Match[str]) -> str:
        tok = m.group(0)
        if not tok.isascii() or len(tok) < 4:
            return tok
        sx = _soundex(tok)
        cand = single_by_sx.get(sx)
        if cand and tok.lower() != cand.lower() and tok[0].lower() == cand[0].lower():
            return cand
        return tok

    return re.sub(r"\b[A-Za-z]{4,}\b", _replace_tok, out)
