"""Live acts on a plain first command while the user is still talking, once."""

import asyncio
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from freefall.capture.ring import FrameRing
from freefall.clock import SessionClock
from freefall.live.agent import LiveAgent, live_prompt
from freefall.live.base import LiveEvent
from freefall.live.early import first_command, same_step
from freefall.live.fake import FakeLiveBackend
from freefall.types import Frame

CHROME = 'open "Google Chrome"'


def agent(mode="drive", front="explorer", platform="windows"):
    act = AsyncMock(side_effect=lambda lines: [f"{lines[0]} (ok)"])

    @contextmanager
    def live_turn():
        yield True

    ring = FrameRing()
    clock = SessionClock()
    ring.push(Frame(b"jpeg", 100, 100, clock.now()))
    session = SimpleNamespace(
        ring=ring,
        clock=clock,
        live_act=act,
        live_turn=live_turn,
        emit=AsyncMock(),
        stop=AsyncMock(),
        mode=mode,
        platform=platform,
        target_app=None,
        state={"frontmost_app": front},
    )
    a = LiveAgent(session, FakeLiveBackend(), None, None)
    a._resolve_line = AsyncMock(side_effect=lambda line: (line, None))
    a.EARLY_PAUSE_S = 0.02
    return a, act


async def hear(a, *pieces, wait=0.0):
    for p in pieces:
        await a._on_event(LiveEvent("transcript_in", text=p))
    await asyncio.sleep(wait)


def ran(act):
    return [c.args[0][0] for c in act.await_args_list]


@pytest.mark.parametrize(
    "said,front,line",
    [
        ("open Chrome and find a flight", None, CHROME),
        ("please open Chrome, then search", None, CHROME),
        ("open a new tab and go to YouTube", "chrome", "press ctrl+t"),
        ("open a new tab in Chrome and", "chrome", "press ctrl+t"),
        ("open a new tab in Chrome and", "msedge", None),
        ("next tab and", "chrome", "press ctrl+tab"),
        ("scroll down and", None, "press pagedown"),
        ("scroll and", None, "press pagedown"),
        ("scroll it and", None, "press pagedown"),
        ("keep scrolling and", None, "press pagedown"),
        ("scroll this page up please and", None, "press pageup"),
        ("scroll to the bottom and", "chrome", "press end"),
        ("go to the top of the page and", "chrome", "press home"),
        ("scroll to the bottom and", "notepad", None),
        ("scroll to the comments and", "chrome", None),
        ("open a new tab and", "notepad", None),
        ("don't open Chrome and", None, None),
        ("I will open Chrome and", None, None),
        ("send it and", None, None),
        ("close the tab and", "chrome", "press ctrl+w"),
        ("close the tab and", "notepad", None),
        ("close all tabs and", "chrome", None),
        ("don't close the tab and", "chrome", None),
        ("reduce the volume and", None, "\n".join(["press volumedown"] * 5)),
        ("turn the volume up a little and", None, "\n".join(["press volumeup"] * 3)),
        ("turn it down and", None, "\n".join(["press volumedown"] * 5)),
        ("set the volume to 20 and", None, None),
        ("press enter and", None, None),
        ("undo and", None, None),
        ("reload and", "chrome", None),
        ("open Chrome settings and", None, None),
        ("open YouTube and play music", None, 'open "https://www.youtube.com"'),
        ("go to Gmail and", None, 'open "https://mail.google.com"'),
        ("go to Chrome and", None, None),
        ("open Antigravity IDE and", None, 'open "Antigravity IDE"'),
        ("open my downloads folder and", None, 'open "Downloads"'),
        ("open file explorer and", None, "press win+e"),
        ("close Chrome and", "chrome", None),
        ("open command prompt and", None, None),
    ],
)
def test_only_a_harmless_first_command_is_read(said, front, line):
    assert first_command(said, front) == line


def test_a_command_that_may_go_on_waits_for_a_pause():
    assert first_command("open Chrome") is None
    assert first_command("open Chrome", paused=True) == CHROME


def test_the_models_wording_of_the_same_step():
    assert same_step(CHROME, 'open "chrome"')
    assert same_step("press ctrl+t", "press control+t")
    assert same_step("press pagedown", 'scroll @"page" 0 600')
    assert not same_step("press pagedown", 'scroll @"page" 0 -600')
    assert not same_step(CHROME, 'open "Microsoft Edge"')
    assert same_step('open "https://www.youtube.com"', 'open "https://youtube.com/"')


def test_it_acts_mid_sentence():
    a, act = agent()
    asyncio.run(hear(a, "open", " Chrome", " and", " find", wait=0.01))
    assert ran(act) == [CHROME]


def test_it_acts_after_a_short_pause():
    a, act = agent()
    asyncio.run(hear(a, "open", " Chrome", wait=0.1))
    assert ran(act) == [CHROME]


def test_more_words_before_the_pause_cancel_it():
    a, act = agent()
    asyncio.run(hear(a, "open Chrome", " settings", wait=0.1))
    assert ran(act) == []


def test_the_model_does_not_run_it_again_but_does_the_rest():
    a, act = agent()

    async def run():
        await hear(a, "open Chrome and", " type hello", wait=0.01)
        return await a.tool_act(['open "chrome"', 'type "hello"'])

    assert asyncio.run(run())["ok"] is True
    assert ran(act) == [CHROME, 'type "hello"']


def test_the_model_sending_only_that_step_is_told_it_ran():
    a, act = agent()

    async def run():
        await hear(a, "open Chrome", wait=0.1)
        return await a.tool_act(['open "chrome"'])

    assert asyncio.run(run())["repeated"] is True
    assert ran(act) == [CHROME]


def test_the_same_words_said_again_run_again():
    a, act = agent()

    async def run():
        await hear(a, "open Chrome", wait=0.1)
        await a._on_event(LiveEvent("turn_complete"))
        await hear(a, "open Chrome", wait=0.1)

    asyncio.run(run())
    assert ran(act) == [CHROME, CHROME]


def test_a_failed_early_step_is_left_to_the_model():
    a, act = agent()
    act.side_effect = [["open (error: open_not_found)"], ["open (ok)"]]

    async def run():
        await hear(a, "open Chrome", wait=0.1)
        return await a.tool_act(['open "chrome"'])

    assert asyncio.run(run())["ok"] is True
    assert act.await_count == 2


@pytest.mark.parametrize("kw", [{"mode": "guide"}, {"mode": "dry-run"}, {"mode": "background"}, {"platform": "macos"}])
def test_only_in_drive_on_windows(kw):
    a, act = agent(**kw)
    asyncio.run(hear(a, "open Chrome and", wait=0.1))
    assert ran(act) == []


def test_the_windows_prompt_covers_new_tabs():
    assert "press ctrl+t" in live_prompt("windows")
    assert "win+up" in live_prompt("windows") and "win+up" not in live_prompt("macos")
