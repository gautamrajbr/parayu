<h1>
  <img src="docs/assets/parayu.svg" width="100%" alt="Parayu, Malayalam for go on, say it" />
</h1>

**Say it out loud. Your Windows PC does it.**

Parayu (പറയൂ) is Malayalam for "go on, say it". Tell it to open an app, fill a form, sort a column in Excel or draw in Paint, and it uses your real mouse and keyboard to get it done.

[Try saying](#try-saying) · [What I added](#what-i-added) · [Five ways to work](#five-ways-to-work) · [Build it](#build-it) · [Safety](#safety) · [Credits](#credits)

## Try saying

- *"Open Notepad and write a shopping list for pancakes."*
- *"Make the title bold and center it."*
- *"Where do I change the page margins?"* It circles the button instead of clicking it.
- *"Click OK when the dialog shows up."* It waits, then clicks.
- *"Find each company's cheapest paid plan and link to the price."* It checks up to five websites at once and gives you one table.

Don't want to talk? Press **Ctrl + Space** and type.

## What I added

**It starts before you finish.** Say "Open Chrome and find me a flight" and Chrome opens at the word "and". Only harmless commands run early: opening an app, website or folder, changing tab, zooming and scrolling. Everything else waits for the full sentence. The code is in [`early.py`](src/freefall/live/early.py), with [tests](tests/test_live_early.py).

The rest is on the [`live-windows-paint-games`](../../tree/live-windows-paint-games) branch and not merged yet:

- **It asks before Send, Delete and Pay**, anywhere on the desktop.
- **It never mistakes "Don't save" for "Save".**
- **It keeps talking** when the connection drops or a key is rejected.
- **It plays tic-tac-toe with you in Paint.**
- **It handles longer jobs:** up to 24 steps at once instead of 12, and 300 things on screen instead of 150.
- **It tells you the truth** about which steps ran and which didn't.

<img src="docs/assets/parayu-results.svg" width="100%" alt="Real voice tests on a real PC: web pages 8 of 8, Windows and files 7 of 8, long jobs 5 of 7, first action about 0.3 seconds after you stop talking" />

<sub>Measured on that branch on 24 December 2026 with Gemini Live and a computer-made voice. The web result is from the run just before the last changes. Fixes for the three misses are written but not yet tested by voice. <a href="../../blob/live-windows-paint-games/STATUS.md">Full status</a></sub>

## Five ways to work

| Mode | What it does |
| :-- | :-- |
| **Drive** | Uses your real mouse and keyboard, on the whole desktop or in one app |
| **Background** | Works inside one app while your mouse stays yours |
| **Guide** | Points at things with rings and arrows, and touches nothing |
| **Dry run** | Writes out the plan first, and touches nothing |
| **Desks** | Sends up to five separate browsers to research, then makes one table |

It works with Gemini Live or OpenAI Realtime for voice. Typed tasks also work with Anthropic, OpenRouter, DeepSeek, Ollama, LM Studio and others. Simple commands need no key at all.

## Build it

There is no installer yet, so you build it from source on Windows 11. You need PowerShell 7, Git, Python 3.11 or newer, Rust (MSVC), the Visual Studio C++ Build Tools, a Windows SDK and .NET Framework 4.8.

```powershell
git clone https://github.com/gautamrajbr/parayu.git
cd parayu
./pc/engine.ps1
./pc/ui.ps1
./pc/package.ps1
```

The app lands in `dist`. Open it, add a free Gemini key, click **Start Live** and say "Type hello" with Notepad open. The [full guide](pc/README.md) covers every setting.

**Inside:** a C# and WPF app ([`pc`](pc)), a Python brain ([`src/freefall`](src/freefall)) and a Rust client that sees and controls Windows ([`clients/windows`](clients/windows)). [How it fits together](pc/ARCHITECTURE.md).

## Safety

- **Press Esc twice to stop it** at any time.
- **You choose what it sees.** An online model can receive your task, your screen and, in Live, your voice. Keep private things out of view.
- **Password fields are masked**, and screen sharing pauses if it can't tell where they are. Other secrets on screen can still be seen. [Choose apps to hide](pc/README.md#hidden-apps-and-password-fields).
- **Check before you approve.** Look at the app and the destination before you allow a sensitive step.
- **Keys stay on your PC**, encrypted by Windows. Online models may charge for use.

## Credits

Parayu is my fork of [Jump Master](https://github.com/nadkilani/jump-master) by nadkilani, which is built on [Freefall](https://github.com/walidboulanouar/freefall). They made the app this starts from. Everything under "What I added" is mine.

[MIT license](LICENSE)
