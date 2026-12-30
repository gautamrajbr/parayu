<h1>
  <img src="docs/assets/parayu.svg" width="100%" alt="Parayu, Malayalam for go on, say it" />
</h1>

**Say it out loud. Your Windows PC does it.**

Parayu (പറയൂ) is Malayalam for "go on, say it". Tell it to open an app, fill a form, sort a column in Excel or draw in Paint, and it uses your real mouse and keyboard to get it done.

| | |
| :-- | :-- |
| **Runs on** | Windows 11, 64-bit |
| **You talk to it with** | Your voice, or the keyboard |
| **It works in** | One app you choose, or the whole desktop |
| **Voice** | Gemini Live or OpenAI Realtime |
| **Works without a key** | Simple commands, and a demo |
| **Stop it** | Press **Esc** twice |
| **Licence** | MIT |

[Try saying](#try-saying) · [How it works](#how-it-works) · [What I added](#what-i-added) · [Five ways to work](#five-ways-to-work) · [Build it](#build-it) · [Safety](#safety) · [Limits](#limits) · [What's next](#whats-next)

## Try saying

**Open and find things**
- *"Open Notepad and write a shopping list for pancakes."*
- *"Open Chrome and find me a flight."*
- *"Scroll down."*

**Work in Office**
- *"Make the title bold and center it."*
- *"Sort this column and make a chart."*

**Learn an app**
- *"Where do I change the page margins?"* It circles the button instead of clicking it.
- *"What changed in that chart?"* Turn on **Follow visual changes** first.

**Wait for something**
- *"Click OK when the dialog shows up."* It waits, then clicks.

**Research**
- *"Find each company's cheapest paid plan and link to the price."* It checks up to five websites at once and gives you one table.

## How it works

<img src="docs/assets/parayu-flow.svg" width="100%" alt="What happens when you talk. 1: you say it. 2: it looks at the buttons, fields and text on screen. 3: it acts with real clicks and typing. 4: it checks each step before the next." />

Windows already knows the name of most buttons and fields on your screen. Parayu reads that list, picks the right one by name and uses it. When an app doesn't share its buttons, it can work from a picture of the screen instead.

Three parts do the work:

| Part | Made with | Its job |
| :-- | :-- | :-- |
| [`pc`](pc) | C# and WPF | The window you see, settings and approvals |
| [`src/freefall`](src/freefall) | Python | The brain. It talks to the AI and plans the steps |
| [`clients/windows`](clients/windows) | Rust | The eyes and hands. It reads the screen, clicks and types |

They talk to each other only inside your PC. A new worker starts for every task, and only that worker gets your AI key. [Read the full design](pc/ARCHITECTURE.md).

## What I added

**It starts before you finish.** Say "Open Chrome and find me a flight" and Chrome opens at the word "and". Only harmless commands run early: opening an app, website or folder, changing tab, zooming and scrolling. Everything else waits for the full sentence. The code is in [`early.py`](src/freefall/live/early.py), with [tests](tests/test_live_early.py).

**What can run early**

| Kind | Examples |
| :-- | :-- |
| Apps | Chrome, Edge, Firefox, VS Code, Cursor, Excel, Word, PowerPoint, Figma, Spotify, WhatsApp |
| Websites | YouTube, Gmail, Google Drive, ChatGPT, Claude, GitHub, LinkedIn |
| Folders | Downloads, Documents, Pictures, Videos, Music |
| Browser | New tab, next tab, zoom, scroll |

The rest is on the [`live-windows-paint-games`](../../tree/live-windows-paint-games) branch and not merged yet. In all, my work so far is 29 commits across 76 files:

- **It asks before Send, Delete and Pay**, anywhere on the desktop.
- **It never mistakes "Don't save" for "Save".**
- **It keeps talking** when the connection drops or a key is rejected.
- **It plays tic-tac-toe with you in Paint.**
- **It handles longer jobs:** up to 24 steps at once instead of 12, and 300 things on screen instead of 150.
- **It tells you the truth** about which steps ran and which didn't.

<img src="docs/assets/parayu-results.svg" width="100%" alt="Real voice tests on a real PC: web pages 8 of 8, Windows and files 7 of 8, long jobs 5 of 7, first action about 0.3 seconds after you stop talking" />

<sub>Measured on that branch on 24 December 2026 with Gemini Live and a computer-made voice. The web result is from the run just before the last changes. Fixes for the three misses are written but not yet tested by voice. <a href="../../blob/live-windows-paint-games/STATUS.md">Full status</a></sub>

## Five ways to work

| Mode | What it does | Good for |
| :-- | :-- | :-- |
| **Drive** | Uses your real mouse and keyboard, on the whole desktop or in one app | Everyday jobs |
| **Background** | Works inside one app while your mouse stays yours | Working side by side |
| **Guide** | Points at things with rings and arrows, and touches nothing | Learning an app |
| **Dry run** | Writes out the plan first, and touches nothing | Checking before you trust it |
| **Desks** | Sends up to five separate browsers to research, then makes one table | Comparing prices or facts |

**Also inside**
- **Routines:** save a finished task and run it again by name.
- **Export:** turn a research table into an Excel or PowerPoint file, even without Office.
- **Offline speech:** a 639 MB download turns your speech into text on your own PC.
- **Usage limit:** set the most AI requests or minutes you want in one session.
- **For other AI tools:** a coding agent on your PC can ask it to do a task, and you still approve each one.

## Choose your AI

| You want | Use |
| :-- | :-- |
| To talk to it live | Gemini Live or OpenAI Realtime |
| To type tasks or use Desks | OpenAI, Anthropic, Google Gemini, OpenRouter, DeepSeek, Vercel AI Gateway or your ChatGPT plan |
| Everything on your own PC | Ollama or LM Studio |
| No AI at all | Local commands |

## Shortcuts

| Keys | What they do |
| :-- | :-- |
| **Esc** twice | Stop everything |
| **Ctrl + Space** | Open the small floating bar |
| **Ctrl + K** | Find an open app |
| **Ctrl + D** | Turn dictation on or off |
| **Ctrl + L** | List the buttons in the chosen app |
| **Ctrl + 1** to **5** | Point at a button from that list |

## Build it

There is no installer yet, so you build it from source on Windows 11.

**You need:** PowerShell 7, Git, Python 3.11 or newer, Rust (MSVC), the Visual Studio C++ Build Tools, a Windows SDK and .NET Framework 4.8.

```powershell
git clone https://github.com/gautamrajbr/parayu.git
cd parayu
./pc/engine.ps1
./pc/ui.ps1
./pc/package.ps1
```

The app lands in `dist`.

**First run**
1. Open the app and click **Get a free key** to make a Gemini key. Copy it, and the app picks it up.
2. Open Notepad, with nothing private on screen.
3. Click **Start Live** and say "Type hello".

No key? Right-click the icon near the clock and choose **Run the demo**. It uses a pretend screen and sends nothing. The [full guide](pc/README.md) covers every setting.

**Test it**

```powershell
python -m pip install -e . pytest pytest-asyncio
python -m pytest tests/test_live_early.py
```

That runs the 38 tests for the early commands. The full Python suite passed on Windows on my work branch on 24 December 2026, with 6,762 tests.

## Safety

- **Press Esc twice to stop it** at any time. This doesn't work in apps that run as administrator, so use the Stop button there.
- **You choose what it sees.** An online model can receive your task, your screen and, in Live, your voice. Keep private things out of view.
- **Password fields are masked**, and screen sharing pauses if it can't tell where they are. Other secrets on screen can still be seen. [Choose apps to hide](pc/README.md#hidden-apps-and-password-fields).
- **Check before you approve.** Look at the app and the destination before you allow a sensitive step. The safety check can't promise that every action is safe.
- **Keys stay on your PC**, encrypted by Windows. Online models may charge for use.

## Limits

- Dictation and hands-free requests understand English.
- Without headphones, it can't hear you while it is speaking.
- A long pause in the middle of a sentence can end your request.
- It can't point at things by name in an app that doesn't share its buttons with Windows.
- Desks start signed out, so they can't open pages that need your login.

**If something goes wrong**

| What you see | Try this |
| :-- | :-- |
| It acts before you finish | Set **Pause before acting** to **Patient** in the voice settings |
| It won't click in a window | Restore the window if it is minimized, and check it isn't running as administrator |
| Ctrl + Space does nothing | Another app is using it. Pick a new shortcut in Settings |
| Your local AI doesn't answer | Run **Check setup** in Settings |

## What's next

1. Run all 24 spoken jobs again and fix what still fails.
2. Send the AI only what changed on screen, to make it faster and cheaper.
3. Cut the time between steps.
4. Add longer jobs that use several apps.

## Credits

Parayu is my fork of [Jump Master](https://github.com/nadkilani/jump-master) by nadkilani, which is built on [Freefall](https://github.com/walidboulanouar/freefall). They made the app this starts from. Everything under "What I added" is mine.

[MIT license](LICENSE)

Made in Calicut by [Gautam Raj B R](https://github.com/gautamrajbr). Say hello at [gautamrajbr@gmail.com](mailto:gautamrajbr@gmail.com).
