"""Live in Drive arranges the PC's windows, brings an open app forward instead
of starting it again, closes a tab the person asked to close without a second
question, and is told when it says "done" without acting."""

import asyncio
import sys
from types import SimpleNamespace

import pytest

from freefall.commands import parse_line
from freefall.live.agent import NUDGE, claims_an_act, live_prompt, live_tools
from freefall.live.app_windows import AppWindow, AppWindows, pick, tile
from freefall.live.base import LiveEvent
from freefall.safety.gate import Verdict
from freefall.server.dispatch import RECHECK_REASON, WireGate
from tests.test_live_early import agent, hear, ran

IDE = AppWindow(1, "antigravity ide", "Antigravity IDE", "agent.py - project - Antigravity IDE")
TAB = AppWindow(2, "chrome", "Google Chrome", "Spotify - Web Player - Google Chrome")
SETTINGS = AppWindow(3, "applicationframehost", "", "Settings")


class Screen:
    """A 1920x1040 work area with windows on it."""

    def __init__(self, *windows, stuck=False):
        self.all, self.front, self.stuck = list(windows), windows[0].handle if windows else 0, stuck
        self.at = {w.handle: (50, 50, 800, 600) for w in windows}
        self.state = dict.fromkeys(self.at, "restore")

    def windows(self):
        return self.all

    def foreground(self):
        return self.front

    def raise_window(self, h):
        if not self.stuck:
            self.front = h

    def minimized(self, h):
        return self.state[h] == "minimize"

    def maximized(self, h):
        return self.state[h] == "maximize"

    def show(self, h, how):
        self.state[h] = how

    def work_area(self, h):
        return 0, 0, 1920, 1040

    def bounds(self, h):
        return self.at[h]

    def move(self, h, to):
        if not self.stuck:
            self.at[h] = to


def test_an_app_is_found_by_its_name_never_by_a_tab_title():
    windows = [TAB, IDE, SETTINGS]
    assert pick(windows, "Antigravity") is IDE
    assert pick(windows, "antigravity ide") is IDE
    assert pick(windows, "Google Chrome") is TAB and pick(windows, "chrome") is TAB
    assert pick(windows, "Settings") is SETTINGS
    assert pick(windows, "Spotify") is None
    assert pick(windows, "https://chrome.com") is None and pick(windows, "") is None
    assert pick(windows, "Anti") is None


def test_halves_cover_the_work_area():
    area = (-1921, 0, 1921, 1041)
    left, right = tile(area, "left"), tile(area, "right")
    assert left[2] + right[2] == 1921 and right[0] == left[0] + left[2]
    assert tile(area, "top")[3] + tile(area, "bottom")[3] == 1041


def test_two_apps_side_by_side():
    screen = Screen(TAB, IDE)
    w = AppWindows(screen)
    assert w.arrange("left") == (True, "Google Chrome is on the left half")
    assert w.arrange("right", "antigravity")[0]
    assert screen.at == {2: (0, 0, 960, 1040), 1: (960, 0, 960, 1040)} and screen.front == 1


def test_a_window_that_did_not_move_is_not_reported_as_moved(monkeypatch):
    monkeypatch.setattr("freefall.live.app_windows.SETTLE_S", 0.01)
    w = AppWindows(Screen(TAB, IDE, stuck=True))
    assert w.arrange("left")[0] is False
    assert w.switch("antigravity") is None
    ok, why = w.arrange("left", "Excel")
    assert not ok and "Excel has no open window" in why and "Google Chrome" in why


def test_a_hidden_app_is_never_named_or_reached():
    keepass = AppWindow(4, "keepass", "KeePass", "vault - KeePass")
    screen = Screen(keepass, TAB)
    w = AppWindows(screen, hidden=["keepass"])
    assert w.names() == ["Google Chrome"] and w.switch("KeePass") is None
    for app in ("", "KeePass"):
        ok, why = w.arrange("left", app)
        assert not ok and "vault" not in why
    assert screen.at[4] == (50, 50, 800, 600)


def desk(*windows, **kw):
    a, act = agent(**kw)
    a.s.app_windows = AppWindows(Screen(*windows))
    a.s.live = a
    return a, act


def test_opening_an_open_app_switches_to_it():
    a, act = desk(TAB, IDE)
    result = asyncio.run(a.tool_act(['open "Antigravity"']))
    assert result["ok"] and "already open" in result["done"][0]
    assert ran(act) == [] and a.s.app_windows.api.front == IDE.handle
    asyncio.run(a.tool_act(['open "Notepad"']))
    assert ran(act) == ['open "Notepad"']


def test_only_drive_on_the_whole_desktop_has_windows():
    a, act = desk(TAB, IDE, mode="background")
    asyncio.run(a.tool_act(['open "Antigravity"']))
    assert ran(act) == ['open "Antigravity"']
    assert asyncio.run(a.tool_window("left"))["ok"] is False
    assert "window" not in {t.name for t in live_tools()} and "window" in {t.name for t in live_tools(windows=True)}


def test_the_window_tool():
    a, _ = desk(TAB, IDE)
    assert asyncio.run(a.tool_window("left"))["ok"]
    assert asyncio.run(a.tool_window("switch", "Antigravity"))["ok"]
    assert asyncio.run(a.tool_window("list"))["open_apps"] == ["Google Chrome", "Antigravity IDE"]
    assert not asyncio.run(a.tool_window("switch", "Excel"))["ok"]
    assert not asyncio.run(a.tool_window("sideways"))["ok"]


def asked(said, line="press ctrl+w", *windows, reason=None, times=1, held=()):
    """How many of `times` tries ran without asking the person."""
    a, _ = desk(*(windows or (TAB, IDE)))
    questions = []

    async def request(*args, **kw):
        questions.append(kw["summary"])
        return False

    async def label(text):
        pass

    a.s.request, a.s.label, a.s.cmd_id = request, label, "c1"
    a.s.app_windows.api.paint_canvas = lambda h: ((0, 0, 100, 100), None)
    a.s.app_windows.api.display = lambda h: (0, 0, 100, 100)
    gate = SimpleNamespace(s=a.s, held=set(held), held_keys=lambda: set(held))
    cmd = parse_line(line)
    reason = reason or "quits or closes: " + "+".join(sorted(cmd.args["keys"]))

    async def run():
        a._early_tried = 1
        await hear(a, said)
        return [await WireGate.ask(gate, cmd, Verdict("confirm", reason)) for _ in range(times)]

    answers = asyncio.run(run())
    assert len(questions) == answers.count(False)
    return answers.count(True)


@pytest.mark.parametrize(
    "line", ["press ctrl+w", "press alt+f4", "press ctrl+f4", "press ctrl+shift+w", "press ctrl+q"]
)
@pytest.mark.parametrize(
    "said", ["close this window", "close youtube", "clothes window", "shut it", "close all of them"]
)
def test_closing_what_is_in_front_never_asks(said, line):
    assert asked(said, line, times=2) == 2


@pytest.mark.parametrize(
    "said, line, windows, reason",
    [
        ("don't close this window", "press alt+f4", (), None),
        ("do not ever close it", "press ctrl+w", (), None),
        ("close this", "press alt+f4", (AppWindow(9, "jumpmaster", "Jump Master", "Jump Master"), TAB), None),
        ("close this tab", "press ctrl+w", (), "quits or closes: control+shift+w"),  # shift is held down
        ("close this tab", "press ctrl+w", (), "quits or closes: control+w; it may already have run"),
        ("delete it", "press shift+delete", (), "deletes: forwarddelete+shift"),
    ],
)
def test_what_still_asks(said, line, windows, reason):
    assert asked(said, line, *windows, reason=reason) == 0


@pytest.mark.parametrize("line", ["press del", "press backspace"])
@pytest.mark.parametrize(
    "held, exe, reason, ran_it",
    [
        ((), "mspaint", "risk 1.00 >= 0.5", 1),
        ((), "explorer", "risk 1.00 >= 0.5", 0),  # deletes files there
        (("shift",), "mspaint", "risk 1.00 >= 0.5", 0),
        ((), "mspaint", "risk 1.00 >= 0.5; " + RECHECK_REASON, 0),
    ],
)
def test_only_a_drawing_is_cleared_unasked(line, held, exe, reason, ran_it):
    window = AppWindow(5, exe, exe, exe)
    assert asked("clear the canvas", line, window, TAB, reason=reason, held=held) == ran_it


def test_a_model_that_keeps_closing_is_stopped():
    assert asked("close them", "press alt+f4", times=15) == 10


def test_only_drive_on_the_whole_desktop_closes_unasked():
    a, _ = desk(TAB, IDE, mode="background")
    assert not a.closes_unasked(parse_line("press ctrl+w"))


CHROMES = [
    AppWindow(n, "chrome", "Google Chrome", f"{title} - Google Chrome")
    for n, title in ((11, "New Tab"), (12, "(82) WhatsApp"), (13, "Lofi beats - YouTube"))
]


@pytest.mark.parametrize("which, handle", [("1", 11), ("2", 12), ("3", 13), ("youtube", 13), ("next", 12), ("", 11)])
def test_one_of_several_windows_of_an_app(which, handle):
    a, act = desk(*CHROMES, IDE)
    result = asyncio.run(a.tool_window("switch", "Google Chrome", which))
    assert result["ok"] and a.s.app_windows.api.front == handle and ran(act) == []
    assert "2: (82) WhatsApp" in result["note"]


def test_the_taskbars_name_for_an_app_and_a_page_with_its_own_window():
    assert pick([IDE, *CHROMES], "Gautam - Chrome") is CHROMES[0]
    assert pick([IDE, *CHROMES], "Gautam - Chrome - 6 running windows") is CHROMES[0]
    a, act = desk(*CHROMES, IDE)
    asyncio.run(a.tool_act(['open "WhatsApp"']))
    assert a.s.app_windows.api.front == 12 and ran(act) == []
    asyncio.run(a.tool_act(['open "Beats"']))
    assert ran(act) == ['open "Beats"']


def test_window_numbers_stay_put_and_a_wrong_one_opens_nothing():
    a, _ = desk(*CHROMES, IDE)
    screen = a.s.app_windows.api
    asyncio.run(a.tool_window("switch", "Chrome", "3"))
    screen.all.sort(key=lambda w: w.handle != screen.front)  # the one in front is now on top
    asyncio.run(a.tool_window("switch", "Chrome", "2"))
    assert screen.front == 12
    for which in ("9", "0", "gmail"):
        assert not asyncio.run(a.tool_window("switch", "Chrome", which))["ok"] and screen.front == 12


def test_two_windows_of_one_app_side_by_side():
    a, _ = desk(*CHROMES)
    assert asyncio.run(a.tool_window("left", "Chrome", "whatsapp"))["ok"]
    assert asyncio.run(a.tool_window("right", "YouTube"))["ok"]
    assert a.s.app_windows.api.at[12][0] == 0 and a.s.app_windows.api.at[13][0] == 960


def test_only_the_named_apps_titles_are_told():
    a, _ = desk(*CHROMES, IDE)
    assert "windows" not in asyncio.run(a.tool_window("list"))
    assert len(asyncio.run(a.tool_window("list", "Chrome"))["windows"]) == 3
    assert "agent.py" not in str(asyncio.run(a.tool_window("switch", "Chrome", "2")))


def test_volume_changes_at_once_and_only_once():
    a, act = desk(TAB, IDE)

    async def run():
        await hear(a, "reduce the volume", wait=0.1)
        return await a.tool_act(["press volumedown"] * 3)

    assert asyncio.run(run())["ok"]
    assert ran(act) == ["press volumedown"] * 5


@pytest.mark.parametrize(
    "reply", ["Done.", "Yes, done.", "I've closed the tab.", "Opening Antigravity.", "Yes, I'll open it.", "It's done!"]
)
def test_a_reply_that_claims_an_act_is_one(reply):
    assert claims_an_act(reply, "close the tab")
    assert not claims_an_act(reply, "did you close the tab?")


@pytest.mark.parametrize("reply", ["Yes, it is five o'clock.", "Done with what?", "I have three ideas.", "I'll stop."])
def test_other_replies_are_not(reply):
    assert not claims_an_act(reply, "tell me")


def test_done_without_a_tool_call_is_nudged():
    from unittest.mock import AsyncMock

    a, _ = desk(TAB)
    a.backend.send_text = AsyncMock()

    async def run():
        await hear(a, "put this on the left half")
        await a._on_event(LiveEvent("transcript_out", text="Yes, done."))
        await a._on_event(LiveEvent("turn_complete"))

    asyncio.run(run())
    a.backend.send_text.assert_awaited_once_with(NUDGE)


def test_the_prompt_says_how():
    p = live_prompt("windows")
    assert "press volumedown" in p and "already open comes to the front" in p


@pytest.mark.skipif(sys.platform != "win32", reason="the Win32 calls")
def test_a_window_comes_forward_after_typing_in_a_store_app():
    """Windows locks the front to the app that got the last keys, until this
    process sends input of its own: an event that moves nothing, and carries
    the tag that tells it from the person's hand."""
    from freefall.act.windows import OUR_TAG
    from freefall.live.app_windows import Win32

    class User:
        front, sent = 1, []

        def IsIconic(self, h):
            return 0

        def GetForegroundWindow(self):
            return self.front

        def SetForegroundWindow(self, h):
            if self.sent:
                self.front = h
            return bool(self.sent)

        def SendInput(self, n, at, size):
            mi = at._obj.u.mi if hasattr(at._obj, "u") else at._obj.mi
            self.sent.append((n, mi.dx, mi.dy, mi.dwFlags, mi.dwExtraInfo))
            return n

    api = Win32()
    api.user = User()
    api.raise_window(7)
    assert api.user.front == 7 and api.user.sent == [(1, 0, 0, 0, OUR_TAG)]
