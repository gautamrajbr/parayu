"""The daily test types with the real keyboard: it must never do that in a
window that is not its own. Notepad opened with a file of the user's once, and
the test's text was typed and saved into it."""

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    import live_daily_test as daily
finally:
    sys.path.pop(0)


class Case:
    def __init__(self):
        self.sent = []
        self.worker = SimpleNamespace(act=lambda lines, **_: self.sent.append(lines) or {"ok": True})

    def left(self, cap=None):
        return cap or 1.0


def act(monkeypatch, front, lines, mine):
    monkeypatch.setattr(daily, "win", lambda: SimpleNamespace(foreground=lambda: front))
    case = Case()
    return daily.Jobs(case, set(), mine).act(lines), case.sent


@pytest.mark.parametrize("front", ["*my codes.txt - Notepad", "Inbox - Mail", "", "Documents - File Explorer"])
def test_nothing_is_typed_or_clicked_in_a_window_of_the_users(monkeypatch, front):
    for name, _, mine in daily.GROUPS:
        for lines in (['type "x"'], ["press ctrl+s"], ["click #3"]):
            result, sent = act(monkeypatch, front, lines, mine)
            assert result["ok"] is False and sent == [], name


def test_its_own_window_is_acted_in(monkeypatch):
    mine = dict((name, m) for name, _, m in daily.GROUPS)
    result, sent = act(monkeypatch, "JM Daily pressed - Google Chrome", ["press ctrl+s"], mine["web"])
    assert result["ok"] is True and sent == [["press ctrl+s"]]


def test_no_job_uses_notepad():
    text = Path(daily.__file__).read_text(encoding="utf-8")
    assert "notepad.exe" not in text and 'open "Notepad"' not in text


def test_a_run_is_compared_with_the_one_before(tmp_path):
    row = lambda name, ok: ("app", name, ok, 5, "")  # noqa: E731
    assert daily.save([row("a", True), row("b", False)], tmp_path) == "DAILY SCORE 1 of 2"
    for old in tmp_path.glob("*.json"):
        old.rename(tmp_path / "2000-01-01.json")
    text = daily.save([row("a", False), row("b", True)], tmp_path)
    assert "worse than last time: a" in text and "better: b" in text


@pytest.fixture
def real():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    try:
        import live_daily_real
    finally:
        sys.path.pop(0)
    return live_daily_real


@pytest.mark.parametrize("line", ["click 5 5", 'type "x"', "press enter", "press ctrl+s", "press alt+tab", "drag 1 1 2 2",
                                  "scroll 5 5 0 3", 'open "Notepad"', 'open "https://example.com"', "press win+e"])
def test_the_real_model_cannot_act_in_a_window_of_the_users(real, line):
    assert not real.allowed(line, "my codes.txt - Notepad")


def test_the_real_model_can_do_its_jobs(real):
    assert real.allowed("click 5 5", "JM Daily - Google Chrome") and real.allowed("press enter", "Save As")
    assert real.allowed('open "Calculator"', "Inbox - Mail") and real.allowed("press win+r", "")
    # Nothing but what the jobs need is opened, from its own window either.
    assert not real.allowed('open "Notepad"', "JM Daily - Google Chrome")
