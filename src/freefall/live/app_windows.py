"""The open windows of this PC, for Live in Drive: which app is in front, bring
an open app forward instead of starting it again, and tile windows.

No input is injected: windows are asked for by handle and the result is read
back, so a caller is never told that something moved when it did not. Windows
only; the Win32 calls are behind `Win32`, which tests replace.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass

from .paint import APPS as PAINT

SIDES = ("left", "right", "top", "bottom", "maximize", "minimize", "restore")
SETTLE_S = 0.8  # how long a window may take to come forward or to move
SLACK_PX = 24  # apps snap their size to a grid or keep a small edge
# Programs whose window title is not the app's own name (a tab, a document).
_BROWSERS = frozenset({"chrome", "msedge", "firefox", "brave", "opera", "vivaldi", "arc"})
_SHELL = frozenset({"textinputhost", "searchhost", "startmenuexperiencehost", "shellexperiencehost", "nvidia overlay"})
_LINK = re.compile(r"^[a-z][a-z0-9+.-]*:|[\\/]", re.I)


@dataclass(frozen=True)
class AppWindow:
    handle: int
    exe: str  # the program's file name without .exe, lower case
    name: str  # its product name ("Google Chrome"), or ""
    title: str


def _words(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9+#]+", text.lower()))


def _names(w: AppWindow) -> list[str]:
    names = [_words(w.exe), _words(w.name)]
    if w.exe not in _BROWSERS:
        names.append(_words(re.split(r"\s[-\u2013\u2014]\s", w.title)[-1]))
    return [n for n in names if n]


def pick(windows: list[AppWindow], wanted: str) -> AppWindow | None:
    """The window of the app `wanted` names, the most recently used first: its
    exact name, else a longer name that starts with it ("Antigravity" for
    Antigravity IDE). A tab or document title never counts as an app name."""
    return next(iter(of_app(windows, wanted)), None)


def of_app(windows: list[AppWindow], wanted: str) -> list[AppWindow]:
    """Every window of that app, in the order given (see `pick`)."""
    if _LINK.search(wanted.strip()):
        return []
    # The taskbar's wording: "Gautam - Chrome - 6 running windows" is Chrome.
    short = re.sub(r"\s-\s\d+ running windows?.*$", "", wanted.strip(), flags=re.I)
    if (last := re.split(r"\s[-\u2013\u2014]\s", short)[-1]) != wanted.strip():
        return of_app(windows, last)
    want = _words(re.sub(r"\.exe$", "", wanted.strip(), flags=re.I))
    if not want:
        return []
    exact = [w for w in windows if want in _names(w)]
    return exact or [w for w in windows if any(n.startswith(want + " ") for n in _names(w))]


def _page(w: AppWindow) -> str:
    """The page a browser window shows: "(82) WhatsApp - Google Chrome" is "whatsapp"."""
    return _words(re.sub(r"^\(\d+\)\s*", "", AppWindows._title(w)))


def titled(windows: list[AppWindow], words: str) -> AppWindow | None:
    """The first window whose title has all of `words` ("whatsapp")."""
    want = _words(words).split()
    return next((w for w in windows if want and set(want) <= set(_words(w.title).split())), None)


def tile(area: tuple[int, int, int, int], side: str) -> tuple[int, int, int, int]:
    """The rectangle (x, y, w, h) of one half of the work area."""
    x, y, w, h = area
    left, top = w // 2, h // 2
    return {
        "left": (x, y, left, h),
        "right": (x + left, y, w - left, h),
        "top": (x, y, w, top),
        "bottom": (x, y + top, w, h - top),
    }[side]


class AppWindows:
    def __init__(self, win32=None, hidden=()):
        self.api = win32 if win32 is not None else Win32()
        # Programs the person never shares (exe names, lower case): the model
        # is not told they are open and cannot reach their windows.
        self.hidden = frozenset(hidden)
        self._seen: dict[int, int] = {}  # handle: when first seen, so numbers stay put

    def windows(self) -> list[AppWindow]:
        """Open app windows, the most recently used first, without this app's
        own and the hidden ones."""
        skip = _SHELL | self.hidden
        found = [w for w in self.api.windows() if not w.exe.startswith("jumpmaster") and w.exe not in skip]
        for w in found:
            self._seen.setdefault(w.handle, len(self._seen))
        return found

    def numbered(self, app: str) -> list[AppWindow]:
        """The windows of `app` as window 1, 2, 3...: the most recently used
        first when first asked, then the same numbers while they stay open."""
        return sorted(of_app(self.windows(), app), key=lambda w: self._seen[w.handle])

    def titles(self, app: str) -> list[str]:
        """ "1: WhatsApp", "2: Inbox": the windows of one app, numbered."""
        return [f"{n}: {self._title(w)}" for n, w in enumerate(self.numbered(app), 1)]

    @staticmethod
    def _title(w: AppWindow) -> str:
        return re.sub(r"\s[-\u2013\u2014]\s[^-\u2013\u2014]*$", "", w.title)[:80]

    def find(self, app: str, which: str = "") -> AppWindow | None:
        """The window meant: of `app`, by its number, "next" or words in its
        title; without `which` the app's most recent one, else the window
        with that title ("WhatsApp" is a page in a browser window)."""
        windows, which = self.windows(), which.strip().lower()
        mine = self.numbered(app)
        if not which:
            return pick(windows, app) or (None if _LINK.search(app) else titled(windows, app))
        if which.isdigit():
            return mine[int(which) - 1] if 0 < int(which) <= len(mine) else None
        if which in ("next", "other"):
            at = next((i for i, w in enumerate(mine) if w.handle == self.api.foreground()), -1)
            return mine[(at + 1) % len(mine)] if mine else None
        return titled([w for w in windows if w in mine] if mine else windows, which)

    def front_is_an_app(self) -> bool:
        """An app window is in front: not the desktop, this app or a hidden one."""
        h = self.api.foreground()
        return any(w.handle == h for w in self.windows())

    def canvas(self) -> tuple[tuple[int, int, int, int], tuple[int, int] | None, tuple[int, int, int, int]] | None:
        """The Paint window in front: its canvas, where its pencil button is
        (None when a pencil or brush is already chosen) and its display."""
        h = self.api.foreground()
        if not any(w.handle == h and w.exe in PAINT for w in self.windows()):
            return None
        found = self.api.paint_canvas(h)
        return None if found is None else (*found, self.api.display(h))

    def go(self, app: str, which: str = "") -> AppWindow | None:
        """Bring the window `find` names to the front, or None."""
        w = self.find(app, which)
        return w if w is not None and self._raise(w) else None

    def names(self) -> list[str]:
        return list(dict.fromkeys(w.name or w.exe for w in self.windows()))

    def front(self) -> str | None:
        """The program in front ("chrome"), or None."""
        h = self.api.foreground()
        return next((w.exe for w in self.api.windows() if w.handle == h), None)

    def switch(self, app: str) -> AppWindow | None:
        """Bring an open window of `app` to the front. None: it is not open, or
        Windows did not let it come forward."""
        windows = self.windows()
        # Not an app: a page of exactly that name in front of its browser window.
        page = (w for w in windows if w.exe in _BROWSERS and _page(w) == _words(app))
        w = pick(windows, app) or (next(page, None) if _words(app) else None)
        return w if w is not None and self._raise(w) else None

    def _raise(self, w: AppWindow) -> bool:
        if self.api.foreground() == w.handle and not self.api.minimized(w.handle):
            return True
        self.api.raise_window(w.handle)
        return self._until(lambda: self.api.foreground() == w.handle)

    def arrange(self, side: str, app: str = "", which: str = "") -> tuple[bool, str]:
        """Put the window of `app` (the one in front when empty) on one half of
        its display, or maximize, minimize or restore it. (worked, what happened)."""
        if side not in SIDES:
            return False, "action must be one of: switch, list, " + ", ".join(SIDES)
        windows = self.windows()
        front = self.api.foreground()
        w = (
            self.find(app, which)
            if app.strip() or which.strip()
            else next((x for x in windows if x.handle == front), None)
        )
        if w is None:
            if mine := self.titles(app):
                return False, f"no {app} window {which}. Its windows: {'; '.join(mine)}"
            what = f"{app or which} has no open window" if app.strip() or which.strip() else "no app window is in front"
            return False, f"{what}. Open now: {', '.join(self.names()) or 'nothing'}"
        shown = w.name or w.exe
        if side in ("maximize", "minimize", "restore"):
            self.api.show(w.handle, side)
            test = {"maximize": self.api.maximized, "minimize": self.api.minimized}.get(
                side, lambda h: not self.api.maximized(h) and not self.api.minimized(h)
            )
            return (
                (True, f"{shown}: {side}d")
                if self._until(lambda: test(w.handle))
                else (False, f"{shown} did not {side}")
            )
        want = tile(self.api.work_area(w.handle), side)
        self.api.show(w.handle, "restore")
        self.api.move(w.handle, want)
        if not self._until(lambda: self._covers(w.handle, want)):
            return False, f"{shown} did not take the {side} half (it may not allow that size)"
        self._raise(w)
        return True, f"{shown} is on the {side} half"

    def _covers(self, handle: int, want) -> bool:
        return all(abs(a - b) <= SLACK_PX for a, b in zip(self.api.bounds(handle), want))

    @staticmethod
    def _until(test) -> bool:
        end = time.monotonic() + SETTLE_S
        while not test():
            if time.monotonic() > end:
                return False
            time.sleep(0.03)
        return True


class Win32:
    """The calls themselves. Coordinates are physical pixels (x, y, w, h)."""

    def __init__(self):
        import ctypes
        from ctypes import wintypes

        self.c, self.w = ctypes, wintypes
        self.user = ctypes.WinDLL("user32", use_last_error=True)
        self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self.dwm = ctypes.WinDLL("dwmapi")
        self.version = ctypes.WinDLL("version")
        H, D, P = wintypes.HWND, wintypes.DWORD, ctypes.c_void_p
        for fn, args, res in (
            (self.user.GetForegroundWindow, [], H),
            (self.user.GetWindowThreadProcessId, [H, P], D),
            (self.user.IsWindowVisible, [H], ctypes.c_int),
            (self.user.IsIconic, [H], ctypes.c_int),
            (self.user.IsZoomed, [H], ctypes.c_int),
            (self.user.GetWindow, [H, ctypes.c_uint], H),
            (self.user.GetWindowLongW, [H, ctypes.c_int], ctypes.c_long),
            (self.user.GetWindowTextW, [H, wintypes.LPWSTR, ctypes.c_int], ctypes.c_int),
            (self.user.GetWindowRect, [H, P], ctypes.c_int),
            (self.user.ShowWindowAsync, [H, ctypes.c_int], ctypes.c_int),
            (self.user.SetForegroundWindow, [H], ctypes.c_int),
            (self.user.SwitchToThisWindow, [H, ctypes.c_int], None),
            (self.user.BringWindowToTop, [H], ctypes.c_int),
            (self.user.AttachThreadInput, [D, D, ctypes.c_int], ctypes.c_int),
            (self.user.MonitorFromWindow, [H, D], P),
            (self.user.GetMonitorInfoW, [P, P], ctypes.c_int),
            (self.user.SetWindowPos, [H, H, *[ctypes.c_int] * 4, ctypes.c_uint], ctypes.c_int),
            (self.user.SetThreadDpiAwarenessContext, [P], P),
            (self.kernel.OpenProcess, [D, ctypes.c_int, D], P),
            (self.kernel.QueryFullProcessImageNameW, [P, D, wintypes.LPWSTR, P], ctypes.c_int),
            (self.kernel.CloseHandle, [P], ctypes.c_int),
            (self.dwm.DwmGetWindowAttribute, [H, D, P, D], ctypes.c_long),
            (self.version.GetFileVersionInfoSizeW, [wintypes.LPCWSTR, P], D),
            (self.version.GetFileVersionInfoW, [wintypes.LPCWSTR, D, D, P], ctypes.c_int),
            (self.version.VerQueryValueW, [P, wintypes.LPCWSTR, P, P], ctypes.c_int),
        ):
            fn.argtypes, fn.restype = args, res
        self._described: dict[str, str] = {}

    def _physical(self):
        # Per thread: the worker process itself is not DPI aware.
        self.user.SetThreadDpiAwarenessContext(self.c.c_void_p(-4))

    def foreground(self) -> int:
        return self.user.GetForegroundWindow() or 0

    def minimized(self, h: int) -> bool:
        return bool(self.user.IsIconic(h))

    def maximized(self, h: int) -> bool:
        return bool(self.user.IsZoomed(h))

    def windows(self) -> list[AppWindow]:
        found: list[int] = []
        kind = self.c.WINFUNCTYPE(self.c.c_int, self.w.HWND, self.w.LPARAM)

        def each(h, _):
            found.append(h)
            return 1

        self.user.EnumWindows(kind(each), 0)  # top of the stack first
        return [w for h in found if (w := self._window(h)) is not None]

    def _window(self, h: int) -> AppWindow | None:
        if not self.user.IsWindowVisible(h) or self.user.GetWindow(h, 4) or self.user.GetWindowLongW(h, -20) & 0x80:
            return None  # hidden, owned by another window, or a tool window
        cloaked = self.w.DWORD()
        self.dwm.DwmGetWindowAttribute(h, 14, self.c.byref(cloaked), 4)
        title = self.c.create_unicode_buffer(512)
        if cloaked.value or not self.user.GetWindowTextW(h, title, 512) or title.value == "Program Manager":
            return None
        path = self._path(h)
        exe = re.sub(r"\.exe$", "", path.rsplit("\\", 1)[-1], flags=re.I).lower()
        return AppWindow(h, exe, "" if exe == "applicationframehost" else self._description(path), title.value)

    def _path(self, h: int) -> str:
        pid = self.w.DWORD()
        self.user.GetWindowThreadProcessId(h, self.c.byref(pid))
        p = self.kernel.OpenProcess(0x1000, 0, pid.value)
        if not p:
            return ""
        try:
            text, n = self.c.create_unicode_buffer(1024), self.w.DWORD(1024)
            return text.value if self.kernel.QueryFullProcessImageNameW(p, 0, text, self.c.byref(n)) else ""
        finally:
            self.kernel.CloseHandle(p)

    def _description(self, path: str) -> str:
        """The program's own name from its file (FileDescription)."""
        if path in self._described:
            return self._described[path]
        name = ""
        size = self.version.GetFileVersionInfoSizeW(path, None) if path else 0
        data = self.c.create_string_buffer(size or 1)
        if size and self.version.GetFileVersionInfoW(path, 0, size, data):
            at, n = self.c.c_void_p(), self.w.UINT()
            if (
                self.version.VerQueryValueW(data, "\\VarFileInfo\\Translation", self.c.byref(at), self.c.byref(n))
                and n.value >= 4
            ):
                lang, page = (self.c.c_ushort * 2).from_address(at.value)
                key = f"\\StringFileInfo\\{lang:04x}{page:04x}\\FileDescription"
                if self.version.VerQueryValueW(data, key, self.c.byref(at), self.c.byref(n)) and n.value:
                    name = self.c.wstring_at(at.value).strip()
        self._described[path] = name
        return name

    def raise_window(self, h: int) -> None:
        from ..act.windows import _mouse_input

        if self.minimized(h):
            self.user.ShowWindowAsync(h, 9)
        if self.user.SetForegroundWindow(h) and self.foreground() == h:
            return
        # Keys sent to a Store app (Calculator) lock the front to it: 3 of 3
        # calls failed after typing there. A mouse event that moves nothing,
        # from this process, lifts that; it is tagged as the app's own.
        still = _mouse_input(0)
        self.user.SendInput(1, self.c.byref(still), self.c.sizeof(still))
        if self.user.SetForegroundWindow(h) and self.foreground() == h:
            return
        # Windows lets only the thread in front hand the front on: join it for the call.
        mine = self.kernel.GetCurrentThreadId()
        theirs = self.user.GetWindowThreadProcessId(self.foreground(), None)
        joined = theirs and theirs != mine and self.user.AttachThreadInput(mine, theirs, 1)
        try:
            self.user.BringWindowToTop(h)
            self.user.SetForegroundWindow(h)
        finally:
            if joined:
                self.user.AttachThreadInput(mine, theirs, 0)
        if self.foreground() != h:
            self.user.SwitchToThisWindow(h, 1)

    def show(self, h: int, how: str) -> None:
        if how == "restore" and not self.minimized(h) and not self.maximized(h):
            return
        self.user.ShowWindowAsync(h, {"maximize": 3, "minimize": 6, "restore": 9}[how])
        if how == "restore":
            end = time.monotonic() + SETTLE_S
            while (self.minimized(h) or self.maximized(h)) and time.monotonic() < end:
                time.sleep(0.02)

    def work_area(self, h: int) -> tuple[int, int, int, int]:
        return self._monitor(h, 5)

    def display(self, h: int) -> tuple[int, int, int, int]:
        return self._monitor(h, 1)

    def _monitor(self, h: int, at: int) -> tuple[int, int, int, int]:
        self._physical()
        info = (self.w.DWORD * 10)()  # MONITORINFO: size, monitor, work area, flags
        info[0] = 40
        self.user.GetMonitorInfoW(self.user.MonitorFromWindow(h, 2), self.c.byref(info))
        x, y, r, b = (self.c.c_long(info[i]).value for i in range(at, at + 4))
        return x, y, r - x, b - y

    def paint_canvas(self, h: int) -> tuple[tuple[int, int, int, int], tuple[int, int] | None] | None:
        """Paint's canvas (x, y, w, h) and the middle of its pencil button,
        or None for it when a pencil or brush is chosen. Read through UI
        Automation: the element ids are Paint's own, the same in any language."""
        self._physical()
        c, P = self.c, self.c.c_void_p
        ole, text = c.OleDLL("ole32"), c.WinDLL("oleaut32")
        text.SysFreeString.argtypes = [P]

        def guid(s):
            g = (c.c_ubyte * 16)()
            ole.CLSIDFromString(c.c_wchar_p(s), c.byref(g))
            return c.byref(g)

        def call(p, i, *args, types=()):
            table = c.cast(c.cast(p, c.POINTER(P))[0], c.POINTER(P))
            return c.WINFUNCTYPE(c.c_long, P, *types)(table[i])(p, *args)

        def string(e, i):
            b = P()
            call(e, i, c.byref(b), types=[P])
            s = c.wstring_at(b.value) if b.value else ""
            text.SysFreeString(b)
            return s

        started = c.windll.ole32.CoInitializeEx(None, 0) >= 0
        held = []  # COM objects to release, the newest first
        try:
            uia, every, window, array = P(), P(), P(), P()
            ole.CoCreateInstance(
                guid("{ff48dba4-60ef-4201-aa87-54103eef594e}"),
                None,
                1,
                guid("{30cbe57d-d9d0-452a-ab13-7ac5ac4825ee}"),
                c.byref(uia),
            )
            held.append(uia)
            call(uia, 21, c.byref(every), types=[P])  # CreateTrueCondition
            held.append(every)
            if call(uia, 6, h, c.byref(window), types=[self.w.HWND, P]) or not window.value:  # ElementFromHandle
                return None
            held.append(window)
            call(window, 6, 4, every, c.byref(array), types=[c.c_int, P, P])  # FindAll, descendants
            if not array.value:
                return None
            held.append(array)
            n, found, tool = c.c_int(), {}, ""
            call(array, 3, c.byref(n), types=[P])
            for i in range(n.value):
                e, r = P(), self.w.RECT()
                call(array, 4, i, c.byref(e), types=[c.c_int, P])
                held.append(e)
                if (key := string(e, 29)) in ("image", "PencilTool"):  # AutomationId
                    call(e, 43, c.byref(r), types=[P])  # BoundingRectangle
                    found[key] = (r.left, r.top, r.right - r.left, r.bottom - r.top)
                    tool = string(e, 23).lower() if key == "image" else tool
            canvas, pencil = found.get("image"), found.get("PencilTool")
            if canvas is None or canvas[2] < 3 or canvas[3] < 3:
                return None
            ready = pencil is None or "pencil" in tool or "brush" in tool
            return canvas, None if ready else (pencil[0] + pencil[2] // 2, pencil[1] + pencil[3] // 2)
        except OSError:
            return None
        finally:
            for p in reversed(held):
                if p.value:
                    call(p, 2)  # Release
            if started:
                ole.CoUninitialize()

    def _outer(self, h: int) -> tuple[int, int, int, int]:
        self._physical()
        r = self.w.RECT()
        self.user.GetWindowRect(h, self.c.byref(r))
        return r.left, r.top, r.right - r.left, r.bottom - r.top

    def bounds(self, h: int) -> tuple[int, int, int, int]:
        """What is seen of the window, without its invisible resize border."""
        self._physical()
        r = self.w.RECT()
        if self.dwm.DwmGetWindowAttribute(h, 9, self.c.byref(r), 16):
            return self._outer(h)
        return r.left, r.top, r.right - r.left, r.bottom - r.top

    def move(self, h: int, to: tuple[int, int, int, int]) -> None:
        for _ in range(2):  # a display with another scaling resizes it once on arrival
            ox, oy, ow, oh = self._outer(h)
            bx, by, bw, bh = self.bounds(h)
            x, y, w, height = to
            self.user.SetWindowPos(
                h, None, x - (bx - ox), y - (by - oy), w + (ow - bw), height + (oh - bh), 0x0014
            )  # no z-order change, no activation
