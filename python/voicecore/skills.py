"""Skills: extra voice commands, built in or added by the user as small TOML files.

A user skill is a file in %APPDATA%\\remii-suite-py\\skills, for example:

    name = "cricket"
    triggers = ["cricket score", "score batao"]

    [action]
    type = "open_url"            # open_url | open_app | speak
    url = "https://www.cricbuzz.com"
    search_url = "https://www.google.com/search?q=cricket+{query}"   # optional
    spoken = "opening cricket scores"

A skill can open a web page, open an app from APPS, or say something. It cannot
run other programs, so a skill file from someone else can't run code.
"""
from __future__ import annotations

import os
import subprocess
import tomllib
import urllib.parse
from dataclasses import dataclass
from pathlib import Path

from . import config

APPS = {
    "calculator": "calc.exe",
    "notepad": "notepad.exe",
    "paint": "mspaint.exe",
    "file explorer": "explorer.exe",
    "task manager": "taskmgr.exe",
    "windows settings": "ms-settings:",
}


@dataclass(frozen=True)
class Skill:
    name: str
    triggers: tuple[str, ...]
    type: str
    target: str = ""
    search_url: str = ""
    spoken: str = ""

    def match(self, text: str) -> str | None:
        """The words after the trigger ("" for none), or None when it doesn't match."""
        for trigger in self.triggers:
            if text == trigger:
                return ""
            # Extra words only mean something to a skill that can search
            if self.search_url and text.startswith(trigger + " "):
                return text[len(trigger) + 1:].strip()
        return None


def _app(app: str, *names: str) -> Skill:
    triggers = tuple(t for n in (app, *names) for t in (n, f"open {n}", f"{n} kholo", f"{n} khol do", f"{n} open karo"))
    return Skill(app, triggers, "open_app", app, spoken=f"opening {app}")


def _site(name: str, url: str, search_url: str = "", *names: str) -> Skill:
    triggers = tuple(t for n in (name, *names) for t in (f"open {n}", f"{n} kholo", f"{n} khol do", f"{n} open karo", f"{n} search", n))
    return Skill(name, triggers, "open_url", url, search_url, f"opening {name}")


BUILTIN = (
    _app("calculator", "calc"),
    _app("notepad"),
    _app("paint"),
    _app("file explorer", "files"),
    _app("task manager"),
    _app("windows settings"),
    _site("hacker news", "https://news.ycombinator.com", "https://hn.algolia.com/?q={query}"),
    _site("hugging face", "https://huggingface.co", "https://huggingface.co/models?search={query}", "huggingface"),
    _site("stack overflow", "https://stackoverflow.com", "https://stackoverflow.com/search?q={query}", "stackoverflow"),
    _site("arxiv", "https://arxiv.org", "https://arxiv.org/search/?searchtype=all&query={query}"),
    Skill("morning digest",
          ("morning digest", "morning briefing", "daily digest", "aaj ka digest", "subah ka briefing", "aaj ki khabar"),
          "open_url", "https://news.google.com/topstories", spoken="Suprabhat! Aaj ki khabar khol raha hoon."),
)


def user_dir() -> Path:
    return config.APPDATA / "skills"


def _is_web(url: str) -> bool:
    return url.startswith(("https://", "http://"))


def parse(text: str, fallback_name: str = "skill") -> Skill:
    """Reads one skill file; raises ValueError saying what is wrong with it."""
    data = tomllib.loads(text)
    action = data.get("action")
    if not isinstance(action, dict):
        raise ValueError("it has no [action] section")
    raw = data.get("triggers")
    triggers = tuple(" ".join(str(t).lower().split()) for t in raw) if isinstance(raw, list) else ()
    triggers = tuple(t for t in triggers if t)
    if not triggers:
        raise ValueError("it has no triggers")
    name = str(data.get("name", fallback_name))
    kind = action.get("type", "open_url")
    spoken = str(action.get("spoken", name))
    if kind == "speak":
        return Skill(name, triggers, kind, spoken=spoken)
    if kind == "open_app":
        app = str(action.get("app", "")).lower()
        if app not in APPS:
            raise ValueError(f"app must be one of: {', '.join(APPS)}")
        return Skill(name, triggers, kind, app, spoken=spoken)
    if kind == "open_url":
        url, search = str(action.get("url", "")), str(action.get("search_url", ""))
        if not _is_web(url) or (search and not _is_web(search)):
            raise ValueError("url and search_url must start with https:// or http://")
        return Skill(name, triggers, kind, url, search, spoken)
    raise ValueError(f"unknown action type '{kind}' (use open_url, open_app or speak)")


def load_user() -> tuple[list[Skill], list[str]]:
    """The user's enabled skills, and a message for each file that can't be used."""
    found, problems = [], []
    folder = user_dir()
    for path in sorted(folder.glob("*.toml")) if folder.is_dir() else []:
        try:
            text = path.read_text(encoding="utf-8-sig")  # Notepad may add a BOM
            if tomllib.loads(text).get("enabled", True):
                found.append(parse(text, path.stem))
        except (OSError, ValueError) as ex:
            problems.append(f"{path.name}: {ex}")
    return found, problems


def find(*texts: str) -> tuple[Skill, str] | None:
    """The first skill matching any of the texts, the user's own first."""
    for skill in (*load_user()[0], *BUILTIN):
        for text in texts:
            rest = skill.match(text)
            if rest is not None:
                return skill, rest
    return None


def url_for(skill: Skill, rest: str) -> str:
    if rest and skill.search_url:
        return skill.search_url.replace("{query}", urllib.parse.quote(rest))
    return skill.target


def open_app(app: str) -> None:
    target = APPS[app]
    if target.endswith(":"):
        os.startfile(target)
        return
    try:
        subprocess.Popen([target])
    except OSError:  # Task Manager asks for elevation, which only the shell can do
        os.startfile(target)
