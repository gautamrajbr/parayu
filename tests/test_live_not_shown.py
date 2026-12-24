"""Text typed into a listed field that the field does not show afterwards,
while something new came on screen during the act, is reported in the act's
result. A "Connection lost" dialog that came up after the third step of a
form fill swallowed the rest; every line came back "(ok)", and the model
saved the form with four empty fields and said it was all filled in (6 of 10
tries lost in the long-task runs of the Live scorecard).

Both signs are needed. Many apps do not say what a field holds, and a wrong
"did not land" would have the text typed twice."""

import asyncio
from types import SimpleNamespace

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
    assert out["ok"] is False and out["error"] == ACT_WRONG_CHOICE and out["not_chosen"] == ['Plan shows "Free", not "Team"']

    # The same steps again are the repair, not a repeat.
    act.reset_mock()
    asyncio.run(a.tool_act(['click @"Plan"', 'type "Team"', "press enter", 'click @"Save"']))
    assert sent(act)[0] == "click 80 72"


def test_typing_in_an_open_dropdown_clicks_the_choice():
    # Without Enter a web page's list drops what was typed at the next click.
    plan = {**el("combobox", "Plan", 40, 60), "value": "Free"}
    screen = [plan, SAVE, el("row", "Free", 40, 400)]
    choices = [el("row", "Free", 40, 90), el("row", "Team", 40, 120), el("row", "Team lead", 40, 150)]
    a, _calls, act = agent(screen)

    def app(lines):
        if lines[0] == "click 80 72":
            screen.extend(choices)
        elif lines[0] == "click 80 132":
            plan["value"] = "Team"
            del screen[3:]
        return [f"{lines[0]} (ok)"]

    act.side_effect = app
    out = asyncio.run(a.tool_act(['click @"Plan"', 'type "team"', "press enter", 'click @"Save"']))
    assert out["ok"] is True and "not_chosen" not in out
    # Enter after it would send the form.
    assert sent(act) == ["click 80 72", "click 80 132", "click 80 312"]


def test_a_dropdown_without_that_choice_is_typed_in():
    plan = {**el("combobox", "Search", 40, 60), "value": ""}
    a, _calls, act = agent([plan, SAVE, el("row", "cats", 40, 400)])
    asyncio.run(a.tool_act(['click @"Search"', 'type "cats"', "press enter"]))
    assert sent(act) == ["click 80 72", 'type "cats"', "press enter"]  # that row was there before the click


def test_keys_after_opening_a_folder_wait_until_it_is_open():
    # Ctrl+V went into the folder that was still showing.
    screen = [el("row", "Trips", 40, 60)]
    a, calls, act = agent(screen)
    left = []

    def app(lines):
        if lines[0].startswith("double"):
            left.append(len(calls) + 3)
        elif lines[0] == "press ctrl+v":
            assert not screen, "pasted before the folder opened"
        return [f"{lines[0]} (ok)"]

    ask = a.resolver.ax_query

    async def ax_query():
        found = await ask()
        if left and len(calls) >= left[0]:
            screen.clear()
        return found

    a.resolver.ax_query = ax_query
    act.side_effect = app
    out = asyncio.run(a.tool_act(['double @"Trips"', "press ctrl+v"]))
    assert out["ok"] is True and sent(act)[-1] == "press ctrl+v"


def test_a_dropdown_may_be_clicked_again():
    # The first click only closed another list; "already ran" ended the form.
    plan = {**el("combobox", "Plan", 40, 60), "value": "Free"}
    a, _calls, act = agent([plan, SAVE])
    asyncio.run(a.tool_act(['click @"Save"', 'click @"Plan"']))
    assert asyncio.run(a.tool_act(['click @"Plan"'])).get("repeated") is None
    assert sent(act)[-1] == "click 80 72"


def test_the_same_text_goes_into_the_next_place_that_was_clicked():
    # "Trips" went into nothing; after Rename it was refused as a repeat.
    a, _calls, act = agent([el("button", "Rename", 40, 60), SAVE])
    asyncio.run(a.tool_act(['type "Trips"', "press enter"]))
    asyncio.run(a.tool_act(['click @"Rename"']))
    out = asyncio.run(a.tool_act(['type "Trips"', "press enter"]))
    assert out.get("repeated") is None and sent(act)[-2:] == ['type "Trips"', "press enter"]
    # Straight after itself it is still a repeat.
    assert asyncio.run(a.tool_act(['type "Trips"', "press enter"]))["repeated"] is True


def test_text_after_win_r_waits_for_the_run_box():
    a, _calls, act = agent([SAVE])
    front, asked = [1], []

    def foreground():
        asked.append(1)
        if len(asked) == 4:
            front[0] = 2
        return front[0]

    a.s.mode, a.s.app_windows = "drive", SimpleNamespace(api=SimpleNamespace(foreground=foreground), front=lambda: "x")

    def app(lines):
        if lines[0].startswith("type"):
            assert front[0] == 2, "typed into the window behind"
        return [f"{lines[0]} (ok)"]

    act.side_effect = app
    out = asyncio.run(a.tool_act(["press win+r", 'type "control"']))
    assert out["ok"] is True and sent(act) == ["press win+r", 'type "control"']


def test_typing_from_field_to_field_does_not_start_on_a_button():
    a, _calls, act = agent([SAVE])
    a.s.state = {"ax_focus": {"role": "button", "title": "Save order"}}
    out = asyncio.run(a.tool_act(['type "12"', "press tab", 'type "1.20"', "press enter"]))
    assert out["ok"] is False and 'button "Save order"' in out["error"] and sent(act) == []
    asyncio.run(a.tool_act(['type "12+34="']))  # Calculator takes text on a button
    a.s.state = {"ax_focus": {"role": "field", "title": "Quantity"}}
    asyncio.run(a.tool_act(['type "12"', "press tab", 'type "1.20"']))
    assert sent(act) == ['type "12+34="', 'type "12"', "press tab", 'type "1.20"']


def asked(a, words):
    a._asked = (a.user_inputs, words)


def test_what_the_user_said_not_to_do_is_not_done():
    send, dont = el("button", "Send message", 40, 60), el("button", "Don't save", 40, 100)
    a, _calls, act = agent([send, dont, SAVE])
    asked(a, "Open the run box and type control but do not press enter.")
    out = asyncio.run(a.tool_act(['type "control"', "press enter"]))
    assert out["ok"] is False and "not to press enter" in out["error"] and sent(act) == ['type "control"']
    asked(a, "Write it down, but don't send it.")
    assert "not to send" in asyncio.run(a.tool_act(['click @"Send message"']))["error"]
    asked(a, "Close it and don\u2019t save.")
    assert "not to save" in asyncio.run(a.tool_act(['click @"Save"']))["error"]
    assert asyncio.run(a.tool_act(['click @"Don\'t save"']))["ok"] is True
    # Words from before the last request bar nothing.
    a.user_inputs += 1
    assert asyncio.run(a.tool_act(['click @"Send message"']))["ok"] is True


def test_another_file_than_the_one_named_is_questioned_once():
    rows = [el("row", "beach.txt", 40, 60), el("row", "zebra.txt", 40, 100), el("row", "Trips", 40, 140)]
    a, _calls, act = agent(rows)
    asyncio.run(a.resolver.refresh())
    asked(a, "Move the zebra file into the trips folder.")
    assert asyncio.run(a.tool_act(['click @"Trips"']))["ok"] is True
    out = asyncio.run(a.tool_act(['double @"beach.txt"']))
    assert out["ok"] is False and '"zebra.txt"' in out["error"] and sent(act) == ["click 80 152"]
    assert asyncio.run(a.tool_act(['double @"beach.txt"']))["ok"] is True


def test_after_a_choice_the_act_waits_until_the_page_is_back():
    plan, screen = {**el("combobox", "Plan", 40, 60), "value": "Free"}, []
    screen += [plan, SAVE]
    a, calls, act = agent(screen)
    closed = []

    def app(lines):
        if lines[0] == "click 80 72":
            screen.append(el("row", "Team", 40, 120))
        elif lines[0] == "click 80 132":
            plan["value"] = "Team"
            screen.clear()  # while the list closes, nothing can be read
            closed.append(len(calls))
        elif lines[0] == "click 80 312":
            assert screen, "clicked while the list was closing"
        return [f"{lines[0]} (ok)"]

    ask = a.resolver.ax_query

    async def ax_query():
        if closed and len(calls) >= closed[0] + 3 and not screen:
            screen.extend([plan, SAVE])
        return await ask()

    a.resolver.ax_query = ax_query
    act.side_effect = app
    out = asyncio.run(a.tool_act(['click @"Plan"', 'type "Team"', 'click @"Save"']))
    assert out["ok"] is True and sent(act) == ["click 80 72", "click 80 132", "click 80 312"]


def test_a_name_missing_for_a_moment_is_looked_for_again():
    screen = [el("button", "Next", 40, 60)]
    a, _calls, act = agent(screen)
    looks, find = [], a.resolver.find

    async def slow(desc, **kw):
        looks.append(desc)
        if looks.count("Save") == 2:
            screen.append(SAVE)
        return await find(desc, **{**kw, "wait_s": 0.0})

    a.resolver.find = slow
    out = asyncio.run(a.tool_act(['click @"Next"', 'click @"Save"']))
    assert out["ok"] is True and sent(act)[-1] == "click 80 312"
    # Not after nothing ran: then the model is told at once.
    looks.clear()
    b, _calls, act = agent([SAVE])
    b.resolver.find = slow
    out = asyncio.run(b.tool_act(['click @"Gone"']))
    assert out["ok"] is False and looks == ["Gone"]


def test_new_text_takes_the_place_of_what_a_field_held():
    # "12" typed after a click on a field with 21 in it made 2112.
    pens = el("field", "Pens quantity", 40, 60, value="21")
    empty = el("field", "City", 40, 100, value="")
    note = el("field", "Note", 40, 140, value="call Sam")
    long = el("field", "Address", 40, 180, value="x" * 80)
    a, _calls, act = agent([pens, empty, note, long, SAVE])
    out = asyncio.run(a.tool_act(['click @"Pens quantity"', 'type "12"', 'click @"City"', 'type "Porto"']))
    assert sent(act) == ["click 80 72", "press ctrl+a", 'type "12"', "click 80 112", 'type "Porto"']
    assert out["done"][1] == 'type "12" in place of "21" (ok)' and len(out["done"]) == 4
    act.reset_mock()
    # What may be a draft is added to, and a key in between says how it is meant.
    asyncio.run(a.tool_act(['click @"Note"', 'type "x"', 'click @"Address"', 'type "y"']))
    asyncio.run(a.tool_act(['click @"Pens quantity"', "press end", 'type "3"']))
    assert "press ctrl+a" not in sent(act)


def test_a_paste_after_a_click_on_a_folder_opens_it_first():
    rows = [el("row", "zebra.txt", 40, 60), el("row", "Trips", 40, 100)]
    a, _calls, act = agent(rows)

    def app(lines):
        if lines[0].startswith("double"):
            rows.clear()
        return [f"{lines[0]} (ok)"]

    act.side_effect = app
    a._front_app = lambda: "explorer"
    asyncio.run(a.tool_act(['click @"zebra.txt"', "press ctrl+x", 'click @"Trips"', "press ctrl+v"]))
    assert sent(act) == ["click 80 72", "press ctrl+x", "double 80 112", "press ctrl+v"]
    # In any other app a click is where the text goes.
    b, _calls, act = agent([el("field", "City", 40, 60), SAVE])
    b._front_app = lambda: "chrome"
    asyncio.run(b.tool_act(["press ctrl+c", 'click @"City"', "press ctrl+v"]))
    assert sent(act) == ["press ctrl+c", "click 80 72", "press ctrl+v"]
