"""Command grammar (English + Hinglish) → browser actions. Port of the C# CommandRouter."""
import re
import unicodedata
import urllib.parse
import urllib.request

from . import browser, skills
from .translit import to_roman

SITES = {
    "youtube": "https://www.youtube.com", "google": "https://www.google.com",
    "gmail": "https://mail.google.com", "mail": "https://mail.google.com",
    "whatsapp": "https://web.whatsapp.com", "chatgpt": "https://chatgpt.com",
    "github": "https://github.com", "instagram": "https://www.instagram.com",
    "insta": "https://www.instagram.com", "facebook": "https://www.facebook.com",
    "reddit": "https://www.reddit.com", "wikipedia": "https://www.wikipedia.org",
    "amazon": "https://www.amazon.in", "flipkart": "https://www.flipkart.com",
    "twitter": "https://x.com", "x": "https://x.com",
    "linkedin": "https://www.linkedin.com", "netflix": "https://www.netflix.com",
    "hotstar": "https://www.hotstar.com", "maps": "https://www.google.com/maps",
    "drive": "https://drive.google.com", "spotify": "https://open.spotify.com",
    # browser-internal pages
    "history": "chrome://history", "downloads": "chrome://downloads",
    "bookmarks": "chrome://bookmarks", "settings": "chrome://settings",
    "extensions": "chrome://extensions",
}

CLICK_JS = ("(function(){var q=__Q__;var els=document.querySelectorAll('a,button,[role=button],"
            "input[type=submit]');for(var i=0;i<els.length;i++){var e=els[i];if(!e.offsetParent)continue;"
            "var txt=((e.innerText||e.value||'')+'').trim().toLowerCase();"
            "if(txt&&txt.includes(q)){e.click();return 'clicked: '+txt.slice(0,40);}}"
            "return 'not found: '+q;})()")

TYPE_JS = ("(function(){var ae=document.activeElement;if(!ae||(ae.tagName!=='INPUT'&&"
           "ae.tagName!=='TEXTAREA'&&!ae.isContentEditable))return 'no input focused';"
           "document.execCommand('insertText',false,__Q__);return 'typed';})()")

FIND_JS = ("(function(){if(!window.find(__Q__))return 'not found: '+__Q__;"
           "return 'found';})()")

ZOOM_JS = ("(function(){var b=document.body;var z=parseFloat(b.style.zoom)||1;"
           "if(__M__==='in')z=Math.min(3,z+0.1);else if(__M__==='out')z=Math.max(0.3,z-0.1);else z=1;"
           "b.style.zoom=z;return 'zoom '+(z*100).toFixed(0)+' percent';})()")

VOLUME_JS = ("(function(){var el=document.querySelector('video')||document.querySelector('audio');"
             "if(!el)return 'no media on this page';"
             "if(__D__===0){el.muted=!el.muted;return el.muted?'muted':'unmuted';}"
             "el.muted=false;el.volume=Math.min(1,Math.max(0,el.volume+__D__));"
             "return 'volume '+(el.volume*100).toFixed(0)+' percent';})()")


# Whisper writes Hindi speech in Devanagari, English words included. Letter-by-letter
# romanizing gives spellings the grammar doesn't know ("yutyub", "agala"), so the words
# it uses are mapped first. Keys have no nukta, and anusvara in place of chandrabindu.
SPOKEN_WORDS = {
    # sites and apps
    "यूट्यूब": "youtube", "यूटयूब": "youtube", "गूगल": "google", "जीमेल": "gmail", "मेल": "mail",
    "व्हाट्सएप": "whatsapp", "व्हाट्सऐप": "whatsapp", "वॉट्सऐप": "whatsapp", "वाट्सएप": "whatsapp",
    "इंस्टाग्राम": "instagram", "इंस्टा": "insta", "फेसबुक": "facebook", "ट्विटर": "twitter",
    "विकिपीडिया": "wikipedia", "अमेजन": "amazon", "अमेजॉन": "amazon", "फ्लिपकार्ट": "flipkart",
    "नेटफ्लिक्स": "netflix", "हॉटस्टार": "hotstar", "स्पॉटिफाई": "spotify", "लिंक्डइन": "linkedin",
    "गिटहब": "github", "रेडिट": "reddit", "चैटजीपीटी": "chatgpt", "मैप्स": "maps", "ड्राइव": "drive",
    "हिस्ट्री": "history", "डाउनलोड्स": "downloads", "बुकमार्क्स": "bookmarks", "सेटिंग्स": "settings",
    "सेटिंग": "settings", "विंडोज": "windows", "कैलकुलेटर": "calculator", "कैल्कुलेटर": "calculator",
    "नोटपैड": "notepad", "पेंट": "paint", "फाइल": "file", "एक्सप्लोरर": "explorer", "टास्क": "task",
    "मैनेजर": "manager", "हैकर": "hacker", "न्यूज": "news", "हगिंग": "hugging", "फेस": "face",
    "स्टैक": "stack", "ओवरफ्लो": "overflow",
    # English command words
    "ओपन": "open", "क्लोज": "close", "टैब": "tab", "टैप": "tab", "न्यू": "new", "नेक्स्ट": "next",
    "पेज": "page", "स्क्रॉल": "scroll", "डाउन": "down", "अप": "up", "रिफ्रेश": "refresh", "रीफ्रेश": "refresh",
    "रिलोड": "reload", "प्ले": "play", "पॉज": "pause", "म्यूट": "mute", "अनम्यूट": "unmute",
    "वॉल्यूम": "volume", "वीडियो": "video", "विडियो": "video", "म्यूजिक": "music", "जूम": "zoom",
    "इन": "in", "आउट": "out", "क्लिक": "click", "टाइप": "type", "सर्च": "search", "फाइंड": "find",
    "कॉपी": "copy", "प्रिंट": "print", "सेलेक्ट": "select", "टाइम": "time", "डेट": "date",
    "टाइटल": "title", "स्क्रीन": "screen", "फुल": "full", "मॉर्निंग": "morning", "डाइजेस्ट": "digest",
    # Hindi command words
    "अगला": "agla", "अगले": "agle", "पिछला": "pichla", "पिछले": "pichle", "वापस": "wapas", "पीछे": "peeche",
    "ऊपर": "upar", "सबसे": "sabse", "बाएं": "bayen", "दाएं": "dayen", "आवाज": "awaaz", "बढाओ": "badhao",
    "गाना": "gaana", "कितने": "kitne", "बडा": "bada", "छोटा": "chhota", "ढूंढो": "dhundo",
    "लिखो": "likho", "दबाओ": "dabao", "पूरी": "poori", "फिर": "phir", "दोबारा": "dobara",
    "दुबारा": "dobara", "खबर": "khabar", "सुबह": "subah",
}


def from_speech(text: str) -> str:
    """A transcript as the grammar expects it: Roman letters, known words spelled its way."""
    text = unicodedata.normalize("NFD", text).replace("\u093c", "").replace("\u0901", "\u0902")
    text = re.sub(r"[\u0900-\u0963]+", lambda m: SPOKEN_WORDS.get(m.group(), m.group()), text)
    return to_roman(unicodedata.normalize("NFC", text)).strip()


_last_url = ""  # for "open that again"


class Outcome:
    def __init__(self, ok: bool, spoken: str, detail: str):
        self.ok, self.spoken, self.detail = ok, spoken, detail


def _is(t, *phrases):
    return t in phrases


def _starts_with(t, *prefixes):
    for p in prefixes:
        p = p.strip()
        if not p:
            continue
        if t == p:
            return ""
        if t.startswith(p + " "):
            return t[len(p) + 1:].strip()
    return None


def _looks_like_domain(s):
    return bool(re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+(/.*)?", s)) and "." in s


def ensure_cdp(cfg) -> bool:
    if browser.is_cdp_up(cfg["cdp_port"]):
        return True
    if not cfg.get("auto_launch_browser", True):
        return False
    exe = browser.find_browser_exe()
    if not exe:
        return False
    from . import config
    profile = None if cfg.get("browser_profile", "remii") == "default" else str(config.LOCALAPPDATA / "browser-profile")
    return browser.launch(exe, cfg["cdp_port"], profile)


def _open(cfg, url, spoken) -> Outcome:
    if not ensure_cdp(cfg):
        return Outcome(False, "browser not reachable", f"no CDP on port {cfg['cdp_port']}")
    browser.new_tab(cfg["cdp_port"], url)
    global _last_url
    if url != "about:blank":
        _last_url = url
    return Outcome(True, spoken, url)


def _run_skill(cfg, skill, rest) -> Outcome:
    if skill.type == "open_url":
        return _open(cfg, skills.url_for(skill, rest), skill.spoken)
    if skill.type == "open_app":
        try:
            skills.open_app(skill.target)
        except Exception as ex:
            return Outcome(False, f"could not open {skill.target}", str(ex))
    return Outcome(True, skill.spoken, f"skill:{skill.name}")


def _eval(cfg, js, label) -> Outcome:
    if not ensure_cdp(cfg):
        return Outcome(False, "browser not reachable", f"no CDP on port {cfg['cdp_port']}")
    try:
        result = browser.eval_js(cfg["cdp_port"], js)
    except Exception as ex:
        return Outcome(False, f"{label} failed", str(ex))
    if not result or result == "error":
        return Outcome(False, f"{label} failed", result or "no response")
    return Outcome(True, result, result)


def run(text: str, cfg, use_skills: bool = True) -> Outcome:
    # Whisper ends a sentence with a full stop: "Next tab."
    t = re.sub(r"\s+", " ", text.lower()).strip(" .,!?।")
    if not t:
        return Outcome(False, "nothing heard", "empty transcript")

    # Before "kholo" is removed below, which would turn "wapas kholo" into "wapas" (go back)
    if _is(t, "open that again", "open it again", "open again", "reopen it", "reopen that",
           "wapas kholo", "phir se kholo", "dobara kholo"):
        if not _last_url:
            return Outcome(False, "nothing to reopen yet", "no page opened since Remii started")
        return _open(cfg, _last_url, "opening it again")

    if use_skills:
        found = skills.find(t)
        if found:
            return _run_skill(cfg, *found)

    # Hinglish word order: "youtube kholo" → "youtube"
    stripped = re.sub(r"\s+(khol(?:o|a)?(?:\s+do|dena)?|open karo|khol de)$", "", t)
    if stripped != t:
        t = stripped

    if _is(t, "next tab", "agla tab", "agle tab", "next tab kholo"):
        return _step_tab(cfg, +1)
    if _is(t, "previous tab", "pichla tab", "pichle tab", "last tab"):
        return _step_tab(cfg, -1)
    if _is(t, "new tab", "naya tab", "naya tab kholo", "new tab kholo"):
        return _open(cfg, "about:blank", "new tab")
    if _is(t, "close tab", "tab band karo", "tab band", "band karo", "close tab karo"):
        return _close_tab(cfg)
    if _is(t, "refresh", "refresh karo", "reload", "reload karo"):
        return _eval(cfg, "location.reload(); 'refreshing'", "refreshing page")
    if _is(t, "go back", "back", "wapas jao", "wapas", "peeche jao"):
        return _eval(cfg, "history.back(); 'going back'", "going back")
    if _is(t, "forward", "aage jao", "go forward"):
        return _eval(cfg, "history.forward(); 'going forward'", "going forward")

    if "scroll" in t or _is(t, "niche", "neeche", "upar", "sabse niche", "sabse upar"):
        if "top" in t or "sabse upar" in t:
            js, label = "window.scrollTo(0,0); 'top'", "scrolled to top"
        elif "bottom" in t or "sabse niche" in t:
            js, label = "window.scrollTo(0, document.body.scrollHeight); 'bottom'", "scrolled to bottom"
        elif "up" in t or "upar" in t:
            js, label = "window.scrollBy(0,-600); 'scrolled up'", "scrolled up"
        elif "left" in t or "bayen" in t or "baen" in t:
            js, label = "window.scrollBy(-400,0); 'scrolled left'", "scrolled left"
        elif "right" in t or "dayen" in t or "dain" in t:
            js, label = "window.scrollBy(400,0); 'scrolled right'", "scrolled right"
        else:
            js, label = "window.scrollBy(0,600); 'scrolled down'", "scrolled down"
        return _eval(cfg, js, label)

    if _is(t, "play", "pause", "play karo", "pause karo", "chalao", "roko", "resume",
           "video chalao", "gaana chalao", "music chalao"):
        return _eval(cfg, "(function(){var el=document.querySelector('video')||document.querySelector('audio');"
                          "if(!el)return 'no media on this page';if(el.paused){el.play();return 'playing';}"
                          "el.pause();return 'paused';})()", "media toggle")

    click = _starts_with(t, "click karo", "click", "dabao", "press")
    if click:
        q = click.lower().replace("\\", "\\\\").replace('"', '\\"')
        return _eval(cfg, CLICK_JS.replace("__Q__", f'"{q}"'), f"clicked '{click}'")

    typ = _starts_with(t, "type karo", "type", "likho", "write")
    if typ:
        q = typ.replace("\\", "\\\\").replace('"', '\\"')
        return _eval(cfg, TYPE_JS.replace("__Q__", f'"{q}"'), f"typed '{typ}'")

    if _is(t, "read title", "title batao", "kya page hai", "what page", "which page"):
        return _eval(cfg, "document.title", "page title")

    # media: volume & mute
    if _is(t, "mute", "mute karo", "unmute", "unmute karo", "awaaz band karo"):
        return _eval(cfg, VOLUME_JS.replace("__D__", "0"), "mute toggle")
    if _is(t, "volume up", "volume badhao", "awaaz badhao", "awaaz badao"):
        return _eval(cfg, VOLUME_JS.replace("__D__", "0.1"), "volume up")
    if _is(t, "volume down", "volume kam karo", "awaaz kam karo"):
        return _eval(cfg, VOLUME_JS.replace("__D__", "-0.1"), "volume down")

    # zoom
    if _is(t, "zoom in", "zoom karo", "bada karo", "bada karo page"):
        return _eval(cfg, ZOOM_JS.replace("__M__", "'in'"), "zoom in")
    if _is(t, "zoom out", "chhota karo", "chota karo"):
        return _eval(cfg, ZOOM_JS.replace("__M__", "'out'"), "zoom out")
    if _is(t, "reset zoom", "normal zoom", "zoom reset"):
        return _eval(cfg, ZOOM_JS.replace("__M__", "'reset'"), "zoom reset")

    # fullscreen
    if _is(t, "fullscreen", "full screen", "full screen karo", "poori screen"):
        return _eval(cfg, "(function(){if(document.fullscreenElement)return 'already fullscreen';"
                          "document.documentElement.requestFullscreen();return 'fullscreen';})()",
                     "fullscreen")
    if _is(t, "exit fullscreen", "full screen band karo", "screen band karo"):
        return _eval(cfg, "(function(){if(!document.fullscreenElement)return 'not fullscreen';"
                          "document.exitFullscreen();return 'exited fullscreen';})()",
                     "exit fullscreen")

    # find on page / print / select / copy
    find = _starts_with(t, "find", "find karo", "page me dhundo", "page pe dhundo")
    if find:
        q = find.replace("\\", "\\\\").replace('"', '\\"')
        return _eval(cfg, FIND_JS.replace("__Q__", f'"{q}"'), f"find '{find}'")
    if _is(t, "print", "print karo", "print page"):
        return _eval(cfg, "window.print(); 'opening print dialog'", "print dialog")
    if _is(t, "select all", "sab select karo"):
        return _eval(cfg, "document.execCommand('selectAll')?'selected all':'select failed'", "select all")
    if _is(t, "copy", "copy karo", "copy this"):
        return _eval(cfg, "document.execCommand('copy')?'copied':'nothing selected to copy'", "copy selection")

    # local answers (no browser needed)
    if _is(t, "what time", "what time is it", "what time is it now", "what's the time", "time batao", "time kya hua", "kitne baje hain", "samay kya hai"):
        import time as _time
        now = _time.strftime("%I:%M %p").lstrip("0")
        return Outcome(True, f"it's {now}", now)
    if _is(t, "what date", "what date is it", "what date is today", "what's the date", "date batao", "aaj ki tarikh", "aaj kya tarikh hai"):
        import datetime as _dt
        today = _dt.date.today().strftime("%B %d, %Y")
        return Outcome(True, f"today is {today}", today)

    # duplicate tab
    if _is(t, "duplicate tab", "tab copy karo"):
        if not ensure_cdp(cfg):
            return Outcome(False, "browser not reachable", f"no CDP on port {cfg['cdp_port']}")
        pages = browser.tabs(cfg["cdp_port"])
        if not pages:
            return Outcome(False, "no open tabs", "empty tab list")
        return _open(cfg, pages[0]["url"], "duplicated tab")

    # "X kholo" / "open X" / "go to X" before youtube-search so "youtube kholo" opens the site
    open_payload = _starts_with(t, "open", "kholo", "khol", "launch", "jao", "go to", "goto")
    if open_payload:
        site = open_payload.strip().rstrip(".!?")
        if site.lower() in SITES:
            return _open(cfg, SITES[site.lower()], f"opening {site}")
        if _looks_like_domain(site):
            return _open(cfg, "https://" + site, f"opening {site}")
        return _open(cfg, "https://www.google.com/search?q=" + urllib.parse.quote(open_payload),
                     f"search: {open_payload}")

    yt = _starts_with(t, "youtube")
    if yt:
        return _open(cfg, "https://www.youtube.com/results?search_query=" + urllib.parse.quote(yt),
                     f"youtube: {yt}")

    search = _starts_with(t, "search karo", "search", "google", "dhundo", "dhoondo")
    if search:
        return _open(cfg, "https://www.google.com/search?q=" + urllib.parse.quote(search),
                     f"search: {search}")

    if t in SITES:
        return _open(cfg, SITES[t], f"opening {t}")
    if _looks_like_domain(t):
        return _open(cfg, "https://" + t, f"opening {t}")

    return Outcome(False, f"didn't understand: {t}", "unrecognized command")


def _step_tab(cfg, delta) -> Outcome:
    if not ensure_cdp(cfg):
        return Outcome(False, "browser not reachable", f"no CDP on port {cfg['cdp_port']}")
    pages = browser.tabs(cfg["cdp_port"])
    if not pages:
        return Outcome(False, "no open tabs", "empty tab list")
    idx = (0 + delta + len(pages)) % len(pages)
    browser.activate_tab(cfg["cdp_port"], pages[idx]["id"])
    return Outcome(True, f"tab: {pages[idx]['title']}", pages[idx]["url"])


def _close_tab(cfg) -> Outcome:
    if not ensure_cdp(cfg):
        return Outcome(False, "browser not reachable", f"no CDP on port {cfg['cdp_port']}")
    pages = browser.tabs(cfg["cdp_port"])
    if not pages:
        return Outcome(False, "no open tabs", "empty tab list")
    browser.close_tab(cfg["cdp_port"], pages[0]["id"])
    return Outcome(True, "closed tab", pages[0]["url"])
