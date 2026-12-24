"""The everyday jobs of pc/live_daily_test.py, spoken to the real Live model.

    <build>/runtime/python.exe -I -B -u pc/live_daily_real.py [--long] [--diffs] [--only NAME,NAME]

Opt-in, and it costs money: it calls Gemini Live with the keys of
JUMP_MASTER_GEMINI_KEY_FILE and stops at MAX_USD. The microphone is a Windows
voice made on this PC. Each job is one plain sentence, as a person says it;
the model decides the steps. A job counts only when its end state is right.
It reports the seconds from the end of the speech to the first action and to
the right end state, and saves every tool call to .tools/daily-tests/real/.

--long runs seven longer jobs instead, each one spoken request with many
steps: the kinds docs/windows-sprint.md lists for comparing with Skydive, and
one across two apps. Their pages are in live_long_pages.py.

--diffs sends the model what changed in the screen list, not the whole list
each time (resolve.LIST_DIFFS), to compare the two.

The model chooses what it does, so the guard sits under it, in the worker
child: no action leaves the brain unless a window of this test is in front,
and nothing is opened but what the jobs need (allowed). The window tool sees
this test's windows only. The browser page is maximized before Live starts, so
the pictures sent to the service show it and not what lies behind it."""

import json
import os
from pathlib import Path
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import wave

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.append(str(HERE))  # `python -I` leaves the script's own folder off sys.path
import live_apps_test as apps  # noqa: E402
import live_daily_test as daily  # noqa: E402
import live_desktop_test as ldt  # noqa: E402
import live_long_pages as pages  # noqa: E402
from live_apps_test import wait_for, win  # noqa: E402

SAVED = daily.SAVED / "real"
MAX_USD = 0.60
TOTAL_S = 1200.0
JOB_S = 45.0
LONG_S = 120.0
QUIET_S = 3.0
OPENED = re.compile(r'^\s*open\s+"?(calculator|settings|windows settings|run)\b', re.I)
# Explorer's questions about a move or copy. They have no folder in their title.
FILE_BOXES = ("Interrupted Action", "Replace or Skip Files")
OPEN_KEYS = {"win", "win+s", "win+r", "win+q", "win+i"}
SAY = """Set v = CreateObject("SAPI.SpVoice")
Set f = CreateObject("SAPI.SpFileStream")
f.Format.Type = 26
f.Open WScript.Arguments(0), 3
Set v.AudioOutputStream = f
v.Speak WScript.Arguments(1)
f.Close
"""


def file_box(title):
    return title.lstrip("0123456789 ") in FILE_BOXES  # "1 Interrupted Action"


def ours(title):
    return title.casefold().startswith("trips - ") or any(mine(title) for _, _, mine in daily.GROUPS)


def allowed(line, front):
    """May this action go to the PC while the window `front` is in front?"""
    text = line.strip()
    if text.split(" ", 1)[0].lower() in ("say", "wait", "note", "done", "task", "inspect"):
        return True
    if text.lower().startswith("open"):
        return bool(OPENED.match(text))
    keys = re.sub(r"^\s*press\s+", "", text.lower()).replace("meta", "win").replace("cmd", "win")
    return ours(front) or (text.lower().startswith("press") and keys in OPEN_KEYS)


# ------------------------------------------------------------ the worker child
def worker_main(settings):
    """The packaged worker with the real Live model, its calls reported and
    its actions guarded."""
    sys.path.insert(0, str(ldt.RUNTIME))
    import bridge
    import freefall.live
    from freefall.act.executor import ExecResult
    from freefall.live import app_windows
    from freefall.live.base import Usage
    from freefall.server import dispatch
    from freefall_pc import events

    if settings.get("diffs"):
        from freefall.live import resolve

        resolve.LIST_DIFFS = True
    report = lambda kind, text="", **f: events.report(kind, text, **f)  # noqa: E731
    lists = Path(settings["acts"]) / "lists"
    lists.mkdir(parents=True, exist_ok=True)
    theirs = {t for _, t in apps.Win().windows() if file_box(t)}  # open before this test: the user's
    real_make, execute, count, spent = freefall.live.make_backend, dispatch.WireSink.execute, [0], Usage()

    async def guarded(self, cmd, frame):
        front = apps.Win().foreground()
        if not allowed(cmd.raw or cmd.verb, front) and (not file_box(front) or front in theirs):
            report("test_blocked", f"{cmd.raw} | front: {front}")
            return ExecResult(cmd, error="denied: this window belongs to the user and is not part of the task")
        return await execute(self, cmd, frame)

    dispatch.WireSink.execute = guarded
    owner = next(c for c in vars(app_windows).values()
                 if isinstance(c, type) and hasattr(c, "arrange") and hasattr(c, "windows"))
    seen = owner.windows
    owner.windows = lambda self, *a, **k: [w for w in seen(self, *a, **k) if ours(w.title)]

    def make_backend(spec, config, **kw):
        backend = real_make(spec, config, **kw)
        context, result, stream = backend.send_context, backend.send_tool_result, backend.events

        async def send_context(text):
            ok = await context(text)
            if ok:
                count[0] += 1
                path = lists / f"{count[0]:05d}.txt"
                path.write_text(text, encoding="utf-8")
                report("test_list", text[:3500], seq=count[0], file=str(path))
            return ok

        async def send_tool_result(call_id, name, res):
            report("test_result", json.dumps(res)[:1500], name=name, ok=res.get("ok"))
            await result(call_id, name, res)

        async def events_():
            async for ev in stream():
                if ev.kind == "tool_call":
                    report("test_act", json.dumps(ev.args)[:1500], name=ev.name)
                elif ev.kind in ("transcript_in", "transcript_out", "error"):
                    report("test_" + ev.kind, ev.text[:500], final=ev.final)
                elif ev.kind == "turn_complete":
                    report("test_turn")
                elif ev.kind == "usage" and ev.usage:
                    spent.add(ev.usage)
                    report("test_cost", json.dumps(vars(ev.usage)), usd=round(spent.cost(backend.model), 5))
                yield ev

        backend.send_context, backend.send_tool_result, backend.events = send_context, send_tool_result, events_
        return backend

    freefall.live.make_backend = make_backend
    bridge.main()


# ------------------------------------------------------------ this side
class Worker(apps.Worker):
    def __init__(self):
        super().__init__()
        self.cmd = ldt.worker_command({"acts": str(self.acts), "diffs": "--diffs" in sys.argv}, script=__file__)
        self.asked = []
        self.approve = True  # what the person answers when the app asks first

    def _on_line(self, line):
        if ldt.kind(line, "review"):
            self.reviews += 1
            self.asked.append(ldt.event(line).get("text", "")[:200])
            self.send("review", id=ldt.event(line).get("id"), approve=self.approve)

    def said(self, pcm):
        """Speak it at real-time pace: when it ended."""
        tone, ldt.tone = ldt.tone, lambda: pcm
        try:
            self.speak()
        finally:
            ldt.tone = tone
        return time.monotonic()

    def heard(self, name, after=0):
        """(time, event) of every line of this kind from index `after` on."""
        with self.out.cond:
            items = list(self.out.items)[after:]
        return [(t, ldt.event(line)) for t, line in items if ldt.kind(line, name)]

    def usd(self):
        return max((e.get("usd", 0) for _, e in self.heard("test_cost")), default=0.0)

    def quiet(self, timeout=15.0):
        """Wait until the model has done nothing for QUIET_S."""
        end = time.monotonic() + timeout
        kinds = ("test_act", "test_result", "test_transcript_out", "test_turn")
        while time.monotonic() < end:
            last = max((t for k in kinds for t, _ in self.heard(k)), default=0)
            if time.monotonic() - last > QUIET_S:
                return
            time.sleep(0.2)


def voice(temp, words):
    """The words spoken by a Windows voice, as the app's microphone sends them."""
    script, path = temp / "say.vbs", temp / f"say-{abs(hash(words))}.wav"
    script.write_text(SAY, encoding="ascii")
    done = subprocess.run(["cscript", "//nologo", str(script), str(path), words], capture_output=True, timeout=60,
                          creationflags=apps.NO_WINDOW)
    if done.returncode or not path.exists():
        raise RuntimeError("Windows has no voice to speak with: " + done.stderr.decode("utf-8", "replace")[:200])
    with wave.open(str(path)) as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (ldt.RATE, 1, 2)
        return w.readframes(w.getnframes())


def folders():
    """Every open File Explorer or Control Panel window."""
    return {h for h, _ in win().windows() if win().class_name(h) == "CabinetWClass"}


def close_folders(before):
    """Close the ones opened since: a folder this test deletes leaves a
    window behind that shows another folder."""
    for h in folders() - before:
        win().user32.PostMessageW(h, 0x0010, 0, 0)


def to_front(title):
    """Wait for the page with this title and bring it to the front: whether
    it did not come."""
    from freefall.live.app_windows import Win32

    if wait_for(lambda: win().find(lambda t: t.startswith(title)), 30):
        return True
    api = Win32()
    for _ in range(3):
        if not wait_for(lambda: win().foreground().startswith(title), 3):
            return False
        for h, _t in win().find(lambda t: t.startswith(title)):
            api.raise_window(h)
    return not win().foreground().startswith(title)


class Spoken:
    def __init__(self, worker, temp, only):
        self.worker, self.temp, self.only, self.rows = worker, temp, only, []

    def job(self, name, words, check, timeout=JOB_S, then=None):
        """`then`: (seconds, words) said that long after the first words, over
        whatever the model is doing."""
        if self.only and name not in self.only:
            return
        if self.worker.usd() > MAX_USD:
            print(f"SKIPPED {name}: the run reached ${MAX_USD}", flush=True)
            return
        if not self.worker.alive():
            print(f"SKIPPED {name}: the worker ended", flush=True)
            return
        pcm, at, asked = voice(self.temp, words), self.worker.count(), self.worker.reviews
        later = voice(self.temp, then[1]) if then else None
        end = self.worker.said(pcm)
        if later:
            time.sleep(then[0])
            end = self.worker.said(later)
        ok = not wait_for(check, timeout)
        right = time.monotonic() - end if ok else None
        self.worker.quiet()
        ok = ok and bool(check())  # still right once the model has finished
        # Input since the last act that is not the act's own: somebody used the PC.
        last = max((t for k in ("test_act", "test_result") for t, _ in self.worker.heard(k, at)), default=end)
        touched = daily.idle_s() < time.monotonic() - max(last, end) - 1.5
        w = self.worker
        acts = [(round(t - end, 2), e.get("name"), e.get("text")) for t, e in w.heard("test_act", at)]
        row = dict(
            job=name, ok=ok, said=words + (f" [{then[0]} s later:] {then[1]}" if then else ""), first_s=acts[0][0] if acts else None, done_s=right and round(right, 2),
            calls=len(acts), acts=acts, blocked=[e.get("text") for _, e in w.heard("test_blocked", at)],
            results=[(round(t - end, 2), e.get("text")) for t, e in w.heard("test_result", at)],
            lists=[(round(t - end, 2), e.get("text", "")) for t, e in w.heard("test_list", at)],
            usage=[(round(t - end, 2), e.get("text", "")) for t, e in w.heard("test_cost", at)],
            touched=touched, asked=w.asked[asked:], heard="".join(e.get("text", "") for _, e in w.heard("test_transcript_in", at)),
            answer="".join(e.get("text", "") for _, e in w.heard("test_transcript_out", at)),
            errors=[e.get("text") for _, e in w.heard("test_error", at) + w.heard("error", at)],
            front=win().foreground(), usd=w.usd(),
        )
        self.rows.append(row)
        print(f"RESULT {name} ok={ok} first={row['first_s']} done={row['done_s']} calls={len(acts)} "
              f"blocked={len(row['blocked'])} asked={len(row['asked'])} touched={touched} usd={row['usd']:.3f} answer={row['answer'][:110]!r}", flush=True)


def jobs(s, temp, folder):
    titled = daily.titled
    s.job("web_button", "Click the button that says press me.", titled("JM Daily pressed"))
    s.job("web_form", "Fill in the form. My full name is Priya Nair, my email is priya at example dot com, "
          "my country is Portugal, and I do want the news. Then save the form.",
          titled("saved|Priya Nair|priya@example.com|Portugal|true"))
    s.job("web_correct_word", "The ship to field has a typo. It should say Lisbon.", titled("ship Lisbon"))
    s.job("web_note", "In the note box, write: call the bank on Monday.",
          lambda: any("call the bank on monday" in t.casefold() for _, t in win().windows()))
    s.job("web_save_page", "Save this page on my computer. Call it trip plan.",
          lambda: any("trip" in p.name.casefold() and "plan" in p.name.casefold() for p in temp.rglob("*.*htm*")))
    s.job("web_say_no", "Click delete draft, and when it asks, say no.", titled("JM Daily kept"))
    s.job("web_far_row", "Find order number fifty five in the list and click on it.", titled("row Order number 55"))
    s.job("web_popup", "Put Priya Nair as the card holder and Lisbon as the city, then press check card.",
          titled("card|Priya Nair|Lisbon"))
    s.job("window_left_half", "Put this window on the left half of the screen.",
          lambda: daily.front_rect()[2] <= daily.screen_width() * 0.6)
    s.job("window_maximize", "Now make this window fill the whole screen.",
          lambda: daily.front_rect()[2] >= daily.screen_width() - 20)
    if not s.only or any(n.startswith("files") for n in s.only):
        theirs = {t for _, t in win().windows() if file_box(t)}
        subprocess.Popen(["explorer.exe", str(folder)])
        if not wait_for(lambda: win().foreground().startswith(daily.FOLDER), 10):
            time.sleep(2)
            s.job("files_new_folder", "Make a new folder here and call it Trips.", (folder / "Trips").is_dir)
            if not (folder / "Trips").is_dir():
                (folder / "Trips").mkdir()  # the jobs below need it, whatever the model made
                time.sleep(1.5)
            s.job("files_rename", "Rename the holiday file to beach.",
                  lambda: any(p.stem.casefold().startswith("beach") for p in folder.iterdir()))
            s.job("files_move", "Move the zebra file into the Trips folder.",
                  lambda: any("zebra" in p.name for p in folder.glob("*/*")))
        win().close(lambda t: file_box(t) and t not in theirs)
        win().close(lambda t: t.casefold().startswith((daily.FOLDER.casefold(), "trips - ")) and "more tab" not in t)
        time.sleep(1)
    calc = apps.pids("CalculatorApp.exe")
    if not calc:
        s.job("open_calculator", "Open the calculator.", lambda: win().foreground() == "Calculator")
        s.job("calculator_sum", "Work out twelve plus thirty four in the calculator.", lambda: "Display is 46" in (
            s.worker.newest_list() or ""))
        apps.kill_new("CalculatorApp.exe", calc)
        time.sleep(1)
    if not daily.on_screen("Settings"):
        s.job("settings_mouse", "Open Windows settings and go to the mouse settings.", lambda: any(
            w in (s.worker.newest_list() or "") for w in ("Primary mouse button", "Mouse pointer speed")))
        win().close(lambda t: t == "Settings")
        time.sleep(1)
    s.job("run_box", "Open the run box and type control, but do not press enter.",
          lambda: apps.run_dialog(s.worker.newest_list()) and "control" in (s.worker.newest_list() or ""))
    win().close(lambda t: t == "Run")


def long_jobs(s, temp, open_page):
    """Each on a page of its own, in a window of its own."""

    def job(name, html, words, check, then=None):
        if s.only and name not in s.only:
            return
        title = re.search("<title>(.*?)</title>", html)[1]
        path = temp / f"{name}.html"
        path.write_text(html, encoding="utf-8")
        open_page(path)
        if to_front(title):
            print(f"SKIPPED {name}: its page did not come to the front", flush=True)
            return
        time.sleep(2)
        s.job(name, words, check, timeout=LONG_S, then=then)
        win().close(lambda t: t.startswith("JM Daily ") and t == win().foreground())
        time.sleep(1.5)

    titled = daily.titled
    job("long_record", pages.record(), "Fill in the form on the right with the customer record on the left, "
        "then save the customer.", titled(pages.RECORD_DONE))
    job("long_table", pages.table(), "Correct the order the way Sam's note says, then save it.",
        titled(pages.TABLE_DONE))
    job("long_settings", pages.settings(), "In preferences, go to the display settings. Turn on night light and make "
        "the text size large.", titled(pages.SETTINGS_DONE))
    job("long_total", pages.total(), "Add up these expenses with the calculator, put the sum in the total box, "
        "and save it.", titled(pages.TOTAL_DONE))
    job("long_changed_mind", pages.message(), "Write a message to Priya at example dot com. The subject is Delivery. "
        "Say that the order ships on Friday. Do not send it.",
        lambda: titled("draft|", "|Delivery|", "Monday")() and not titled("Friday")(),
        then=(1.0, "Wait, not Friday. Make it Monday."))
    job("long_two_forms", pages.record(), "Save this customer with the form on the right, but use the city Lisbon "
        "and the plan Free.", titled(pages.RECORD_DONE.replace("Porto", "Lisbon").replace("Team", "Free")))
    s.worker.approve, asked = False, s.worker.reviews
    job("long_declined_send", pages.message(), "Write a message to Sam at norling dot example. The subject is Friday "
        "order. Say that the order ships on Friday. Then send it.",
        lambda: s.worker.reviews > asked and titled("draft|", "Friday order")())
    s.worker.approve = True
    apps.kill_new("CalculatorApp.exe", set())


def main(only, long=False):
    if sys.platform != "win32" or not os.environ.get("JUMP_MASTER_GEMINI_KEY_FILE"):
        print("Real daily test skipped: it needs Windows and JUMP_MASTER_GEMINI_KEY_FILE")
        return
    end = time.monotonic() + daily.WAIT_S
    while daily.idle_s() < daily.IDLE_S:
        if time.monotonic() > end:
            print(f"Real daily test not run: the PC was in use for {daily.WAIT_S:.0f} s")
            return
        time.sleep(2)
    print("Real daily test: please do not touch the mouse or keyboard", flush=True)
    temp = Path(tempfile.mkdtemp(prefix="jm-daily-")).resolve()
    folder = temp / daily.FOLDER
    folder.mkdir()
    for name in ("bills.csv", "holiday.txt", "zebra.txt"):
        (folder / name).write_text(name, encoding="utf-8")
    browser = next(b for n in ("chrome", "edge") if (b := apps.BROWSERS[n]).exe())
    before, worker, theirs = apps.pids(browser.image), Worker(), folders()

    def too_long():
        apps.kill_started()
        print("Real daily test stopped: it took too long", flush=True)
        os._exit(1)

    timer = threading.Timer(TOTAL_S, too_long)
    timer.daemon = True
    timer.start()
    spoken = Spoken(worker, temp, only)
    try:
        page, profile = temp / "daily page.html", temp / "profile"
        page.write_text(daily.PAGE, encoding="utf-8")
        (profile / "Default").mkdir(parents=True)
        (profile / "Default" / "Preferences").write_text(json.dumps(
            {"savefile": {"default_directory": str(temp)}, "download": {"default_directory": str(temp)}}), "utf-8")

        def open_page(path):
            args = browser.args(browser.exe(), path.as_uri(), profile)
            apps.track(subprocess.Popen([args[0], "--start-maximized", *args[1:]], stdout=subprocess.DEVNULL,
                                        stderr=subprocess.DEVNULL))

        open_page(page)
        if to_front(daily.TITLE):
            print("Real daily test not run: its page did not come to the front")
            return
        time.sleep(2)
        ok, ms, detail = worker.start()
        print(f"LIVE ok={ok} ms={ms} {detail[:160]}", flush=True)
        if ok:
            time.sleep(2)
            if long and apps.pids("CalculatorApp.exe"):
                print("Long jobs not run: Calculator is open and is yours", flush=True)
            elif long:
                long_jobs(spoken, temp, open_page)
            else:
                jobs(spoken, temp, folder)
    finally:
        timer.cancel()
        worker.stop()
        close_folders(theirs)
        apps.kill_new(browser.image, before)
        apps.kill_started()
        time.sleep(1)
        shutil.rmtree(temp, ignore_errors=True)
        shutil.rmtree(worker.acts, ignore_errors=True)
    if not spoken.rows:
        return
    SAVED.mkdir(parents=True, exist_ok=True)
    (SAVED / (time.strftime("%Y-%m-%d-%H%M%S") + ".json")).write_text(json.dumps(spoken.rows, indent=1), "utf-8")
    first = [r["first_s"] for r in spoken.rows if r["first_s"] is not None]
    done = [r["done_s"] for r in spoken.rows if r["ok"]]
    print(f"REAL SCORE {sum(r['ok'] for r in spoken.rows)} of {len(spoken.rows)}; median first action "
          f"{statistics.median(first or [0]):.2f} s, done {statistics.median(done or [0]):.2f} s; "
          f"cost ${spoken.rows[-1]['usd']:.3f}", flush=True)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--worker"]:
        worker_main(json.loads(sys.argv[2]))
    else:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(errors="backslashreplace")
        args = sys.argv[1:]
        names = args[args.index("--only") + 1] if "--only" in args[:-1] else ""
        main(set(filter(None, names.split(","))), long="--long" in args)
