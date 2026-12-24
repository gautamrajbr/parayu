"""Live draws in Paint with real strokes (freefall/live/paint.py): places are
cells or percent, a taken cell is refused, and the model gets pictures of it."""

import asyncio
from io import BytesIO
from types import SimpleNamespace

import pytest
from PIL import Image, ImageDraw

from freefall.commands import parse_line
from freefall.live.agent import WINDOW_LINE
from freefall.live.app_windows import AppWindow, AppWindows
from freefall.live.paint import best, board_text, strokes, winner
from freefall.types import Frame
from tests.test_live_app_windows import TAB, Screen
from tests.test_live_early import agent, ran

PAINT = AppWindow(5, "mspaint", "Paint", "Untitled - Paint")
CANVAS = (100, 200, 600, 400)


def ends(line):
    return [int(n) for n in line.split()[1:]]


def test_a_board_and_marks_stay_on_the_canvas():
    lines, board = strokes(["grid", "x 5", "o 1", "circle 99 99 50", "line 0 0 100 100"], CANVAS, {9: "X"})
    assert board == {5: "X", 1: "O"}  # grid starts a new game
    assert sum(line.startswith(("drag", "hold")) for line in lines) == 4 + 2 + 1 + 1 + 1
    for line in lines:
        assert parse_line(line, width=1920, height=1080).verb in ("drag", "move", "hold", "release")
        at = [] if line.startswith(("hold", "release")) else ends(line)
        assert all(100 <= x < 700 for x in at[::2]) and all(200 <= y < 600 for y in at[1::2])
    x1, y1, x2, y2 = ends(lines[4])
    assert ((x1 + x2) // 2, (y1 + y2) // 2) == (400, 400)  # cell 5 is the middle


def test_a_mark_the_person_drew_is_known_but_not_drawn():
    assert strokes(["mark x 3"], CANVAS, {}) == ([], {3: "X"})


@pytest.mark.parametrize("shapes", [["x 5"], ["x 0"], ["star 1 2"], ["line 1 2 3"], ["circle 50 50 200"], []])
def test_a_taken_cell_or_a_bad_shape_draws_nothing(shapes):
    with pytest.raises(ValueError):
        strokes(shapes, CANVAS, {5: "O"})


def test_the_board_says_who_won():
    assert board_text({}) == "1 2 3 / 4 5 6 / 7 8 9"
    assert board_text({3: "O", 5: "O", 7: "O"}).endswith("O has won")
    assert "draw" in board_text(dict(enumerate("XOXXOOOXX", 1)))


@pytest.mark.parametrize(
    "board, me, cell",
    [
        ({1: "X", 5: "O", 7: "X"}, "O", 4),  # block
        ({1: "X", 2: "X", 4: "O", 5: "O"}, "X", 3),  # win before blocking
        ({1: "X"}, "O", 5),
        ({1: "X", 2: "X", 3: "X"}, "O", None),
    ],
)
def test_the_best_move(board, me, cell):
    assert best(board, me) == cell


def test_a_mark_and_the_best_answer_in_one_call():
    lines, board = strokes(["x 1", "o best"], CANVAS, {})
    assert board == {1: "X", 5: "O"} and lines.count("hold mouse left") == 1
    assert strokes(["x 3", "o best"], CANVAS, {1: "X", 2: "X"})[1] == {1: "X", 2: "X", 3: "X"}


def desk(front=PAINT, canvas=((100, 200, 600, 400), (300, 100)), **kw):
    a, act = agent(**kw)
    screen = Screen(front, TAB)
    screen.paint_canvas = lambda h: canvas
    screen.display = lambda h: (0, 0, 200, 200)  # the frame is 100x100: half size
    a.s.app_windows = AppWindows(screen)
    return a, act


def test_it_takes_the_pencil_then_draws_in_frame_pixels():
    a, act = desk(canvas=((20, 20, 160, 160), (30, 10)))

    async def grown(lines):
        return [f"{line} (ok)" for line in lines]

    act.side_effect = grown
    result = asyncio.run(a.tool_paint(["x 5", "o 1"]))
    lines = [line for call in act.await_args_list for line in call.args[0]]
    assert result == {"ok": True, "note": "drawn", "board": "O 2 3 / 4 X 6 / 7 8 9"}
    assert lines[0] == "click 15 5" and all(
        10 <= n <= 90 for line in lines[1:] if "mouse" not in line for n in ends(line)
    )
    calls = act.await_count
    assert not asyncio.run(a.tool_paint(["o 5"]))["ok"] and act.await_count == calls


def test_a_small_canvas_grows_before_a_board():
    a, act = desk(canvas=((20, 20, 40, 40), None))
    a.s.app_windows.api.display = lambda h: (0, 0, 1920, 1080)
    asyncio.run(a.tool_paint(["grid"]))
    assert (
        act.await_count == 2 and len(act.await_args_list[0].args[0]) == 1 and len(act.await_args_list[1].args[0]) == 4
    )


def test_a_refused_stroke_is_not_a_drawn_one():
    a, act = desk()
    act.side_effect = lambda lines: [f"{lines[0]} (denied: no)"]
    assert not asyncio.run(a.tool_paint(["x 5"]))["ok"]
    assert a._ttt is None


def test_nothing_is_drawn_without_paint_in_front():
    a, act = desk(front=TAB)
    assert "open" in asyncio.run(a.tool_paint(["grid"]))["error"]
    a, act2 = desk(mode="background")
    assert not asyncio.run(a.tool_paint(["grid"]))["ok"]
    assert ran(act) == ran(act2) == []


@pytest.mark.parametrize("front, covered", [(PAINT, False), (TAB, True)])
def test_the_model_gets_the_picture_of_paint(front, covered):
    a, _ = desk(front=front)
    a.lists_ok, a.resolver = True, SimpleNamespace(screen=SimpleNamespace(newest={1: "x"}), elements=None)
    assert a._list_stands_in() is covered


def picture(marks=()):
    """A dark game board: cells 100 px wide, the middle of cell 5 at 400,300."""
    im = Image.new("RGB", (800, 600), (30, 10, 60))
    d = ImageDraw.Draw(im)
    for n in (350, 450):
        d.rectangle((n - 2, 150, n + 2, 450), fill=(170, 150, 255))
    for n in (250, 350):
        d.rectangle((250, n - 2, 550, n + 2), fill=(170, 150, 255))
    for n, mark in dict(marks).items():
        x, y = 300 + (n - 1) % 3 * 100, 200 + (n - 1) // 3 * 100
        if mark == "O":
            d.ellipse((x - 32, y - 32, x + 32, y + 32), fill=(20, 70, 110))  # a glow fills the ring
            d.ellipse((x - 25, y - 25, x + 25, y + 25), outline=(0, 255, 255), width=8)
        else:
            d.line((x - 25, y - 25, x + 25, y + 25), fill=(255, 40, 200), width=8)
            d.line((x + 25, y - 25, x - 25, y + 25), fill=(255, 40, 200), width=8)
    out = BytesIO()
    im.save(out, "JPEG", quality=80)
    return Frame(out.getvalue(), 800, 600, 0.0)


def looker(frame=None, place=(12, 34), **kw):
    a, act = desk(front=TAB, **kw)
    a.sent = []

    async def send_frame(f, note=""):
        a.sent.append(f)
        return True

    async def locate(target, f):
        return place

    a.backend.send_frame = send_frame
    a.resolver = SimpleNamespace(grounder=SimpleNamespace(locate=locate))
    if frame is not None:
        a.s.ring.push(frame)
    return a, act


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr("freefall.live.agent.TAP_SHOWS_S", 0)
    monkeypatch.setattr("freefall.live.agent.LOOK_SETTLE_S", 0)
    monkeypatch.setattr("freefall.live.agent.GAME_SHOWS_S", 0)


async def look_and_tap(a, **where):
    looked = await a.tool_look()
    return looked, await a.tool_tap(**where)


def test_look_sends_the_screen_and_tap_clicks_a_described_place():
    a, act = looker()
    assert not asyncio.run(a.tool_tap(target="the red card"))["ok"] and ran(act) == []
    assert len(a.sent) == 1  # it had not looked: it is shown the screen instead
    looked, tapped = asyncio.run(look_and_tap(a, target="the red card"))
    assert looked["ok"] and tapped["ok"] and ran(act) == ["click 12 34"] and len(a.sent) == 3


def test_tap_plays_the_middle_of_a_free_cell():
    pytest.importorskip("numpy")
    a, act = looker(picture({1: "X", 5: "O", 7: "X"}))
    looked, tapped = asyncio.run(look_and_tap(a, cell=4))
    assert "X 2 3 / 4 O 6 / X 8 9" in looked["note"] and "best cell for O is 4" in looked["note"] and tapped["ok"]
    x, y = ends(ran(act)[0])
    assert abs(x - 300) <= 6 and abs(y - 300) <= 6


@pytest.mark.parametrize("cell", [5, 10, "left"])
def test_a_taken_or_unknown_cell_is_not_clicked(cell):
    pytest.importorskip("numpy")
    a, act = looker(picture({5: "X"}))
    assert not asyncio.run(look_and_tap(a, cell=cell))[1]["ok"] and ran(act) == []


def test_a_place_that_is_not_there_is_not_clicked():
    a, act = looker(place=None)
    for where in (dict(target="the red card"), dict(), dict(cell=5)):  # the frame is no picture of a board
        assert not asyncio.run(look_and_tap(a, **where))[1]["ok"]
    assert ran(act) == []


def test_a_table_or_a_plain_window_is_no_board():
    pytest.importorskip("numpy")
    from freefall.live.board import cells

    im = Image.new("RGB", (800, 600), "white")
    assert cells(im) is None
    d = ImageDraw.Draw(im)
    for y in range(50, 600, 40):
        d.line((50, y, 750, y), fill="black", width=2)
    for x in range(50, 800, 100):
        d.line((x, 50, x, 570), fill="black", width=2)
    assert cells(im) is None


def test_thinking_work_goes_to_the_planner():
    assert "any game" in WINDOW_LINE and "task delegate" in WINDOW_LINE


def test_no_picture_goes_out_while_the_client_holds_frames():
    a, _ = looker()
    a.s.frames_held = "locked"
    assert not asyncio.run(a.tool_look())["ok"] and a.sent == []


class Sheet:
    """Paint as the brain sees it: strokes show in the next picture, and no
    more than six run in one go, as in the brain (MAX_STROKES_PER_TURN)."""

    def __init__(self, a, width=1):
        self.a, self.im, self.width = a, Image.new("RGB", (960, 540), "white"), width
        self.pen, self.down, self.cleared = (0, 0), False, 0

    async def act(self, lines):
        out, n, capped = [], 0, False
        for line in lines:
            n += line.startswith(("drag", "hold"))
            capped = capped or n > 6
            if capped:
                out.append(f"{line} (skipped: more than 6 strokes in one turn)")
                continue
            if line.startswith("press"):
                if line == "press del":
                    self.im.paste("white", (0, 0, 960, 540))
                    self.cleared += 1
                out.append(f"{line} (ok)")
                continue
            v = [] if "mouse" in line else ends(line)
            if line.startswith("drag"):
                self.line(v[:2], v[2:])
            elif line.startswith("move"):
                if self.down:
                    self.line(self.pen, v)
                self.pen = v
            else:
                self.down = line.startswith("hold")
            out.append(f"{line} (ok)")
        self.show()
        return out

    def line(self, p, q):
        ImageDraw.Draw(self.im).line((*p, *q), fill="black", width=self.width)

    def show(self):
        buf = BytesIO()
        self.im.save(buf, "JPEG", quality=80)
        self.a.s.ring.push(Frame(buf.getvalue(), 960, 540, self.a.s.clock.now()))

    def by_hand(self, n):
        x, y = 317 + (n - 1) % 3 * 150, 120 + (n - 1) // 3 * 150
        self.line((x - 38, y - 40), (x + 30, y + 35))
        self.line((x + 33, y - 28), (x - 40, y + 41))
        self.show()


def table(width=1, messy=False):
    """A session with an empty Paint sheet, or one with what the person's had:
    old thin lines through the left and right columns, a dot, a scribble."""
    a, _ = desk(canvas=((40, 40, 1840, 1000), None))
    a.s.app_windows.api.display = lambda h: (0, 0, 1920, 1080)
    sheet = Sheet(a, width)
    a.s.live_act = sheet.act
    if messy:
        d = ImageDraw.Draw(sheet.im)
        for x in (300, 660):
            d.line((x, 20, x, 520), fill="black")
        d.ellipse((60, 90, 80, 110), fill="black")
        d.line((440, 380, 520, 460, 530, 390), fill="red", width=4)
    sheet.show()
    return a, sheet


@pytest.mark.parametrize("width, messy", [(1, False), (1, True), (18, True)])
@pytest.mark.parametrize(
    "order", [(1, 9, 3, 7, 2, 4, 6, 8, 5), (5, 1, 2, 3, 4, 6, 7, 8, 9), (2, 4, 9, 1, 3, 5, 6, 7, 8)]
)
def test_a_whole_game_against_marks_drawn_by_hand(monkeypatch, order, width, messy):
    pytest.importorskip("numpy")
    monkeypatch.setattr("freefall.live.agent.GAME_STILL_S", 0.05)
    a, sheet = table(width, messy)
    said = []

    async def emit(kind, **data):
        said.append(data.get("text", ""))

    a.s.emit = emit

    async def run():
        done = await a.tool_paint(["grid"])
        assert done["ok"] and ("Old drawings" in done["note"]) is messy and sheet.cleared == 0
        await asyncio.sleep(0.8)
        assert a._ttt.board == {}, "an old line is no mark"
        taken = set()
        marks = lambda: {n: m for n, m in a._ttt.board.items() if m == "O"}  # noqa: E731
        while not a._game.done():
            n = next((n for n in order if n not in taken | set(marks())), None)
            if n is None or winner({**dict.fromkeys(taken, "X"), **marks()}):
                break
            taken.add(n)
            before = len(marks())
            sheet.by_hand(n)
            for _ in range(80):
                await asyncio.sleep(0.05)
                if len(marks()) > before or a._game.done():
                    break
            assert not taken & set(marks()), "never on the person's mark"
            assert len(marks()) <= len(taken), "one answer to each mark"
        await asyncio.wait_for(a._game, 5)
        return {**dict.fromkeys(taken, "X"), **marks()}

    board = asyncio.run(run())
    assert a._ttt.board == board
    assert "X has won" not in board_text(board) and any("Game over" in s for s in said)


def test_it_answers_a_mark_drawn_by_hand_after_it_started(monkeypatch):
    pytest.importorskip("numpy")
    monkeypatch.setattr("freefall.live.agent.GAME_STILL_S", 0.05)
    a, sheet = table()

    async def run():
        await a.tool_paint(["grid"])
        assert (await a.tool_paint(["o 5"]))["ok"]
        sheet.by_hand(7)
        for _ in range(80):
            await asyncio.sleep(0.05)
            if len(a._ttt.board) > 2:
                break
        await asyncio.sleep(0.8)  # one answer, then it waits
        a._game.cancel()

    asyncio.run(run())
    assert a._ttt.board[7] == "X" and sorted(a._ttt.board.values()) == ["O", "O", "X"]


def test_o_best_is_allowed_when_o_started():
    assert list(strokes(["o best"], CANVAS, {5: "O", 7: "X"})[1].values()) == ["O", "X", "O"]
    with pytest.raises(ValueError, match="user's turn"):
        strokes(["o best"], CANVAS, {5: "O"})


def test_a_dot_a_pointer_or_one_stray_line_is_no_mark():
    pytest.importorskip("numpy")
    a, sheet = table(messy=True)

    async def run():
        await a.tool_paint(["grid"])
        d = ImageDraw.Draw(sheet.im)
        d.ellipse((456, 90, 478, 112), fill="black")  # the pointer of a thick brush on cell 2
        d.line((590, 230, 650, 232), fill="black", width=3)  # cell 6
        sheet.show()
        await a._game_now(a.s.ring.newest())
        a._game.cancel()

    asyncio.run(run())
    assert a._ttt.board == {}


def test_a_new_game_clears_only_this_apps_old_one():
    pytest.importorskip("numpy")
    a, sheet = table(messy=True)

    async def run():
        await a.tool_paint(["grid"])
        await a.tool_paint(["x 1", "o best"])
        assert sheet.cleared == 0 and len(a._ttt.board) == 2
        again = await a.tool_paint(["grid"])
        assert again["ok"] and sheet.cleared == 1 and a._ttt.board == {} and "Old drawings" not in again["note"]
        assert (await a.tool_paint(["clear"]))["ok"] and sheet.cleared == 2 and a._ttt is None
        assert "send grid" in (await a.tool_paint(["o best"]))["error"]
        a._game.cancel()

    asyncio.run(run())


def test_a_board_that_is_gone_is_not_played_on():
    pytest.importorskip("numpy")
    a, sheet = table()

    async def run():
        await a.tool_paint(["grid"])
        await sheet.act(["press del"])  # the person cleared the canvas
        gone = await a.tool_paint(["o best"])
        a._game.cancel()
        return gone

    gone = asyncio.run(run())
    assert not gone["ok"] and "no longer on the canvas" in gone["error"]


def test_look_in_paint_tells_the_game_not_the_ink():
    pytest.importorskip("numpy")
    a, sheet = table(messy=True)

    async def send_frame(f, note=""):
        return True

    a.backend.send_frame = send_frame

    async def run():
        first = await a.tool_look()
        await a.tool_paint(["grid"])
        sheet.by_hand(3)
        looked = await a.tool_look()
        a._game.cancel()
        return first, looked

    first, looked = asyncio.run(run())
    assert "tic-tac-toe" not in first["note"] and "1 2 X / 4 5 6 / 7 8 9" in looked["note"]


def test_it_does_not_play_twice_in_a_row():
    pytest.importorskip("numpy")
    a, _ = table()

    async def run():
        await a.tool_paint(["grid"])
        assert (await a.tool_paint(["x 1", "o best"]))["ok"]
        again = await a.tool_paint(["o best"])
        a._game.cancel()
        return again

    again = asyncio.run(run())
    assert not again["ok"] and "user's turn" in again["error"] and a._ttt.board == {1: "X", 5: "O"}
