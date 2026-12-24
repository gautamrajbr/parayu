"""Text typed into a listed field that the field does not show afterwards,
while something new came on screen during the act, is reported in the act's
result. A "Connection lost" dialog that came up after the third step of a
form fill swallowed the rest; every line came back "(ok)", and the model
saved the form with four empty fields and said it was all filled in (6 of 10
tries lost in the long-task runs of the Live scorecard).

Both signs are needed. Many apps do not say what a field holds, and a wrong
"did not land" would have the text typed twice."""

import asyncio

import pytest

from freefall.live.agent import ACT_DONE, ACT_IN_THE_WAY, ACT_NOT_SHOWN, ACT_WRONG_CHOICE
from test_live_wait_for import agent, el, sent

RETRY = el("button", "Retry", 380, 350)
SAVE = el("button", "Save", 40, 300)


def form():
    name = el("field", "Name", 40, 60, value="")  # centre 80 72
    company = el("field", "Company", 40, 100, value="")  # centre 80 112
    return name, company, [name, company, SAVE]


def typing(elements, fields, *, dialog_after=None, readable=True):
    """What the app does with each line: text goes into the field clicked
    last, unless the dialog is up. The dialog comes after `dialog_after` lines."""
    state = {"n": 0, "focus": None, "dialog": False}

    def run(lines):
        line = lines[0]
        state["n"] += 1
        if line.startswith("click"):
            x, y = (int(v) for v in line.split()[1:3])
            state["focus"] = next(
                (f for f in fields if f["x"] <= x <= f["x"] + f["w"] and f["y"] <= y <= f["y"] + f["h"]), None
            )
            if state["dialog"] and x == 420:
                state["dialog"] = False
                elements.remove(RETRY)
        elif line.startswith("type") and state["focus"] is not None and not state["dialog"] and readable:
            state["focus"]["value"] += line.split('"')[1]
        if dialog_after == state["n"]:
            state["dialog"] = True
            elements.insert(0, RETRY)
        return [f"{line} (ok)"]

    return run


LINES = ['click @"Name"', 'type "Priya Nair"', 'click @"Company"', 'type "Lisbon Folders"']


def test_text_swallowed_by_a_dialog_is_reported_and_can_be_sent_again():
    name, company, elements = form()
    a, _calls, act = agent(elements)
    act.side_effect = typing(elements, [name, company], dialog_after=2)

    async def run():
        first = await a.tool_act(LINES)
        await a.tool_act(['click @"Retry"'])
        return first, await a.tool_act(LINES[2:])

    first, again = asyncio.run(run())
    assert first["ok"] is True and first["note"] == ACT_NOT_SHOWN
    assert first["not_shown"] == ['click @"Company", type "Lisbon Folders"']
    assert 'button "Retry"' in first["screen_changes"]
    # The same two lines again are not a repeat: they never landed.
    assert again["ok"] is True and "repeated" not in again and again["note"] == ACT_DONE
    assert name["value"] == "Priya Nair" and company["value"] == "Lisbon Folders"


def test_text_that_landed_is_done_as_before():
    name, company, elements = form()
    a, _calls, act = agent(elements)
    act.side_effect = typing(elements, [name, company])
    out = asyncio.run(a.tool_act(LINES))
    assert out["note"] == ACT_DONE and "not_shown" not in out


def test_a_field_the_app_does_not_read_out_is_not_reported_when_nothing_new_came_up():
    # No value before, none after, and no new element: nothing says it failed.
    name, company, elements = form()
    a, _calls, act = agent(elements)
    act.side_effect = typing(elements, [name, company], readable=False)
    out = asyncio.run(a.tool_act(LINES))
    assert out["note"] == ACT_DONE and "not_shown" not in out


def test_text_sent_with_enter_is_not_checked():
    # A chat box is empty again once its text is sent, and a reply appears.
    name, company, elements = form()
    a, _calls, act = agent(elements)
    reply = el("text", "Thanks!", 40, 200)

    def run(lines):
        if lines[0].startswith("press"):
            elements.append(reply)
        return [f"{lines[0]} (ok)"]

    act.side_effect = run
    out = asyncio.run(a.tool_act(['click @"Name"', 'type "hello"', "press enter"]))
    assert out["note"] == ACT_DONE and "not_shown" not in out
    assert sent(act) == ["click 80 72", 'type "hello"', "press enter"]


def popup(a, elements, *, after):
    """An app where a dialog comes up after line `after`; a click on its OK
    closes it. Returns what runs each line. The client tells of each change."""
    ok = {**el("button", "OK", 380, 350), "layer": "dialog"}
    n = {"n": 0}

    def run(lines):
        n["n"] += 1
        if n["n"] == after:
            elements.insert(0, ok)
        elif ok in elements and lines[0].startswith("click 420"):
            elements.remove(ok)
        a.resolver._note(list(elements))
        return [f"{lines[0]} (ok)"]

    return run


def test_an_act_stops_when_a_dialog_comes_up_over_what_the_next_line_is_for():
    *_, elements = form()
    a, _calls, act = agent(elements)
    act.side_effect = popup(a, elements, after=2)

    async def run():
        first = await a.tool_act(LINES)
        await a.tool_act(['click @"OK"'])
        return first, await a.tool_act(LINES[2:])

    first, again = asyncio.run(run())
    assert first["ok"] is False and first["error"] == ACT_IN_THE_WAY and len(first["done"]) == 2
    assert 'button "OK"' in first["screen_list"]
    assert again["ok"] is True and "repeated" not in again
    assert sent(act)[:3] == ["click 80 72", 'type "Priya Nair"', "click 420 362"]


def test_enter_meant_for_a_form_never_answers_a_dialog_that_came_up():
    *_, elements = form()
    a, _calls, act = agent(elements)
    act.side_effect = popup(a, elements, after=2)
    out = asyncio.run(a.tool_act(['click @"Name"', 'type "Priya"', "press enter"]))
    assert out["error"] == ACT_IN_THE_WAY and sent(act) == ["click 80 72", 'type "Priya"']


def test_a_dialog_the_act_opened_itself_is_worked_in():
    # Save opens the dialog and its OK is clicked; a key may open one too.
    for lines in (['click @"Save"', 'click @"OK"'], ['click @"Name"', "press ctrl+s", 'type "a.txt"', "press enter"]):
        *_, elements = form()
        a, _calls, act = agent(elements)
        act.side_effect = popup(a, elements, after=len(lines) // 2)
        out = asyncio.run(a.tool_act(lines))
        assert out["ok"] is True and len(sent(act)) == len(lines), out


def test_a_dialog_already_up_does_not_stop_an_act():
    *_, elements = form()
    elements.insert(0, {**el("button", "OK", 380, 350), "layer": "dialog"})
    a, _calls, act = agent(elements)
    out = asyncio.run(a.tool_act(LINES))
    assert out["ok"] is True and len(sent(act)) == 4


@pytest.mark.parametrize("mark", [{"layer": "dialog"}, {"dialog": "This page says Connection lost"}])
def test_a_dialog_that_hides_the_page_is_named_as_the_reason(mark):
    # Chrome lists nothing of the page while its alert is up, and Windows
    # does not call that alert modal.
    name, company, elements = form()
    a, _calls, act = agent(elements)
    ok = {**el("button", "OK", 380, 350), **mark}

    def run(lines):
        if lines[0].startswith("type"):
            elements[:] = [ok]
        return [f"{lines[0]} (ok)"]

    act.side_effect = run
    out = asyncio.run(a.tool_act(LINES))
    assert out["error"] == ACT_IN_THE_WAY and 'button "OK"' in out["screen_list"] and len(out["done"]) == 2


def test_a_pages_own_dialog_elsewhere_does_not_stop_an_act():
    # A cookie banner or chat window that is not modal: the form still takes text.
    *_, elements = form()
    a, _calls, act = agent(elements)
    banner = {**el("button", "Accept", 700, 700), "dialog": "We use cookies"}

    def run(lines):
        if banner not in elements:
            elements.append(banner)
        a.resolver._note(list(elements))
        return [f"{lines[0]} (ok)"]

    act.side_effect = run
    out = asyncio.run(a.tool_act(LINES))
    assert out["ok"] is True and len(sent(act)) == 4


def test_a_dropdown_that_kept_its_old_choice_is_reported():
    # "Team" was typed before the list was open; "Free" was saved as done.
    plan = {**el("combobox", "Plan", 40, 60), "value": "Free"}
    a, _calls, act = agent([plan, SAVE])
    out = asyncio.run(a.tool_act(['click @"Plan"', 'type "Team"', "press enter", 'click @"Save"']))
    assert out["note"] == ACT_WRONG_CHOICE and out["not_chosen"] == ['Plan shows "Free", not "Team"']

    def choose(lines):
        plan["value"] = "Team"
        return [f"{lines[0]} (ok)"]

    act.side_effect = choose
    b, _calls, act = agent([plan, SAVE])
    act.side_effect = choose
    assert "not_chosen" not in asyncio.run(b.tool_act(['click @"Plan"', 'type "Team"', "press enter"]))
