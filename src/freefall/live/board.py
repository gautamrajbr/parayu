"""Find a tic-tac-toe board in a screen picture: two long level lines crossed
by two long upright ones. The live model reads such a board well but points at
its cells badly, so the cell it names is turned into a place here."""

from __future__ import annotations

from itertools import combinations

import numpy as np
from PIL import Image

CONTRAST = 28  # a line differs this much from both of its sides, of 255
MIN_PART = 0.18  # a line is at least this part of the picture's height
GAP_PX = 14  # a line may be hidden this far: a crossing, a glow
MAX_LINES = 40
INK = 0.004  # a cell with this part of it drawn on has a mark, even in thin pencil
SPAN = 0.25  # a mark is at least this part of a cell wide and high: not a stray line, a dot or a brush pointer


def _lines(gray: np.ndarray, shortest: int) -> list[tuple[int, int, int]]:
    """Level lines as (y, first x, last x), the longest first."""
    out = []
    for reach in (3, 6, 10):  # half the thickness a line may have
        near, up, down = gray[reach:-reach], gray[: -2 * reach], gray[2 * reach :]
        for on in (np.minimum(near - up, near - down) > CONTRAST, np.minimum(up - near, down - near) > CONTRAST):
            wide = on.copy()  # a line drawn by hand is not quite level
            for by in range(1, 4):
                wide[by:] |= on[:-by]
                wide[:-by] |= on[by:]
            on = wide
            for y in np.nonzero(on.sum(axis=1) >= shortest * 0.8)[0]:
                xs = np.nonzero(on[y])[0]
                for part in np.split(xs, np.nonzero(np.diff(xs) > GAP_PX)[0] + 1):
                    if part[-1] - part[0] >= shortest and len(part) >= 0.8 * (part[-1] - part[0]):
                        out.append((int(y) + reach, int(part[0]), int(part[-1])))
    kept: list[tuple[int, int, int]] = []
    for y, a, b in sorted(out, key=lambda s: s[1] - s[2]):  # one of each thick line
        if not any(abs(y - k[0]) <= 12 and a < k[2] and b > k[1] for k in kept):
            kept.append((y, a, b))
    return kept[:MAX_LINES]


def _pairs(lines):
    """Two parallel lines of about the same span, a third of it apart."""
    for p, q in combinations(sorted(lines), 2):
        span = max(p[2] - p[1], q[2] - q[1])
        if abs(p[1] - q[1]) < 0.12 * span and abs(p[2] - q[2]) < 0.12 * span and 0.2 * span < q[0] - p[0] < 0.5 * span:
            yield p[0], q[0], (p[1] + q[1]) / 2, (p[2] + q[2]) / 2


def cells(image: Image.Image) -> list[tuple[int, int]] | None:
    """The middles of cells 1 to 9, row by row, or None when the picture has
    no such board, or more than one."""
    gray = np.asarray(image.convert("L"), dtype=np.int16)
    shortest = max(40, int(MIN_PART * gray.shape[0]))
    found = []
    level, upright = list(_pairs(_lines(gray, shortest))), list(_pairs(_lines(gray.T, shortest)))
    for y1, y2, left, right in level:
        for x1, x2, top, bottom in upright:
            w, h = right - left, bottom - top
            inside = left < x1 and x2 < right and top < y1 and y2 < bottom
            middle = (
                abs((x1 + x2) / 2 - (left + right) / 2) < 0.12 * w
                and abs((y1 + y2) / 2 - (top + bottom) / 2) < 0.12 * h
            )
            if inside and middle and 0.5 < w / h < 2:
                cw, ch = x2 - x1, y2 - y1
                found.append(
                    [
                        (round((x1 + x2) / 2 + dx * cw), round((y1 + y2) / 2 + dy * ch))
                        for dy in (-1, 0, 1)
                        for dx in (-1, 0, 1)
                    ]
                )
    if not found or any(abs(f[4][0] - found[0][4][0]) + abs(f[4][1] - found[0][4][1]) > 30 for f in found):
        return None
    return found[0]


def read(image: Image.Image) -> tuple[list[tuple[int, int]] | None, dict[int, str]]:
    """The middles of the nine cells and the marks on them. An X has ink in the
    middle of its cell; an O has none there."""
    at = cells(image)
    if at is None:
        return None, {}
    return at, marks_at(image, at)


def marks_at(image: Image.Image, at: list[tuple[int, int]]) -> dict[int, str]:
    """The marks on the nine cells with these middles."""
    gray = np.asarray(image.convert("L"), dtype=np.int16)
    rx, ry = int(0.33 * (at[4][0] - at[3][0])), int(0.33 * (at[4][1] - at[1][1]))
    marks = {}
    for n, (x, y) in enumerate(at, 1):
        inside = gray[max(0, y - ry) : y + ry, max(0, x - rx) : x + rx]
        if not inside.size or _is_mark(np.abs(inside - np.median(inside)) > CONTRAST, 1.5 * rx, 1.5 * ry):
            mx, my = max(3, rx // 4), max(3, ry // 4)
            off = np.abs(inside - np.median(inside))
            strong = off > 0.5 * np.percentile(off, 98)  # the stroke, not its glow
            middle = strong[max(0, ry - my) : ry + my, max(0, rx - mx) : rx + mx]
            marks[n] = "X" if middle.size and middle.mean() > 0.05 else "O"
    return marks


def _is_mark(ink: np.ndarray, half_w: float, half_h: float) -> bool:
    """`ink` (one cell's drawn pixels) spreads both ways, as an X or an O
    does. The cell is 2 * half_w by 2 * half_h pixels."""
    if ink.mean() < INK:
        return False
    ys, xs = np.nonzero(ink)
    (left, right), (top, bottom) = np.percentile(xs, (2, 98)), np.percentile(ys, (2, 98))
    return right - left >= SPAN * 2 * half_w and bottom - top >= SPAN * 2 * half_h


def _pixels(image: Image.Image, size: tuple[int, int] | None = None) -> np.ndarray:
    image = image.convert("RGB")
    return np.asarray(image if size in (None, image.size) else image.resize(size), dtype=np.int16)


def new_marks(before: Image.Image, now: Image.Image, at: list[tuple[int, int]]) -> list[int]:
    """The cells (middles `at`, in `now`) with a mark in `now` that `before`
    does not have. What was on the canvas already is no mark, whatever it is."""
    changed = np.abs(_pixels(now) - _pixels(before, now.size)).max(axis=2) > CONTRAST
    cw, ch = at[4][0] - at[3][0], at[4][1] - at[1][1]
    rx, ry = int(0.36 * cw), int(0.36 * ch)
    out = []
    for n, (x, y) in enumerate(at, 1):
        cell = changed[max(0, y - ry) : y + ry, max(0, x - rx) : x + rx]
        if cell.size and _is_mark(cell, cw / 2, ch / 2):
            out.append(n)
    return out


def stands(image: Image.Image, at: list[tuple[int, int]]) -> bool:
    """The grid with these cell middles is in the picture: at least three of
    its four lines are there for most of their length."""
    gray = np.asarray(image.convert("L"), dtype=np.int16)
    there = 0
    for g, xs, ys in ((gray, at[0][0], at[0][1]), (gray.T, at[0][1], at[0][0])):
        cell = at[4][0] - at[3][0] if g is gray else at[4][1] - at[1][1]
        for i in (1, 2):  # the upright lines, then (turned) the level ones
            line, reach = round(xs + (i - 0.5) * cell), max(3, round(0.15 * cell))
            strip = g[max(0, round(ys - 0.4 * cell)) : round(ys + 2.4 * cell), max(0, line - reach) : line + reach]
            there += bool(strip.size) and (strip.max(axis=1) - strip.min(axis=1) > CONTRAST).mean() > 0.6
    return there >= 3


def blank(image: Image.Image) -> bool:
    gray = np.asarray(image.convert("L"), dtype=np.int16)
    return bool((np.abs(gray - np.median(gray)) > CONTRAST).mean() < 0.0005)
