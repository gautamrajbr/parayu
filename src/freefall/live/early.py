"""The first plain command of a sentence, read while the user is still talking.

"Open Chrome and find me a flight": `open "Google Chrome"` can run at the
word "and". Only commands that change nothing the user could lose are read
here: opening a well-known app, website or folder, a new, next or previous
browser tab, zoom, one page of scrolling, the PC's volume, and closing a
browser tab (ctrl+shift+t brings it back). Everything else waits for the model.

Windows only. No I/O: LiveAgent decides when to ask and runs the line through
the same path as the model's own.
"""

from __future__ import annotations

import re

from .. import instant

# Spoken name -> the name Start shows.
APPS = {
    "chrome": "Google Chrome",
    "google chrome": "Google Chrome",
    "edge": "Microsoft Edge",
    "microsoft edge": "Microsoft Edge",
    "firefox": "Firefox",
    "brave": "Brave",
    "opera": "Opera Browser",
    "antigravity": "Antigravity",
    "anti gravity": "Antigravity",
    "antigravity ide": "Antigravity IDE",
    "anti gravity ide": "Antigravity IDE",
    "ide antigravity": "Antigravity IDE",
    "cursor": "Cursor",
    "vs code": "Visual Studio Code",
    "visual studio code": "Visual Studio Code",
    "notepad": "Notepad",
    "calculator": "Calculator",
    "paint": "Paint",
    "task manager": "Task Manager",
    "excel": "Excel",
    "word": "Word",
    "powerpoint": "PowerPoint",
    "figma": "Figma",
    "photoshop": "Photoshop",
    "vlc": "VLC media player",
    "obs": "OBS Studio",
    "obs studio": "OBS Studio",
    "steam": "Steam",
    "spotify": "Spotify",
    "telegram": "Telegram",
    "whatsapp": "WhatsApp",
}
# Spoken name -> address, for the default browser.
SITES = {
    "youtube": "https://www.youtube.com",
    "gmail": "https://mail.google.com",
    "google drive": "https://drive.google.com",
    "google maps": "https://maps.google.com",
    "google calendar": "https://calendar.google.com",
    "google docs": "https://docs.google.com",
    "google sheets": "https://sheets.google.com",
    "chatgpt": "https://chatgpt.com",
    "chat gpt": "https://chatgpt.com",
    "claude": "https://claude.ai",
    "gemini": "https://gemini.google.com",
    "github": "https://github.com",
    "whatsapp web": "https://web.whatsapp.com",
    "instagram": "https://www.instagram.com",
    "facebook": "https://www.facebook.com",
    "linkedin": "https://www.linkedin.com",
    "twitter": "https://x.com",
    "reddit": "https://www.reddit.com",
    "netflix": "https://www.netflix.com",
}
_FOLDERS = {name: name.capitalize() for name in ("downloads", "documents", "pictures", "videos", "music")}
# Browser -> the app name the Windows client reports for it in front.
_FRONT = {
    "Google Chrome": ("chrome", "google chrome"),
    "Microsoft Edge": ("msedge", "microsoft edge"),
    "Firefox": ("firefox", "mozilla firefox"),
    "Brave": ("brave", "brave browser"),
    "Opera Browser": ("opera", "opera browser"),
}
# Where the first command ends and the rest of the request begins.
_NEXT = re.compile(r"\s*,\s|,?\s+(?:and|then)\b", re.I)
_OPEN = re.compile(
    r"^(?:open|launch|start)(?:\s+up)?\s+(?:the\s+|my\s+)?(.+?)(?:\s+(?:app|browser|website|folder))?$", re.I
)
_GO_TO = re.compile(r"^go\s+to\s+(.+?)(?:\s+website)?$", re.I)
_NEW_TAB = re.compile(r"^(?:open\s+)?(?:up\s+)?(?:a\s+)?new\s+tab(?:\s+(?:in|on)\s+(.+?)(?:\s+browser)?)?$", re.I)
_SCROLL = re.compile(
    r"^(?:(?:just|keep|continue)\s+)?scroll(?:ing)?(?:\s+(?:it|this|the\s+page|this\s+page|the\s+screen))?"
    r"(?:\s+(?P<way>up|down))?(?:\s+(?:more|again|the\s+page|this\s+page))?(?:\s+(?:please|now))?$",
    re.I,
)
_SCROLL_END = re.compile(
    r"^(?:scroll|go)(?:\s+(?:up|down))?(?:\s+all\s+the\s+way)?\s+to\s+the\s+(?:very\s+)?(?P<end>top|bottom|end)"
    r"(?:\s+of\s+(?:the|this)\s+page)?$",
    re.I,
)
# The volume keys work in every app; in a player the arrow keys may seek instead.
_VOLUME = re.compile(
    r"^(?:(?:turn|bring|put)\s+(?:(?:the\s+)?(?:volume|sound)|it)\s+(?P<a>up|down)"
    r"|(?:turn|bring)\s+(?P<b>up|down)\s+the\s+(?:volume|sound)"
    r"|(?:the\s+)?volume\s+(?P<c>up|down)"
    r"|(?P<d>increase|raise|reduce|lower|decrease)\s+(?:the\s+)?(?:volume|sound)"
    r"|make\s+it\s+(?P<e>louder|quieter))(?P<f>\s+a\s+(?:little|bit|little\s+bit|lot))?$",
    re.I,
)
_LOUDER = frozenset({"up", "increase", "raise", "louder"})
_CLOSE_TAB = re.compile(r"^close\s+(?:(?:this|the|that|current|the\s+current)\s+)?(?:browser\s+)?tab$", re.I)
_KEEP_OPEN = re.compile(r"\b(?:don['\u2019]?t|do\s+not|never)\s+(?:\w+\s+)?(?:close|quit|exit)\b", re.I)
_TAB_OR_ZOOM = frozenset({("control", "tab"), ("control", "shift", "tab"), ("control", "="), ("control", "-")})


def _app(front: str | None) -> str:
    return re.sub(r"\.exe$", "", front.strip().lower()) if isinstance(front, str) else ""


def _command(said: str, front: str | None) -> str | None:
    text = instant._POLITE.sub("", " ".join(said.split())).rstrip(" .!,")
    if m := _NEW_TAB.match(text):
        named = APPS.get(m[1].lower()) if m[1] else None
        if m[1] and named not in _FRONT:
            return None
        if instant.is_browser(front) and (named is None or _app(front) in _FRONT[named]):
            return "press ctrl+t"
        # Another browser may be open already: the model switches to it, then opens the tab.
        return None
    if (m := _SCROLL_END.match(text)) and instant.is_browser(front):
        return "press home" if m["end"].lower() == "top" else "press end"
    if m := _GO_TO.match(text):
        site = SITES.get(m[1].lower())
        return f'open "{site}"' if site else None
    if m := _OPEN.match(text):
        name = m[1].lower()
        if name in ("file explorer", "explorer"):
            return "press win+e"
        target = APPS.get(name) or SITES.get(name) or _FOLDERS.get(name)
        return f'open "{target}"' if target else None
    if m := _SCROLL.match(text):
        return "press pageup" if (m["way"] or "").lower() == "up" else "press pagedown"
    if m := _VOLUME.match(text):
        way = next(m[k] for k in "abcde" if m[k]).lower()
        times = 12 if (m["f"] or "").endswith("lot") else 3 if m["f"] else 5
        return "\n".join(["press volumeup" if way in _LOUDER else "press volumedown"] * times)
    if _CLOSE_TAB.match(text):
        return "press ctrl+w" if instant.is_browser(front) else None
    intent = instant.match(text, platform="windows", app=front)
    if intent is not None and intent.kind == "press" and intent.keys in _TAB_OR_ZOOM:
        return "press " + "+".join("ctrl" if k == "control" else k for k in intent.keys)
    return None


def first_command(said: str, front: str | None = None, *, paused: bool = False) -> str | None:
    """The command line for the first command in `said`, or None.

    A command counts once the user has moved on to the next one ("... and"),
    or, with `paused`, when it is all that was said. `front` is the app in
    front as the client reports it."""
    if m := _NEXT.search(said):
        return _command(said[: m.start()], front)
    return _command(said, front) if paused else None


def asks_to_keep_open(said: str) -> bool:
    """The person's own words say not to close something."""
    return bool(_KEEP_OPEN.search(said))


def _plain(line: str) -> str:
    text = " ".join(re.sub(r"[\"'\u201c\u201d\u2018\u2019]", "", str(line)).lower().split())
    if m := re.match(r"^open (.+)$", text):
        name = m[1]
        if name in ("file explorer", "explorer"):
            return "press win+e"
        target = (APPS.get(name) or SITES.get(name) or name).lower()
        return "open " + re.sub(r"^https?://(?:www\.)?", "", target).rstrip("/")
    if m := re.match(r"^scroll\b.*\s(-?\d+)$", text):
        return "press pageup" if m[1].startswith("-") else "press pagedown"
    if text.startswith("press "):
        keys = text[6:].replace("control", "ctrl").replace(" ", "")
        return "press " + {"pgdn": "pagedown", "pgup": "pageup"}.get(keys, keys)
    return text


def same_step(ran: str, line: str) -> bool:
    """Whether the model's `line` is the step that already ran as `ran`
    (several presses of one key are one step)."""
    return _plain(ran.split("\n")[0]) == _plain(line)


def scrolls(line: str) -> bool:
    return _plain(line) in ("press pagedown", "press pageup")
