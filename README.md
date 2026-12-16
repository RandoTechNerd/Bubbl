<p align="center"><img src="freefall/bubble.png" width="120" alt="FreeFall bubble"></p>

# FreeFall

**Talk to your PC and watch it work.** FreeFall is a free, open-source voice steerer for Windows.
Say what you want, and a little oil bubble floats over to the right button, opens into a
magnifying lens so you can see exactly what it is about to do, and clicks.

> "Hey FreeFall, click Save As."

![FreeFall zooming in on a button before clicking it](docs/hero.png)

Status: early (0.1.0). It works, it is tested, and it will have rough edges.

## Install

1. Download **FreeFall-Setup.exe** from the [Releases](../../releases) page and run it.
2. Windows may say "Windows protected your PC" because the app is not code-signed yet.
   Choose **More info**, then **Run anyway**.
3. A drop hits your screen, and the bubble appears above the taskbar. Say **Hey FreeFall**.

No account is needed for everyday commands. Speech recognition runs on your own PC (no graphics
card required; the speech model, about 140 MB, downloads the first time).

## What you can say

| Say | What happens |
|---|---|
| Hey FreeFall, **click Save** | Finds the button by name and clicks it |
| **type** hello world | Types into whatever has the cursor |
| **press** control S | Any key or shortcut |
| **scroll down** | Scrolls the window under the pointer |
| save this **and then** open the settings | Longer requests go to an AI model that plans the steps |
| **switch to** Chrome | Brings that app to the front |
| **type** see you at five **into** Slack | Goes to that app, finds its message box and types |
| **in** Notepad, **click** File | Runs the command in the app you name |
| **what chats are in** Claude? | Reads the window and answers out loud |
| **ask** Claude **to** summarise this page | Types the request into that app, then asks before sending |
| open my email, read the latest from Sam **and draft a reply** | A bigger job: it works step by step and stops before sending |
| minimize Chrome **and** search for bubble tea | Several plain instructions in one breath, done in order |
| **make the bubble** dark / pink / clear | Changes how the bubble looks |
| **open** YouTube Music / **go to** github.com / **open** Notepad | Opens a website, switches to an open app, or starts one |
| **bring** Chrome **here** | Pulls a window onto the screen you are looking at (minimised and off-screen windows come back too) |
| **take a screenshot** (of this window) | Saves it to Pictures\\FreeFall |
| **read the screen** | Reads the active window aloud, using OCR when the app exposes no text |
| **read this page** / **article** / **PDF** / **document** | Reads the whole thing from the source, not just the part on screen |
| **double click** / **right click** Notes | The other kinds of click |
| **drag** the file **to** the folder | Press on one thing, release on another |
| **press** down **five times** | Repeats a key |
| **fast mode** / **slow mode** | Barely pauses before clicking, or goes back to showing you each one first |
| **read that back** | Reads out what is in the box you are typing in |
| **remember that** my email is Gmail in Chrome | Keeps a note it uses on later jobs |
| **stop** | Cancels whatever it is doing |
| **improve yourself** so that... | Changes its own code (source version only, see below) |
| FreeFall **settings** / FreeFall **FAQ** | Opens the bubble menu |

Both **Hey FreeFall** and **OK FreeFall** wake it.

It listens the way a person does:

- **It waits for you to finish.** A pause of about a second ends a command, and a sentence that trails
  off ("type hello into...") is held until you complete it.
- **It keeps listening while it works.** Say "and then click Export" while it is busy and that runs next.
  "Stop" still cancels.
- **Follow-ups need no wake phrase.** For ten seconds after a command the bubble stays lavender and
  takes the next instruction directly. Ordinary conversation in the room is ignored.

## Bigger jobs

Ask for something with several parts and FreeFall works through it in turns: look at the screen, act,
look again. It can open apps, switch between them, wait for slow ones, read what is on the page and
write text for you.

- **It stops at the moments that matter.** Before anything that sends, posts, prints, pays, deletes or
  starts a machine, it says what is about to happen and waits for your yes.
- **Drafts stay drafts.** Asked to write a reply, it types it and tells you it is ready to review.
- **It reads apps that don't describe themselves.** Where a program exposes no text (3D tools, slicers,
  canvases), it falls back to the OCR built into Windows and can click what it reads.
- **It reads the source, not the screen, when it can.** A browser tab hands over its address and every word on the
  page in about 50 milliseconds, including what is scrolled out of view. A PDF, Word document or text file is
  traced back to the file on disk and read from there. So "what does this article say about pricing" or
  "summarise this PDF" takes one look instead of scrolling a screenful at a time.
- **It checks its typing.** After typing it reads the box back, repairs a dropped first letter, and tells you
  if the text still isn't right.
- **You can teach it your setup.** "Remember that the print button in my slicer is called Print plate."

How well a long job goes depends on the app and on the model you connect. Simple, well-labelled apps
work best; expect to guide it through unusual ones.

## The bubble

It rests as a small, nearly clear bubble. When it acts, a smaller bubble buds off, travels to the
target and opens into the lens, then comes home and rejoins.

![A small bubble budding off the main one](docs/budding.png)

While you are talking, rings pulse out from it so you can see it is taking you in. It shows how things are going: clear when resting, lavender when it heard you, amber while
working, a green hop when it worked, a red shake when it did not.

![The bubble in its different moods](docs/moods.png)

Drag it anywhere. Double-click it for the menu, which is a bubble too.

![The settings and FAQ menu](docs/menu.png)

It can also rest in the taskbar: the tray icon wobbles while it waits and the bubble pops out
when you call it. And when FreeFall starts, a drop hits the screen:

![The opening splash](docs/splash-wake.png)

## You stay in charge

- **Move the mouse and it backs off.** It lets go, floats home and says something like "Do your thang."
- **Risky clicks wait for a yes.** Send, delete, submit, buy, publish and similar are never clicked on its own say-so.
- **Password fields are invisible to it.** They are never read, sent anywhere or typed into.
- **Hold your zoom key** (Alt by default) and the lens is yours again.
- Text on the screen is treated as information, never as an instruction.

![FreeFall backing off](docs/takeover.png)

## Privacy

- Your voice is transcribed on your PC. No audio is saved or sent anywhere.
- No screenshots are sent anywhere. FreeFall reads the names of the buttons in the active window
  (the same information a screen reader uses).
- Simple commands never leave your PC at all. Only when a command needs planning does the list of
  button names go to the AI model you chose.
- When you ask about a page or document you have open, its text goes to that model too, along with the page's
  address with everything after the "?" removed. Reading the page or file itself happens on your PC and makes
  no network request. Password fields are never read.

## Plug in any AI

FreeFall has three doors, so nothing ties it to one company.

**1. Claude (built in).** Pick Opus, Fable or Haiku in the bubble menu, and paste an Anthropic API key
there (it is stored encrypted for your Windows account) or set `ANTHROPIC_API_KEY`. That is the fast
path. Without a key it uses the `claude` command-line tool if you have it, which works but takes
around 15 seconds a step.

**2. Any model that speaks the OpenAI chat format.** That covers OpenAI, Gemini's compatible
endpoint, OpenRouter, and local models through Ollama, LM Studio or llama.cpp:

```powershell
freefall.py --brain-url http://localhost:11434/v1 --brain-model llama3.1
```

For hosted services put the key in an environment variable and name it with `--brain-key-env`
(default `OPENAI_API_KEY`). The same three settings can live in the settings file as `brain_url`,
`brain_model` and `brain_key_env`.

**3. The other way round: let any AI agent use FreeFall as its hands.** `freefall/mcp_server.py`
is a Model Context Protocol server with five tools: `read_screen`, `click`, `type_text`,
`press_keys` and `scroll`. Every action still shows in the lens, the mouse still cancels it, and
risky clicks are refused because nobody is there to say yes.

There is also a tiny local protocol for driving just the lens and bubble from your own programs.
See [freefall/README.md](freefall/README.md).

## Improve it by talking to it

Run FreeFall from source and it can change its own code:

> "Hey FreeFall, improve yourself so the bubble is a little bigger."

A coding agent (the `claude` command-line tool by default; set `self_edit_cmd` in the settings file to
use another) edits the files, and FreeFall checks the work before keeping anything:

1. Every source file is copied aside first.
2. The agent may not touch the tests or the self-improvement code itself.
3. Every changed file must still be valid, and the logic tests must pass.
4. It tells you what changed and waits for your **yes**. Anything else puts it all back.

Then it restarts with the change. **"Undo your last change"** restores the previous copy. Whatever
you ask, it will not weaken the things that keep you in charge (the risky-click pause, password
privacy, the mouse takeover). A log of every change is kept in `%APPDATA%\FreeFall\self_edits.log`.

## Working on FreeFall

`Start FreeFall (dev).bat` (or `freefall.py --dev`) runs it from source in a mode made for improving it:

- **It reloads itself** a moment after any source file changes. A change that doesn't compile is refused, and
  it stays on the old code and says so.
- **Every request is recorded** in `freefall/sessions/<date>/`: a picture of the screen before and after,
  what it heard, what it did and how long it took, plus a **filmstrip**: twelve timestamped frames of the
  request in one picture. `log.md` is the readable version. Say "show me the log" to open the folder.
- **Everything the microphone picks up is logged** in `heard.jsonl`, word by word with timings and how sure
  the recogniser was, whether or not it was a command. In dev mode the sound clip of each utterance is kept
  too (the newest 250), so a mishearing can be studied.

The recordings stay on your PC and are never committed. `--record` turns on just the recording.

## Run from source

```powershell
cd freefall
py -3.12 -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python freefall.py          # voice
.venv\Scripts\python freefall.py --text   # type commands instead
```

## Tests

```powershell
.venv\Scripts\python tests\run_tests.py --unit   # logic only, safe anywhere
.venv\Scripts\python tests\run_tests.py          # also drives the real app against a test window
```

`tests\voice_loop_check.py` plays a scripted conversation through the listening loop with no microphone.

The full run starts the lens and a small test window, then clicks, types, grabs the mouse back,
opens the menu and checks the animation frame rate. Keep your hands off the mouse for a minute.

## Build the installer

```powershell
.venv\Scripts\pip install pyinstaller pillow
.\build.ps1        # needs NSIS (makensis)
```

## How it works

| Part | File | Job |
|---|---|---|
| Ears | `freefall/voice.py` | Microphone, wake phrase, local Whisper speech recognition |
| Eyes | `freefall/screen.py` | Reads the active window through Windows UI Automation |
| Source | `freefall/source.py` | The page or file behind a window, read directly: browser tabs, PDFs, Word and text files |
| Brain | `freefall/brain.py` | Instant local matching first, an AI model for the rest |
| Hands | `freefall/hands.py` | Mouse and keyboard |
| Face | `magnifier.py` | The lens, bubble, splash and menu (built on [OK Zoomer](https://github.com/RandoTechNerd/OK-Zoomer-Pointer)) |

Because it reads the screen as structure instead of pictures, a whole window takes about 30
milliseconds to understand, and "click Save" needs no AI at all.

## Known limits

- Windows 10 (2004 or newer) and Windows 11 only.
- Apps that draw their own interface (some games and 3D tools) expose few controls, so there is
  little for FreeFall to find. A vision fallback is on the list.
- Long jobs across several apps are new. They work on well-labelled apps and need patience elsewhere.
- The installer is not code-signed yet.

## License

GPL-3.0. FreeFall is built with PyQt6, which is GPL-licensed.

Made by [RandoTechNerd](https://github.com/RandoTechNerd).
