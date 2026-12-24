# Status: where Jump Master stands and how to go on

Written 2026-12-24, on branch `live-windows-paint-games`.

The goal: a Windows voice agent that does what the user asks, as well and as fast as OpenAI
Skydive. It is not there yet.

Jump Master is the app. Freefall is the engine inside it.

## Continue on another PC

1. Get the code:

   ```
   git clone -b live-windows-paint-games https://github.com/gautamrajbr/auto-ai.git jump-master
   cd jump-master
   ```

2. Copy the `.env` file with the Gemini keys from the old PC by hand (a USB stick). It is not in
   git, on purpose. Put it in the `jump-master` folder.
3. Tell Windows where it is, then open a new terminal:

   ```
   setx JUMP_MASTER_GEMINI_KEY_FILE "C:\path\to\jump-master\.env"
   ```

4. Build the app. The built app is not in git either. What to install first, and the commands
   (`pc/engine.ps1`, `pc/ui.ps1`, `pc/package.ps1`), are in
   [pc/README.md](pc/README.md#developer-rebuild). The result is in `dist`.

   Shortcut: copy the folder `dist\JumpMaster-Flower` from the old PC and start `JumpMaster.exe`
   in it. It holds everything up to commit `dfdb4d4`.
5. Open the folder in Claude Code and say: "Read STATUS.md and continue."

## Results so far

Each job is one spoken sentence to real Gemini Live on a real PC. It counts only when the end
state is right.

| Jobs | Last result | Notes |
| --- | --- | --- |
| Web pages (8) | 8 of 8 | |
| Long, many steps (7) | 5 of 7 | failed: correct a table, change of mind |
| Windows, files, calculator, settings (8 of 9 run) | 7 of 8 | failed: move a file |

- The three failures have fixes in `dfdb4d4`. **Those fixes have not been tried with real Gemini
  yet**; that run was stopped at its start.
- The web result is from the run before the last changes.
- First action: about 0.3 s after the user stops talking (median).
- An 18 step form: 4.1 s, was 5.7 s. Right 20 times out of 20 with scripted steps.
- Full Python suite on Windows at `dfdb4d4`: 6,762 passed, 0 failed.
- Rust client on Windows: core tests, 174 Windows tests and clippy pass.
- Real Gemini runs have cost about $5 so far, by the app's own estimate.

## What changed on this branch

- **Safety:** on the whole desktop, a click on Send, Delete or Pay ran without asking. It asks now.
- **Safety:** "Save" could press "Don't save" when both were on screen. Fixed.
- What the user says not to do ("do not press enter", "don't send it") is not done.
- A named file is not swapped for another one without a second look.
- Dropdowns, opening folders, the Run box and switching windows wait until they are ready.
- New text replaces short old text in a one-line field.
- An interrupted act says which steps did not run.
- Up to 24 steps in one act, was 12. Up to 300 screen elements, was 150.
- Gemini goes on to the next key when one is rejected, and reconnects.
- The model's context is capped at 24,000 tokens, to lower the cost.
- It finds the chat box of Codex or Claude Code inside a code editor.

## Next steps, in order

1. Run all 24 jobs with real Gemini and fix what fails.
2. Send only what changed in the screen list (`--diffs`) and compare accuracy and cost with whole
   lists. `resolve.LIST_DIFFS` stays off until that is measured.
3. Cut the time between steps further.
4. Add longer jobs across several real apps.

Not checked: the user's own voice (the runs use a Windows voice), typing into the real Codex and
Claude Code boxes, and a side by side with Skydive, which needs a ChatGPT plan that has it.

For the owner to decide: the safety check also asks before some harmless steps, such as Cancel in
a "Delete?" box, or Enter when renaming a file. Asking less there loosens the safety check, so it
was left alone.

## Commands

Build folder below is `dist\JumpMaster-Flower`; use your own. Do not touch the mouse or keyboard
while the job tests run. They wait until the PC has been idle for 45 seconds.

```
# free: twenty everyday jobs with scripted steps
set PC_STAGE=JumpMaster-Flower
dist\JumpMaster-Flower\runtime\python.exe -I -B -u pc\live_daily_test.py

# costs money: the same kind of jobs spoken to real Gemini, about $0.25 to $0.60 a run
dist\JumpMaster-Flower\runtime\python.exe -I -B -u pc\live_daily_real.py
dist\JumpMaster-Flower\runtime\python.exe -I -B -u pc\live_daily_real.py --long
dist\JumpMaster-Flower\runtime\python.exe -I -B -u pc\live_daily_real.py --only web_form,files_move
```

Each real run stops starting new jobs at $0.60, so run the daily jobs in two halves with `--only`.
Results go to `.tools/daily-tests/real/`.

To try a Python change without a full build, copy the file from `src/freefall/...` to
`<build>/runtime/Lib/site-packages/freefall/...` and run
`<build>/runtime/python.exe -I -B pc/precompile.py <build>/runtime`.

## Rules to keep

- Unset `JUMP_MASTER_GEMINI_KEY_FILE` before running pytest.
- Never let a test drive Notepad, or any app that reopens the user's own files. An early test
  typed into a real file that way. For the same reason, do not run `pc/live_apps_test.py` on a PC
  in daily use.
- Never put keys in code, tests, logs or git.
- Never loosen the safety check to make a job pass.
- Push only when the owner asks. Read [AGENTS.md](AGENTS.md) before opening a pull request.
