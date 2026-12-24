"""Drawing in Paint by voice: a tic-tac-toe board and plain shapes, as mouse
strokes on the canvas. The strokes are ordinary `drag` lines, so the safety
gate and the executor treat them as any other act; places are percent of the
canvas or a cell number, never pixels the model has to guess."""

from __future__ import annotations

import math
import re

from ..commands import MAX_STROKES_PER_TURN

APPS = frozenset({"mspaint"})  # program names whose canvas is read (app_windows.Win32.canvas)
SHAPES_MAX = 12
SMALL_PX = 300  # a canvas lower or narrower than this is made larger before a board is drawn
ROUND = 24  # strokes of a circle
USAGE = "use: clear, grid, x CELL, o CELL, o best, mark x CELL, mark o CELL, line X1 Y1 X2 Y2, circle X Y R (cells 1 to 9, the rest 0 to 100)"
_CELL = re.compile(r"^(mark\s+)?([xo])\s+([1-9]|best)$")
_WINS = ("123", "456", "789", "147", "258", "369", "159", "357")

Rect = tuple[int, int, int, int]


class Game:
    """One tic-tac-toe game on the canvas. The board is what was played, never
    what the canvas happens to hold: it can have old lines and drawings on it."""

    def __init__(self, me: str = "O") -> None:
        self.me = me
        self.board: dict[int, str] = {}
        self.hand: set[int] = set()  # cells the person drew on by hand
        self.before = None  # the canvas with the empty grid: a mark is a change against it

    def take(self, cells: list[int]) -> bool:
        """The person's new marks. More than two at once is no move: the
        canvas scrolled, or something covers it."""
        new = [n for n in cells if n not in self.board]
        if not new or len(new) > 2:
            return False
        self.board.update(dict.fromkeys(new, "X" if self.me == "O" else "O"))
        self.hand.update(new)
        return True


def _drag(x1: float, y1: float, x2: float, y2: float) -> str:
    return f"drag {round(x1)} {round(y1)} {round(x2)} {round(y2)}"


def _circle(x: float, y: float, r: float) -> list[str]:
    at = [
        (x + r * math.cos(2 * math.pi * i / ROUND), y + r * math.sin(2 * math.pi * i / ROUND)) for i in range(ROUND + 1)
    ]
    moves = [f"move {round(a)} {round(b)}" for a, b in at]
    return [moves[0], "hold mouse left", *moves[1:], "release mouse"]


def batches(lines: list[str]) -> list[list[str]]:
    """The lines in runs of at most MAX_STROKES_PER_TURN strokes, the most the
    brain lets through at once; a stroke is never split."""
    out: list[list[str]] = [[]]
    strokes_in = 0
    for i, line in enumerate(lines):
        starts = line.startswith("drag") or (line.startswith("move") and lines[i + 1 : i + 2] == ["hold mouse left"])
        if starts:
            if strokes_in == MAX_STROKES_PER_TURN:
                out.append([])
                strokes_in = 0
            strokes_in += 1
        out[-1].append(line)
    return [b for b in out if b]


def _board_at(canvas: Rect) -> tuple[float, float, float]:
    """Left, top and cell size of the board drawn on this canvas."""
    x0, y0, w, h = canvas
    side = 0.9 * min(w, h)
    return x0 + (w - side) / 2, y0 + (h - side) / 2, side / 3


def on_frame(canvas: Rect, display: Rect, frame) -> Rect:
    """The canvas in the pixels of a frame of its display."""
    sx, sy = frame.width / display[2], frame.height / display[3]
    x, y = round((canvas[0] - display[0]) * sx), round((canvas[1] - display[1]) * sy)
    return (
        x,
        y,
        round((canvas[0] + canvas[2] - display[0]) * sx) - x,
        round((canvas[1] + canvas[3] - display[1]) * sy) - y,
    )


def middles(canvas: Rect) -> list[tuple[int, int]]:
    bx, by, cell = _board_at(canvas)
    return [(round(bx + (c + 0.5) * cell), round(by + (r + 0.5) * cell)) for r in range(3) for c in range(3)]


def board_text(board: dict[int, str]) -> str:
    rows = [" ".join(board.get(r + c, str(r + c)) for c in range(3)) for r in (1, 4, 7)]
    won = winner(board)
    end = f"; {won} has won" if won else "; the board is full, a draw" if len(board) == 9 else ""
    return " / ".join(rows) + end


def winner(board: dict[int, str]) -> str | None:
    return next(
        (
            board[int(a)]
            for a, b, c in _WINS
            if int(a) in board and board[int(a)] == board.get(int(b)) == board.get(int(c))
        ),
        None,
    )


def starter(board: dict[int, str]) -> str:
    """Who made the first mark, on a board kept in the order it was played."""
    return next(iter(board.values()), "X")


def to_move(board: dict[int, str], first: str = "X") -> str:
    """`first` started, so it moves when both have the same number of marks."""
    marks = list(board.values())
    other = "O" if first == "X" else "X"
    return first if marks.count(first) <= marks.count(other) else other


def best(board: dict[int, str], me: str) -> int | None:
    """The best free cell for `me`: a win soonest, else no loss. None when
    the game is over."""
    other = "O" if me == "X" else "X"

    def score(b: dict[int, str], turn: str) -> int:
        if won := winner(b):
            return (10 - len(b)) * (1 if won == me else -1)
        if len(b) == 9:
            return 0
        after = [score({**b, n: turn}, other if turn == me else me) for n in range(1, 10) if n not in b]
        return max(after) if turn == me else min(after)

    if winner(board) or len(board) == 9:
        return None
    # The middle, then the corners, when several are as good.
    return max((n for n in (5, 1, 3, 7, 9, 2, 4, 6, 8) if n not in board), key=lambda n: score({**board, n: me}, other))


def strokes(
    shapes: list[str], canvas: Rect, board: dict[int, str], seen: frozenset[int] = frozenset()
) -> tuple[list[str], dict[int, str]]:
    """The drag lines for `shapes` on `canvas` (x, y, w, h), and the board
    after them. `seen`: cells the person drew on by hand. ValueError says what is wrong; then nothing is drawn."""
    x0, y0, w, h = canvas
    bx, by, cell = _board_at(canvas)
    side = 3 * cell
    lines: list[str] = []
    board = dict(board)
    if not shapes or len(shapes) > SHAPES_MAX:
        raise ValueError(f"1 to {SHAPES_MAX} shapes; {USAGE}")
    for shape in shapes:
        text = " ".join(str(shape).lower().replace(",", " ").split())
        if text == "grid":
            board = {}
            for i in (1, 2):
                lines.append(_drag(bx + i * cell, by, bx + i * cell, by + side))
                lines.append(_drag(bx, by + i * cell, bx + side, by + i * cell))
        elif m := _CELL.match(text):
            if m[3] == "best":
                if m[1]:
                    raise ValueError(f"which cell? {USAGE}")
                if board and winner(board) is None and to_move(board, starter(board)) != m[2].upper():
                    raise ValueError(f"it is the user's turn. Board: {board_text(board)}")
                if (n := best(board, m[2].upper())) is None:
                    continue  # the move before it ended the game
            else:
                n = int(m[3])
            if board.get(n) == m[2].upper() and seen and n in seen:
                continue  # the person drew this mark by hand already
            if n in board:
                raise ValueError(f"cell {n} is taken by {board[n]}. Board: {board_text(board)}")
            board[n] = m[2].upper()
            cx, cy, r = bx + ((n - 1) % 3 + 0.5) * cell, by + ((n - 1) // 3 + 0.5) * cell, 0.3 * cell
            if m[1]:
                continue  # the person drew it
            if m[2] == "x":
                lines += [_drag(cx - r, cy - r, cx + r, cy + r), _drag(cx + r, cy - r, cx - r, cy + r)]
            else:
                lines += _circle(cx, cy, r)
        else:
            kind, *rest = text.split()
            try:
                v = [float(n) for n in rest]
            except ValueError:
                v = []
            if any(not 0 <= n <= 100 for n in v) or (kind, len(v)) not in (("line", 4), ("circle", 3)):
                raise ValueError(f"{shape!r}: {USAGE}")
            px, py = x0 + v[0] * (w - 1) / 100, y0 + v[1] * (h - 1) / 100
            if kind == "line":
                lines.append(_drag(px, py, x0 + v[2] * (w - 1) / 100, y0 + v[3] * (h - 1) / 100))
            else:
                r = min(v[2] * min(w, h) / 100, px - x0, py - y0, x0 + w - 1 - px, y0 + h - 1 - py)
                lines += _circle(px, py, r)
    return lines, board
