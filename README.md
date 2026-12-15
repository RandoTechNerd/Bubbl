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
| **stop** | Cancels whatever it is doing |
| FreeFall **settings** / FreeFall **FAQ** | Opens the bubble menu |

Both **Hey FreeFall** and **OK FreeFall** wake it.

## The bubble

It rests as a small, nearly clear bubble. When it acts, a smaller bubble buds off, travels to the
target and opens into the lens, then comes home and rejoins.

![A small bubble budding off the main one](docs/budding.png)

It shows how things are going: clear when resting, lavender when it heard you, amber while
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

## Plug in any AI

FreeFall has three doors, so nothing ties it to one company.

**1. Claude (built in).** Pick Opus, Fable or Haiku in the bubble menu. With an Anthropic API key
(`ANTHROPIC_API_KEY`) it works step by step, re-reading the screen after every action. Without a
key it will use the `claude` command-line tool if you have it.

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
| Brain | `freefall/brain.py` | Instant local matching first, an AI model for the rest |
| Hands | `freefall/hands.py` | Mouse and keyboard |
| Face | `magnifier.py` | The lens, bubble, splash and menu (built on [OK Zoomer](https://github.com/RandoTechNerd/OK-Zoomer-Pointer)) |

Because it reads the screen as structure instead of pictures, a whole window takes about 30
milliseconds to understand, and "click Save" needs no AI at all.

## Known limits

- Windows 10 (2004 or newer) and Windows 11 only.
- Apps that draw their own interface (some games and 3D tools) expose few controls, so there is
  little for FreeFall to find. A vision fallback is on the list.
- Planning through a plugged-in model works from one snapshot of the screen. Only the built-in
  Claude path re-reads the screen between steps.
- The installer is not code-signed yet.

## License

GPL-3.0. FreeFall is built with PyQt6, which is GPL-licensed.

Made by [RandoTechNerd](https://github.com/RandoTechNerd).
