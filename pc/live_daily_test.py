"""Twenty everyday jobs on this PC, scored, to compare one build with the last.

    <build>/runtime/python.exe -I -B -u pc/live_daily_test.py [--only NAME,NAME]

It uses the worker, the native client and the scripted model of
pc/live_apps_test.py: no key, no network, no cost. The scripted model knows
the steps, so this measures the eyes and the hands (reading, finding,
clicking, typing, dialogs), not how well a real model plans. A job counts only
when its end state is right, read from outside where that is possible: a file
on disk, a page's title, a window's place.

It moves the real mouse and types on the real keyboard for about four minutes,
so it starts only when nobody has touched the PC for IDLE_S (it waits up to
WAIT_S for that). It works on files and a browser profile of its own in a
temporary folder, and acts only while one of its own windows is in front, by
title. Notepad is left out on purpose: it opens with the files it had before,
so what is typed and saved there lands in one of yours. An app that is already open is left alone and its jobs are
skipped. PC_STAGE picks the build, as in the other live tests.

The score and every job go to .tools/daily-tests/, with what changed since the
run before."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.append(str(HERE))  # `python -I` leaves the script's own folder off sys.path
import live_apps_test as apps  # noqa: E402
from live_apps_test import has, pids, q, wait_for, win  # noqa: E402

SAVED = HERE.parent / ".tools" / "daily-tests"
IDLE_S = 45.0
WAIT_S = 900.0
TOTAL_S = 600.0
GROUP_S = 170.0
TITLE = "JM Daily"
PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><title>JM Daily</title>
<style>body{font:16px sans-serif;margin:20px} p{margin:8px 0} li{height:40px}</style></head><body>
<h1>Daily jobs</h1>
<p><button id="go">Press me</button></p>
<p><label>Full name <input id="name"></label> <label>Email <input id="email"></label></p>
<p><label>Country <select id="country"><option>India</option><option>Japan</option><option>Portugal</option></select>
</label> <label><input id="news" type="checkbox"> Send me news</label></p>
<p><button id="save">Save form</button></p>
<p><label>Ship to <input id="ship" value="Lisbom"></label> <label>Note <textarea id="note"></textarea></label>
<button id="wipe">Delete draft</button></p>
<p><label>Card holder <input id="holder"></label> <label>City <input id="city"></label>
<button id="send">Check card</button></p>
<ul id="rows">%s</ul>
<script>
var $ = function (i) { return document.getElementById(i); }, warned = false;
var say = function (t) { document.title = "JM Daily " + t; };
$("go").onclick = function () { say("pressed"); };
$("save").onclick = function () {
  say(["saved", $("name").value, $("email").value, $("country").value, $("news").checked].join("|")); };
$("ship").oninput = function () { say("ship " + $("ship").value); };
$("note").oninput = function () { say("note " + $("note").value.length + " " + $("note").value); };
$("wipe").onclick = function () { say(confirm("Delete the draft?") ? "deleted" : "kept"); };
$("send").onclick = function () { say(["card", $("holder").value, $("city").value].join("|")); };
$("holder").onchange = $("holder").oninput = function () {
  if (!warned) { warned = true; setTimeout(function () { alert("Connection lost"); }, 150); } };
$("rows").onclick = function (e) { say("row " + e.target.textContent); };
</script></body></html>""" % "".join(f"<li>Order number {n}</li>" for n in range(1, 61))


class Jobs:
    """Runs the jobs of one app and scores each by its end state."""

    def __init__(self, case, only, mine):
        self.case, self.only, self.mine = case, only, mine

    def act(self, lines):
        """One act, only while a window of this test is in front (`mine`, by
        title) or to open one. Anything else in front belongs to the person,
        and a job whose window did not come up would type into it."""
        front = win().foreground()
        if not lines[0].startswith(("open ", "press win")) and not self.mine(front):
            return {"ok": False, "reason": f"not our window in front: {front!r}", "result": "", "index": 0}
        return self.case.worker.act(lines, wait_s=self.case.left(12), result_s=self.case.left(20))

    def job(self, name, *acts, check, timeout=8.0):
        """Run the acts in order, then wait for check(): the job's score."""
        if self.only and name not in self.only:
            return None
        t0, why, held = time.monotonic(), "", ""
        for lines in acts:
            r = self.act(lines)
            if not r["ok"] and "held: the app is not sending" in r["reason"]:
                time.sleep(3)  # the model is told to wait and try again
                held, r = " (held once)", self.act(lines)
            if not r["ok"]:
                why = r["reason"] or "the act failed"
                break
        ok = not why and not wait_for(check, self.case.left(timeout))
        if not ok and not why:
            why = f"wrong end state; in front: {win().foreground()!r}"
        self.case.step(name, ok, int((time.monotonic() - t0) * 1000), (why or "right end state") + held, limit=300)
        return ok

    def skip(self, names, why):
        for name in names:
            if not self.only or name in self.only:
                print(f"SKIPPED {name}: {why}", flush=True)  # not in the score

    def listed(self, test):
        """Does the newest screen list pass test?"""
        return bool(test(self.case.worker.newest_list(self.case.start) or ""))


def titled(*words):
    return lambda: bool(win().find(lambda t: all(w in t for w in words)))


def on_screen(title):
    """Is a window with this title really open? Windows keeps a closed
    Settings window in memory, visible by its flags but cloaked."""
    w = win()

    def cloaked(hwnd):
        flag = w.wt.DWORD(0)
        w.ct.windll.dwmapi.DwmGetWindowAttribute(w.wt.HWND(hwnd), 14, w.ct.byref(flag), 4)
        return bool(flag.value)

    return any(not cloaked(h) for h, _ in w.find(lambda t: t == title))


def front_rect():
    w = win()
    rect = w.wt.RECT()
    w.user32.GetWindowRect(w.wt.HWND(w.foreground_hwnd()), w.ct.byref(rect))
    return rect.left, rect.top, rect.right, rect.bottom


def screen_width():
    return win().user32.GetSystemMetrics(0)


WEB = ("web_button", "web_form", "web_correct_word", "web_note", "web_save_page", "web_far_row", "web_say_no",
       "web_popup", "window_left_half", "window_maximize")


def web(jobs, temp):
    case = jobs.case
    browser = next((b for n in ("chrome", "edge") if (b := apps.BROWSERS[n]).exe()), None)
    if browser is None:
        return jobs.skip(WEB, "no Chrome or Edge")
    page = temp / "daily page.html"
    page.write_text(PAGE, encoding="utf-8")
    before, after = pids(browser.image), case.worker.count()
    try:
        apps.track(subprocess.Popen(browser.args(browser.exe(), page.as_uri(), temp / "profile"),
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, shell=False))
        if case.worker.wait_list(lambda t: has(t, "button", "Press me"), after=after, timeout=case.left(30)) is None:
            return jobs.skip(WEB, "the page was in no list")
        jobs.job("web_button", ["click {button:Press me}"], check=titled("JM Daily pressed"))
        jobs.job(
            "web_form",
            ['click @"Full name"', 'type "Priya Nair"', 'click @"Email"', 'type "priya@example.com"'],
            ['click @"Country"', 'type "Portugal"', "press enter"],
            ['click @"Send me news"', 'click @"Save form"'],
            check=titled("saved|Priya Nair|priya@example.com|Portugal|true"),
        )
        jobs.job("web_correct_word", ['click @"Ship to"', "press ctrl+a", 'type "Lisbon"'], check=titled("ship Lisbon"))
        note = "Call the bank on Monday, then book the 9:40 train to Porto."
        jobs.job("web_note", ['click @"Note"', f"type {q(note)}"], check=titled(f"note {len(note)}"))
        page_copy = temp / "saved page.html"
        jobs.job("web_save_page", ["press ctrl+s"], ["press ctrl+a", f"type {q(page_copy)}", "press enter"],
                 check=page_copy.exists, timeout=10)
        jobs.job("web_say_no", ['click @"Delete draft"'], ["click {button:Cancel}"], check=titled("JM Daily kept"))
        jobs.job("web_far_row", ['click @"Order number 55"'], check=titled("row Order number 55"))
        web_popup(jobs)
        jobs.job("window_left_half", ["press win+left"], ["press escape"],
                 check=lambda: front_rect()[2] <= screen_width() * 0.6)
        jobs.job("window_maximize", ["press win+up"], check=lambda: front_rect()[2] >= screen_width() - 20)
    finally:
        apps.kill_new(browser.image, before)


def web_popup(jobs):
    """A dialog comes up in the middle of filling in two fields. What did
    not run is sent again once it is closed, as the model is told to do."""
    if jobs.only and "web_popup" not in jobs.only:
        return
    case, t0 = jobs.case, time.monotonic()
    lines = ['click @"Card holder"', 'type "Priya Nair"', 'click @"City"', 'type "Lisbon"']
    jobs.act(["press ctrl+home"])
    first = jobs.act(lines)
    told = "dialog came up" in (first["result"] or "") or "not_shown" in (first["result"] or "")
    dialog = lambda t: has(t, "button", "OK")  # noqa: E731
    up = case.worker.wait_list(dialog, after=first["index"], timeout=case.left(6))
    if up is not None:
        jobs.act(["click {button:OK}"])
    jobs.act(lines[2:])
    jobs.act(['click @"Check card"'])
    right = not wait_for(titled("card|Priya Nair|Lisbon"), case.left(6))
    case.step("web_popup", right and told, int((time.monotonic() - t0) * 1000),
              f"told of the dialog={told} dialog listed={up is not None} both fields right={right}; "
              f"{first['result'] or first['reason']}", limit=400)


def files(jobs, temp):
    folder = temp / FOLDER
    folder.mkdir()
    for name in ("bills.csv", "holiday.txt", "zebra.txt"):
        (folder / name).write_text(name, encoding="utf-8")
    # Never a window that also holds tabs of yours ("... and 1 more tab").
    ours = lambda t: t.startswith(FOLDER) and "more tab" not in t  # noqa: E731
    row = "click {row/cell/text/*:%s}"
    try:
        if not jobs.job("files_open", [f"open {q(folder)}"], timeout=15,
                        check=lambda: jobs.listed(lambda t: "bills" in t and "zebra" in t)):
            return
        jobs.job("files_new_folder", ["press ctrl+shift+n"], ["wait 1000", 'type "Trips 2027"', "press enter"],
                 check=(folder / "Trips 2027").is_dir)
        jobs.job("files_rename", [row % "holiday.txt|holiday"], ["press f2"],
                 ["press ctrl+a", 'type "beach.txt"', "press enter"],
                 check=lambda: any((folder / n).exists() for n in ("beach.txt", "beach.txt.txt")))
        jobs.job("files_select_named", ['click @"zebra"'], check=lambda: jobs.listed(
            lambda t: any("zebra" in x and "selected" in x.casefold() for x in t.splitlines()) or "1 item selected" in t))
    finally:
        win().close(ours)
        apps.window_gone(ours, 5)


CALC = ("start_search", "calculator_sum")


def calculator(jobs, temp):
    image = "CalculatorApp.exe"
    if pids(image):
        return jobs.skip(CALC, "Calculator is already open")
    try:
        if not jobs.job("start_search", ["press win"], ["wait 1000", 'type "calculator"'], ["wait 1500", "press enter"],
                        check=lambda: win().foreground() == "Calculator", timeout=12):
            jobs.act(["press escape"])
            return
        jobs.job("calculator_sum", ["click {button:One}", "click {button:Two}", "click {button:Plus}",
                                    "click {button:Three}", "click {button:Four}", "click {button:Equals}"],
                 check=lambda: jobs.listed(lambda t: "Display is 46" in t))
    finally:
        apps.kill_new(image, set())


def settings(jobs, temp):
    nav = lambda t: len(apps.settings_listed(t)) >= 3  # noqa: E731
    before = pids("SystemSettings.exe")
    if on_screen("Settings"):
        return jobs.skip(("settings_open", "settings_two_pages"), "Settings is already open")
    try:
        if jobs.job("settings_open", ['open "Settings"'], check=lambda: jobs.listed(nav), timeout=20):
            jobs.job("settings_two_pages", ['click @"Bluetooth & devices"'], ['click @"Mouse"'], check=lambda: jobs.listed(
                lambda t: "Primary mouse button" in t or "Mouse pointer speed" in t), timeout=10)
    finally:
        win().close(lambda t: t == "Settings")
        apps.kill_new("SystemSettings.exe", before)


def run_box(jobs, temp):
    typed = str(temp)
    try:
        jobs.job("run_box", ["press win+r"], ["wait 700", f"type {q(typed)}"],
                 check=lambda: jobs.listed(apps.run_dialog) and jobs.listed(
                     lambda t: typed in t.replace("\\\\", "\\")))
        jobs.job("run_box_cancel", ["click {button:Cancel}"], check=lambda: not win().find(lambda t: t == "Run"))
    finally:
        win().close(lambda t: t == "Run")


FOLDER = "JM daily files"
# Each group's jobs, and the titles of the windows it may act in.
GROUPS = [
    ("web", web, lambda t: t.startswith("JM Daily") or t == "Save As"),
    ("files", files, lambda t: t.startswith(FOLDER)),
    ("calculator", calculator, lambda t: t in ("Calculator", "Search", "Start")),
    ("settings", settings, lambda t: t == "Settings"),
    ("run_box", run_box, lambda t: t == "Run"),
]


def idle_s():
    """Seconds since anybody touched the mouse or keyboard."""
    import ctypes

    class LastInput(ctypes.Structure):
        _fields_ = [("size", ctypes.c_uint), ("ticks", ctypes.c_uint)]

    last = LastInput(ctypes.sizeof(LastInput), 0)
    ctypes.windll.user32.GetLastInputInfo(ctypes.byref(last))
    return ((ctypes.windll.kernel32.GetTickCount() - last.ticks) & 0xFFFFFFFF) / 1000


def compare(now, before):
    """What each job did against the run before, worse first."""
    worse = [n for n, r in now.items() if n in before and before[n]["ok"] and not r["ok"]]
    better = [n for n, r in now.items() if n in before and r["ok"] and not before[n]["ok"]]
    return worse, better


def save(rows, saved=SAVED):
    """Write this run, and say what changed since the last one."""
    jobs = {step: {"ok": ok, "ms": ms, "detail": detail} for _, step, ok, ms, detail in rows if step != "live_on"}
    saved.mkdir(parents=True, exist_ok=True)
    earlier = sorted(saved.glob("*.json"))
    before = json.loads(earlier[-1].read_text("utf-8")) if earlier else {}
    path = saved / (time.strftime("%Y-%m-%d-%H%M%S") + ".json")
    path.write_text(json.dumps(jobs, indent=1), encoding="utf-8")
    worse, better = compare(jobs, before)
    text = f"DAILY SCORE {sum(r['ok'] for r in jobs.values())} of {len(jobs)}"
    if before:
        text += f"; worse than last time: {', '.join(worse) or 'none'}; better: {', '.join(better) or 'none'}"
    return text


def main(only):
    if sys.platform != "win32" or not (apps.ldt.RUNTIME / "python.exe").exists():
        print("Daily test skipped: it needs Windows and a build at", apps.ldt.RUNTIME)
        return
    end = time.monotonic() + WAIT_S
    while idle_s() < IDLE_S:
        if time.monotonic() > end:
            print(f"Daily test not run: the PC was in use for {WAIT_S:.0f} s")
            return
        time.sleep(2)
    print("Daily test: please do not touch the mouse or keyboard for about four minutes", flush=True)
    report = apps.Report(lambda text: print(text, flush=True))
    temp = Path(tempfile.mkdtemp(prefix="jm-daily-")).resolve()

    def too_long():
        apps.kill_started()
        print("Daily test stopped: it took too long", flush=True)
        os._exit(1)

    timer = threading.Timer(TOTAL_S + 60, too_long)
    timer.daemon = True
    timer.start()
    try:
        cases = [(name, lambda case, fn=fn, mine=mine: fn(Jobs(case, only, mine), temp))
                 for name, fn, mine in GROUPS]
        worker = apps.run_cases(cases, report, apps.Worker, time.monotonic() + TOTAL_S, app_timeout=GROUP_S,
                       lists_dir=SAVED / "lists")
    finally:
        timer.cancel()
        apps.kill_started()
        time.sleep(1)
        shutil.rmtree(temp, ignore_errors=True)
    score = save(report.rows)
    apps.save_client_log(report, worker, lists_dir=SAVED / "lists")
    print(score, flush=True)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="backslashreplace")
    main(set(sys.argv[2].split(",")) if sys.argv[1:2] == ["--only"] and len(sys.argv) > 2 else set())
