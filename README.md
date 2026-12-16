<p align="center"><img src="freefall/bubble.png" width="120" alt="FreeFall bubble"></p>

# FreeFall

**Talk to your PC and watch it work.** FreeFall is a free, open-source voice steerer for Windows.
Say what you want, and a little oil bubble floats over to the right button, opens into a
magnifying lens so you can see exactly what it is about to do, and clicks.

> "Hey FreeFall, click Save As."

> [!WARNING]
> **FreeFall is in active development. Use it with caution, and with someone on hand to guide you if you are new to it.**
>
> - It moves your real mouse and types on your real keyboard. It can mishear you, pick the wrong button, or act in the wrong window.
> - It asks before anything it recognises as risky (send, delete, buy, print), but that check is not perfect. Do not rely on it as your only safeguard.
> - Try it first on things that do not matter: a blank document, a test folder. Keep important work saved and backed up.
> - Stay with it while it works. Moving the mouse or saying "stop" cancels what it is doing, and a triple-click on the bubble pauses it completely.
> - If you connect an AI model, some of what is on your screen is sent to that provider. Read [Privacy](#privacy) before you do.
> - It is not a certified assistive product and is not a replacement for one. If you depend on assistive technology, set it up and test it with someone who can help before you count on it.
> - It comes with no warranty (see the [license](#license)). Things will change and break between versions. Please [report what goes wrong](../../issues/new).

![Six real screenshots of FreeFall at work: the lens before a click, dictation, asking before Delete, mapping an app, tutor steps, and a fold-out coat hook in BREPcode. The bubble in the corner says what it is doing in each.](docs/overview.png)

<details>
<summary><b>See each screenshot full size</b></summary>

| | |
|---|---|
| ![The lens zooming in on Save As before clicking it](docs/shot-click.png) | ![Dictating into a text box, with the words in the bubble](docs/shot-dictate.png) |
| ![The lens on Delete while the bubble asks for a yes](docs/shot-ask.png) | ![An app being mapped tab by tab](docs/shot-map.png) |
| ![Numbered tutor steps beside two buttons](docs/shot-tutor.png) | ![BREPcode showing a fold-out coat hook built from code](docs/shot-brepcode.png) |
| ![The drawing bubble with simple shapes](docs/feature-draw.png) | ![An explainer diagram](docs/feature-diagram.png) |

</details>

**New in this version**

- **Tutor mode.** "Show me how to export" lights up each step and does it for you. Add "don't click" and it only shows you.
- **Windows.** "Drag this window to the left half", "move PowerPoint to the top right".
- **Folders and files.** "Open the talks folder", "go into BREP and SDF", "open the budget spreadsheet".
- **About 240 apps by name**, presentations ("start the slide show", "next slide"), a drawing bubble, and pop-ups closed for you.
- **"How do I get an API key?"** opens the page and walks you through it. It never types or reads your key.
- **Long replies scroll** inside the bubble, and several lines go into a chat as one message.

Status: early, and still changing week to week. It works, it is tested, and it will have rough edges. Read the warning at the top before you rely on it.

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
| **highlight** Save / **where is** Export / **show me** Save **and** Export | Dims the screen and lights those up, each with a bubble beside it. Nothing is clicked |
| **show me how to** export this | A numbered walk-through: each step lit up with a few words (needs a model) |
| **draw a diagram of** how this works | An explainer diagram on screen: boxes and arrows (needs a model) |
| **clear the highlight** / **close the diagram** | Puts the screen back |
| **are you connected** / **test the connection** | Checks the AI model is really reachable and says which one |
| **cast my screen** / **press Windows K** | Opens Cast to connect a wireless display |
| **move this to the other screen** / **extend my display** | Sends the window to your other monitor, or opens the projection choices |
| **drag** the file **to** the folder | Press on one thing, release on another |
| **press** down **five times** | Repeats a key |
| **fast mode** / **slow mode** | Barely pauses before clicking, or goes back to showing you each one first |
| **read that back** | Reads out what is in the box you are typing in |
| **remember that** my email is Gmail in Chrome | Keeps a note it uses on later jobs |
| **stop** | Cancels whatever it is doing |
| **improve yourself** so that... / **I wish you could**... / **feedback:** ... | Changes its own code, or saves your request as a prompt and walks you through getting the source (see below) |
| **get the source** / **work on my feedback** | The walk-through for running from source, and picking up a request you saved |
| FreeFall **settings** / FreeFall **FAQ** | Opens the bubble menu |

Both **Hey FreeFall** and **OK FreeFall** wake it. Once you have said either, the name alone is enough for the
rest of the session: "FreeFall, scroll down".

It listens the way a person does:

- **It waits for you to finish.** A pause of about a second ends a command, and a sentence that trails
  off ("type hello into...") is held until you complete it.
- **It keeps listening while it works.** Say "and then click Export" while it is busy and that runs next.
  "Stop" still cancels.
- **Follow-ups need no wake phrase.** For a minute after the wake phrase or a command the bubble stays lavender
  and takes the next request directly. Ordinary conversation in the room is ignored. To change the minute, set
  `open_for` (seconds) in `%APPDATA%\FreeFall\settings.json`.
- **It keeps listening.** If the microphone goes away (a headset switched off, the PC waking from sleep), the
  bubble says so and FreeFall keeps trying until it can hear again.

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

What the bubble is telling you:

- **A light fizz** of small bubbles rising through it: it hears a sound.
- **Dark glass with a waveform** that follows your voice: it has picked up speech.
- **It clouds over milky, goes dark and shows an icon:** what your request is about, from a hundred everyday topics
  (mail, music, print, search and so on).
- **Orange for a moment:** an AI model has just connected. Orange and moving: the model is thinking.
- **Drag it** anywhere; it stretches like goo and wobbles to rest. **Right-click it** for quick changes: colour, fast
  mode, rest in the taskbar, spoken replies, token use. **Double-click** for the full menu.

**Dictation.** Say "type this into Claude" (or any app with a message box) and just talk. The bubble shows your words
as you say them, then carries each phrase over to the box and leaves it there, for as long as you keep going. Say
"send it", on its own or as the last sentence of what you dictate, and it sends. "Scratch that" takes the last phrase
out, "fix that" has the model correct mishearings, "done" leaves it unsent.

**Sending.** In a chat or prompt box, dictation sends by itself a few seconds after you finish a sentence; the bubble
warns you first, and "wait" holds it. In mail, or anywhere to do with buying, it never sends by itself and always
asks for a spoken yes, even when you say "send it".

**Mute.** Double-click the bubble, or say "mute". It shows a crossed-out microphone and hears nothing except
"Hey FreeFall, unmute". Double-click again to bring it back. The menu is on the right-click.

**Pause.** Triple-click the bubble for a full stop: whatever it was doing is cancelled, the microphone is closed, and
nothing wakes it until you triple-click (or double-click) it again.

**It shows it is hearing you.** Your words appear in the bubble while you are still speaking. After a request the
conversation stays open for a minute, so follow-ups need no wake phrase; say "that's all" to close it. Both
the stay-open behaviour and the fast lane below can be switched off from the right-click menu.

**A one-minute setup, by voice.** On first run (or any time: say "run setup") FreeFall listens to the room, then to
you, and sets how loud a sound has to be to count as speech. It hears how long you pause mid-sentence and waits a
little longer than that before acting. It learns how your app names come out of the recogniser, which apps "my email"
and "my browser" mean, and which apps you use most, so an unclear word like "cloud" is taken to mean Claude.

**Three speech models, all on your PC.** A tiny one shows your words as you say them, the main one handles commands,
and a larger one listens again when the exact words matter: dictated text, and anything about to go to an AI.

**Local first.** Everyday requests never reach an AI: clicking and typing, window moves, opening apps, dictation, and
about fifty things that are really just a key ("go back", "new tab", "copy that", "volume up", "show the desktop").
Politeness is stripped ("can you ... for me please") and app names are matched by sound, so "cloud" still finds
Claude. Only what is left goes to the model, and when it was heard without the wake phrase the model may decide
it was not a request and stay silent.

**Map an app.** Say "map this app" and FreeFall clicks through its tiles and tabs, saves a picture of each screen,
and writes `map.md` listing the tiles, the tabs and every table's columns in order, in Pictures\FreeFall\maps. It
uses no AI, sends nothing anywhere, types nothing, and never clicks a button that sounds like an action.

**Fast lane.** With a Claude key, short plain requests go to the fastest model and longer ones to the model you
chose. Each step after the first sends only what changed on screen, and the rest is cached.

**Any provider's key.** Paste a key into the menu and FreeFall recognises whose it is: Claude (recommended, and the
only one it is tested on), OpenAI, OpenRouter, Google Gemini, Groq or xAI. Other providers also need a model name;
a model on your own PC needs only its address. FreeFall checks the connection and says if anything is wrong.

**Token use.** Ask "token usage" or "how much have I spent", or turn on "Show token use after each answer" in the
right-click menu. Costs are estimates from list prices. Simple commands use no tokens at all.

The topic icons are Material Symbols by Google, under the Apache License 2.0 (`freefall/icons/LICENSE.txt`).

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
is a Model Context Protocol server with tools for seeing (`read_screen`, `read_page`), acting (`click`, `special_click` for right and
double clicks, `drag`, `type_text`, `press_keys`, `scroll`) and showing (`highlight`, `clear_highlight`,
`show_diagram`). Every action still shows in the lens, the mouse still cancels it, and
risky clicks are refused because nobody is there to say yes.

There is also a tiny local protocol for driving just the lens and bubble from your own programs.
See [freefall/README.md](freefall/README.md).

## Improve it by talking to it

Say what you want changed, the way you would say it to a person:

> "Hey FreeFall, I wish you could count the words on this page."

> "Hey FreeFall, feedback: you clicked the wrong Save button."

FreeFall writes that out as a prompt for a coding agent: your words, the app that was in front, and what it
did with the last few things you said, so "that was wrong, fix it" arrives with what "that" was.

- **Running from source with a coding agent connected** (Claude Code by default): the prompt goes straight to
  the agent, and the change is made, checked and offered to you, as described below.
- **Running the installed app, or with no coding agent:** nothing can be edited yet, so the prompt is saved in
  `%APPDATA%\FreeFall\feedback` and copied to your clipboard, ready to paste into a coding agent or a
  [GitHub issue](../../issues/new). FreeFall then offers to walk you through what is missing, one step at a
  time, opening each page for you and waiting for "next": the source code, Python 3.12, a coding agent, and
  `Set up from source.bat`, which gets everything ready and starts the source version. Say **"get the source"**
  to start that walk-through any time. When the source version starts it reminds you of what you saved;
  say **"work on my feedback"**.

Run FreeFall from source and it can change its own code. You need three things:

1. **The source, not the installer.** Download or clone this repository and double-click
   `freefall\Set up from source.bat` (or follow "Run from source" below).
   The installed app refuses to edit itself, because there is no source there to edit.
2. **A coding agent on your PC.** By default that is the `claude` command-line tool, signed in. To use a
   different one, set `self_edit_cmd` in `%APPDATA%\FreeFall\settings.json`.
3. **A microphone, or `--text` mode.** Then just ask:

> "Hey FreeFall, improve yourself so the bubble is a little bigger."

A coding agent (the `claude` command-line tool by default; set `self_edit_cmd` in the settings file to
use another) edits the files, and FreeFall checks the work before keeping anything:

1. Every source file is copied aside first.
2. The agent may not touch the tests or the self-improvement code itself.
3. Every changed file must still be valid, and the logic tests must pass.
4. It tells you what changed and waits for your **yes**. Anything else puts it all back.

**It remembers.** [freefall/HARNESS.md](freefall/HARNESS.md) is its memory of how it is built and what earlier
changes taught: the agent reads it before every change and adds a line when it learns something. A second,
personal memory in `%APPDATA%\FreeFall\memory.md` records every request and what came of it (kept, put back,
saved for later, undone), and its last lines go to the agent with each new request. That one never leaves your PC.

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

## Contributing

If you use FreeFall and make it better, please send the change back. Fixes, new local commands, app names it
should know, and reports of things it misheard all help the next person, and many of the people this is built
for cannot easily patch it themselves.

- Open an issue for a bug or an idea, with what you said and what it did.
- Open a pull request for a change. Run `python freefall/tests/run_tests.py --unit` first.
- A change FreeFall made to itself ("improve yourself so...") is a normal change: review it, then send it.
- Keep the things that keep people in charge: the pause before risky clicks, the mouse takeover, password privacy.

## License

GPL-3.0. FreeFall is built with PyQt6, which is GPL-licensed.

Made by [RandoTechNerd](https://github.com/RandoTechNerd).
