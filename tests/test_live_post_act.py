"""Closed-loop post-action perception in LiveAgent.tool_act."""

from __future__ import annotations

import asyncio
from contextlib import contextmanager
from types import SimpleNamespace

from freefall.capture.ring import FrameRing
from freefall.live.agent import ACT_DONE, ACT_IN_THE_WAY, LiveAgent, act_failed
from freefall.live.resolve import Resolver
from freefall.types import Frame


class _Clock:
    def __init__(self):
        self.t = 1.0

    def now(self) -> float:
        return self.t


class _FakeBackend:
    def __init__(self):
        self.contexts: list[str] = []

    async def send_context(self, text: str) -> bool:
        self.contexts.append(text)
        return True


def _make_agent(elements_seq: list[list[dict]], *, mode: str = "background", post_frame_changed: bool | None = None):
    ring = FrameRing(4)
    ring.push(Frame(jpeg=b"f1", width=800, height=600, t=0.0, seq=1, changed=True))
    clock = _Clock()
    idx = {"i": 0}

    async def query_ax():
        i = min(idx["i"], len(elements_seq) - 1)
        return list(elements_seq[i])

    async def live_act(lines):
        if idx["i"] + 1 < len(elements_seq):
            idx["i"] += 1
        if post_frame_changed is not None:
            ring.push(Frame(jpeg=b"f2", width=800, height=600, t=0.05, seq=2, changed=post_frame_changed))
        return [f"{lines[0]} (ok)"]

    @contextmanager
    def live_turn():
        yield True

    session = SimpleNamespace(
        ring=ring,
        clock=clock,
        mode=mode,
        live_turn=live_turn,
        live_act=live_act,
        ax_query=query_ax,
        platform="windows",
    )
    backend = _FakeBackend()
    resolver = Resolver(query_ax, None, ring.newest, ring=ring)
    agent = LiveAgent(session, backend, resolver, None)
    agent.POST_ACT_WAIT_S = 0.01
    return agent, backend


def test_tool_act_returns_screen_changes_when_click_opens_new_controls():
    before = [{"role": "button", "title": "File", "x": 10, "y": 10, "w": 60, "h": 24}]
    after = [
        {"role": "button", "title": "File", "x": 10, "y": 10, "w": 60, "h": 24},
        {"role": "menuitem", "title": "Export PDF", "x": 10, "y": 40, "w": 120, "h": 24},
    ]

    async def run():
        agent, _ = _make_agent([before, after], post_frame_changed=True)
        assert await agent.refresh_list() is True
        res = await agent.tool_act(["click #1"])
        assert res["ok"] is True
        assert res["note"] == ACT_DONE
        assert "screen_changes" in res
        assert "Export PDF" in res["screen_changes"]
        assert "screen_changed" not in res

    asyncio.run(run())


def test_tool_act_flags_no_change_only_when_unchanged_frame_observed():
    same = [{"role": "button", "title": "File", "x": 10, "y": 10, "w": 60, "h": 24}]

    async def run():
        agent, _ = _make_agent([same, same], post_frame_changed=False)
        assert await agent.refresh_list() is True
        res = await agent.tool_act(["click #1"])
        assert res["ok"] is True
        assert res["note"] == ACT_DONE
        assert res.get("screen_changed") is False
        assert "screen_changes" not in res

        # When no post-action frame arrives before timeout, do not falsely claim no change.
        no_frame_agent, _ = _make_agent([same, same], post_frame_changed=None)
        assert await no_frame_agent.refresh_list() is True
        res2 = await no_frame_agent.tool_act(["click #1"])
        assert res2["ok"] is True
        assert "screen_changed" not in res2
        assert "screen_changes" not in res2

    asyncio.run(run())


def test_tool_act_skips_post_refresh_in_dry_run():
    before = [{"role": "button", "title": "File", "x": 10, "y": 10, "w": 60, "h": 24}]
    after = [
        {"role": "button", "title": "File", "x": 10, "y": 10, "w": 60, "h": 24},
        {"role": "menuitem", "title": "Export PDF", "x": 10, "y": 40, "w": 120, "h": 24},
    ]

    async def run():
        agent, _ = _make_agent([before, after], mode="dry-run", post_frame_changed=True)
        assert await agent.refresh_list() is True
        res = await agent.tool_act(["click #1"])
        assert res["ok"] is True
        assert "screen_changes" not in res
        assert "screen_changed" not in res

    asyncio.run(run())


def _delete_agent(*, box_after_s: float):
    """A page whose Delete button brings up a question a moment after the
    first frame that still looks the same, as Chrome does."""
    page = [{"role": "button", "title": "Delete draft", "x": 10, "y": 10, "w": 90, "h": 24}]
    asks = "This page says Delete the draft?"
    box = [{"role": "button", "title": t, "x": x, "y": 90, "w": 60, "h": 24, "dialog": asks} for t, x in (("OK", 300), ("Cancel", 370))]
    agent, _ = _make_agent([page, box], post_frame_changed=False)
    agent.POST_ACT_WAIT_S, agent.POST_ACT_STILL_S = 0.2, 0.5
    ring, act, sent = agent.s.ring, agent.s.live_act, []

    async def late():
        await asyncio.sleep(box_after_s)
        ring.push(Frame(jpeg=b"f3", width=800, height=600, t=0.3, seq=ring.newest().seq + 1, changed=True))

    async def live_act(lines):
        sent.extend(lines)
        if len(sent) > 1:
            return [f"{lines[0]} (ok)"]
        agent.late = asyncio.create_task(late())
        return await act(lines)

    agent.s.live_act = live_act
    return agent, sent


def test_a_question_that_comes_up_a_moment_after_the_click_is_in_the_result():
    async def run():
        agent, _ = _delete_agent(box_after_s=0.1)
        await agent.refresh_list()
        res = await agent.tool_act(["click #1"])
        assert "screen_changed" not in res
        assert 'button "OK" (in dialog "This page says Delete the draft?")' in res["screen_changes"]

    asyncio.run(run())


def test_return_never_answers_a_question_the_model_was_not_told_of():
    # The user said no; the model saw nothing come up and pressed Return: OK.
    async def run():
        agent, sent = _delete_agent(box_after_s=0.8)
        await agent.refresh_list()
        first = await agent.tool_act(["click #1"])
        assert first["screen_changed"] is False
        await agent.late
        await agent.refresh_list(force=True)  # the list sent beside the turn
        res = await agent.tool_act(["press enter"])
        assert res["ok"] is False and res["error"] == ACT_IN_THE_WAY and len(sent) == 1
        assert "Delete the draft?" in res["screen_list"]
        # Told now: it may answer, by the button or by the key.
        assert (await agent.tool_act(["press enter"]))["ok"] is True and len(sent) == 2

    asyncio.run(run())


def test_a_result_names_what_was_clicked_and_a_failed_step_shows_the_screen():
    # "Move the zebra file": beach was clicked, the result said only
    # "click 470 199 (ok)", and later steps failed with no word of what was up.
    files = [{"role": "row", "title": t, "x": 10, "y": y, "w": 200, "h": 20} for t, y in (("beach.txt", 10), ("zebra.txt", 40))]
    box = [{"role": "button", "title": t, "x": x, "y": 90, "w": 60, "h": 24} for t, x in (("Skip", 10), ("Cancel", 90))]

    async def run():
        agent, _ = _make_agent([files, box], post_frame_changed=None)
        await agent.refresh_list()
        res = await agent.tool_act(["click #1"])
        assert res["done"][0].endswith('"beach.txt" (ok)') and not act_failed(res["done"][0])
        await agent.refresh_list(force=True)  # sent beside the turn
        res = await agent.tool_act(["click #2", "press ctrl+x"])
        assert res["ok"] is False and 'button "Skip"' in res["screen_list"]
        # The same screen is not sent twice.
        assert "screen_list" not in await agent.tool_act(["click #2"])

    asyncio.run(run())
