# platforms: Bubbl's one door to the operating system

Bubbl was written for Windows. This folder is where it asks the operating system for things, so the rest of it can run
on a Mac too. Everything else (which window a spoken name means, how fast to type, what to keep when a window has too many
controls, when to ask for a yes) stays where it was and is the same on every platform.

```python
from platforms import P

P.foreground_window()          # the window with the keyboard
P.send_input([("key", 0x11, 0, 0), ...])
P.data_root()                  # the folder Bubbl's own folder lives in
```

| File | What it is |
|---|---|
| `base.py` | Everything Bubbl asks of an operating system, with what each answer means. A method a platform has not filled in raises `NotImplementedError` naming itself |
| `win/` | Windows: `inputs` (SendInput), `windows` (user32), `uia` (UI Automation), `clipboard` (pywin32), `dpapi` (secrets), `glass` (the lens's live Magnification window), `sysctl` (volume, devices, radios) |
| `mac/` | macOS. Phase 1: a stub. Only the folders are real (`~/Library/Application Support/Bubbl`, `~/Movies` for videos); the docstring says what each piece will use |
| `fake.py` | A pretend computer for tests: its own windows, pointer, clipboard and keyboard, and a list of every input event it was sent |
| `winapi.py` | Windows DLLs for code that has not moved here yet (see below) |

`BUBBL_PLATFORM` (`win`, `mac` or `fake`) chooses one; otherwise it follows the operating system.

The folder is `platforms`, not `platform`: `freefall/` is first on the import path, and a `platform` folder there would hide
Python's own `platform` module from every library that uses it (the Anthropic one does).

## The shared vocabulary

Windows are int handles, rectangles are `(left, top, right, bottom)` in raw pixels, keys are Windows virtual-key codes
(`hands.VK`), input events are `("key", vk, scan, flags)`, `("mouse", flags, data)` and `("move", x, y)` with SendInput's
flag bits, and clipboard formats are Windows' numbers (`CF_TEXT` 13, `CF_DIB` 8, `CF_HDROP` 15 with a list of paths).
Bubbl's logic was written against these; the Mac platform translates (Ctrl shortcuts to Cmd where the Mac uses Cmd, VK
codes to Mac key codes, flipped screen coordinates).

## Running the checks on a Mac

```
cd freefall
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python PyQt6 numpy sounddevice anthropic pillow pypdf psutil python-docx tzdata
.venv/bin/python tests/run_tests.py --unit       # 175 checks
.venv/bin/python tests/platform_check.py         # the layer itself
.venv/bin/python tests/run_all.py                # everything that has no live part
```

`run_tests.py`, `run_all.py`, `route_check.py` and `dryrun_leaks.py` use the fake platform by themselves when not on
Windows. Any other check run by hand on a Mac needs `BUBBL_PLATFORM=fake` in front of it.

On a Mac (2026-12-20) everything in `run_all.py` passes except ten checks that drive code still Windows-only:
`auto_improve_check`, `bubble_media_check`, `headphones_check` (win32api), `awake_check`, `pause_voice_check`,
`ready_check`, `privacy_check` (`freefall.main()` imports winsound), `ctrl_taps_check`, `livefacts_check` (windll),
`images_check` (screen grab). In the phrase files, window snapping and layouts (`feature_checks`, `actions_checks`)
and pairing headphones (`headphone_checks`) fail the same way. Each one passing is a sign that piece is ported.

## Phase 1 (done)

- `base.py`, `win/`, `fake.py`, and the `mac/` stub.
- Moved behind the platform: `hands.py` (keyboard, mouse, clipboard), `screen.py` (windows, screens, reading a window),
  the settings folder (every `%APPDATA%\Bubbl` path), the personal folders (`findfiles.home_folder`), secrets (four
  copies of the DPAPI code became `P.protect_secret` / `P.unprotect_secret`), spoken replies' voice (`P.speech_voice`),
  push to talk's key state, `mag/base.py`'s key state, pointer, DPI and secrets, the lens's live glass, and `sysctl.py`.
- Every module imports on a Mac, and the unit tests, phrase files and practice-mode leak check run there on the fake platform.
- Found on the way: `brepbuild.mjs` exited before its answer had been written to the pipe, which cut the BREPcode
  catalogue short on a Mac (Windows writes to pipes at once, so it never showed there).

## What still calls Windows directly

Each of these loads on a Mac but its Windows calls raise when used there (through `platforms.winapi`, or because the
import of a Windows-only package sits inside the function). `grep -rn "windll\|comtypes\|winreg\|winrt\|win32\|powershell\|startfile\|screen._client\|platforms.winapi" --include=*.py` lists them.

| Where | What it does with Windows | Mac will use |
|---|---|---|
| `steer/windows.py`, `freefall.py`, `everyday.py`, `extras.py` | Window spots and snapping, brightness (PowerShell/WMI), Explorer folders, Visio, screenshots, the Start menu | AX window moves, `brightness`/IOKit, Finder (AppleScript), `screencapture` |
| `edits.py`, `mailfields.py`, `seek.py`, `keyspeak.py`, `textmove.py`, `source.py`, `steer/models.py`, `steer/mail.py` | UI Automation directly (`screen._client()`): text ranges, focused element, fields by name | AXUIElement (AXSelectedTextRange, AXFocusedUIElement) |
| `mag/ctrltap.py`, `voice.py` (`WheelWatch`) | Low-level keyboard and mouse hooks (Ctrl taps, Ctrl+scroll) | CGEventTap (needs Input Monitoring) |
| `mag/shelves.py`, `mag/base.py` (`force_foreground`, cursors) | Global hotkey, giving focus back, hiding the system cursor | Carbon hotkeys or a CGEventTap, NSRunningApplication, NSCursor |
| `ocr.py` | Windows.Media.Ocr (winrt) | Vision framework (VNRecognizeTextRequest) |
| `bluetooth.py`, `platforms/win/sysctl.py` | Bluetooth devices, Core Audio, radios | IOBluetooth, CoreAudio, `networksetup` |
| `apps.py`, `appfind.py`, `knowme.py`, `findfiles.py`, `usage.py` | Start menu shortcuts, the registry, Recent files, the search index, the clipboard watcher | `/Applications` + LaunchServices, Spotlight (`mdfind`), NSPasteboard change count |
| `eyes.py`, `clips.py`, `zoomer.py` | Window lookups, the copy watcher, starting the lens detached | as above; `subprocess` with `start_new_session` |
| `magnifier.py`, `mag/menu.py`, `mag/panels.py` | Tray and window flags tuned for Windows | Qt does most of it; menu bar item instead of the tray |
