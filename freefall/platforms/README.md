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
| `mac/` | macOS: `inputs` (Quartz events), `keys` (Windows key codes to Mac ones), `windows` (CGWindowList, Accessibility, NSScreen), `clipboard` (NSPasteboard), `speech` (`say`, shaped like SAPI), `keywatch` (listen-only event taps), `bluetooth` (`system_profiler`, IOBluetooth), `ax` (a window's controls, and the menu bar of the program in front), `textbox` (the focused text box, the words of a page), `finder` (a Finder window's folder, files and selection, without AppleScript), `mailbox` (a new message in Gmail on the web), `sysctl` (volume, microphone, sound devices, Wi-Fi, brightness). The folders are `~/Library/Application Support/Bubbl` and `~/Movies` for videos |
| `fake.py` | A pretend computer for tests: its own windows, pointer, clipboard and keyboard, and a list of every input event it was sent |
| `winapi.py` | Windows DLLs for code that has not moved here yet (see below) |
| `tether.py` | Runs a program for as long as another process lives: a test's lens on a Mac (Windows uses a job object) |

`BUBBL_PLATFORM` (`win`, `mac` or `fake`) chooses one; otherwise it follows the operating system.

The folder is `platforms`, not `platform`: `freefall/` is first on the import path, and a `platform` folder there would hide
Python's own `platform` module from every library that uses it (the Anthropic one does).

## The shared vocabulary

Windows are int handles (the HWND; on a Mac the CGWindowID), rectangles are `(left, top, right, bottom)` in raw pixels
(on a Mac in points, the space Quartz events, Accessibility, CGWindowList and Qt share), keys are Windows virtual-key codes
(`hands.VK`), input events are `("key", vk, scan, flags)`, `("mouse", flags, data)` and `("move", x, y)` with SendInput's
flag bits, and clipboard formats are Windows' numbers (`CF_TEXT` 13, `CF_DIB` 8, `CF_HDROP` 15 with a list of paths).
Bubbl's logic was written against these; the Mac platform translates:

- A shortcut goes with the Mac's own modifier: Ctrl+C is Cmd+C, Ctrl+Left and Ctrl+Backspace (a word) are Option+Left and
  Option+Delete, Ctrl+Home/End are Cmd+Up/Down, Ctrl+Tab stays Ctrl+Tab, Alt+Tab is Cmd+Tab, Alt+F4 is Cmd+W, the Windows
  key is Cmd, Alt otherwise is Option. Ctrl+click is Cmd+click. A modifier alone sends nothing.
- Reading keys is the other way round: the Mac's Control key is Ctrl (push to talk, the Ctrl taps), Option is Alt.
- Screens are NSScreen flipped to a top-left origin; a screen grab is scaled to one pixel per point.
- "Maximised" is filling the screen's work area (or full screen); restoring puts back the frame from before.
- Bluetooth: the class of device comes from `system_profiler`'s device type.

## Running Bubbl and the checks on a Mac

Double-click `freefall/Set up from source.command` once (it makes `.venv` with uv or python3.12 and installs
requirements.txt), then `freefall/Start Bubbl (dev).command` to start it for working on the code, or `freefall/Start Bubbl.command` for everyday use. Words after the start script's name go to
Bubbl, so in Terminal `./"Start Bubbl (dev).command" --text --no-llm` types commands instead of speaking.

```
cd freefall
.venv/bin/python tests/run_tests.py --unit       # 175 checks
.venv/bin/python tests/platform_check.py         # the layer itself
.venv/bin/python tests/mac_input_check.py        # the Mac's key and mouse translation, nothing pressed
.venv/bin/python tests/run_all.py                # everything that has no live part
.venv/bin/python tests/mac_reading_live.py       # live: reads two windows of its own (needs Accessibility)
.venv/bin/python tests/mac_finder_live.py        # live: a Finder window of its own, the menu bar, the window list
```

`run_tests.py`, `run_all.py`, `route_check.py` and `dryrun_leaks.py` use the fake platform by themselves when not on
Windows. Any other check run by hand on a Mac needs `BUBBL_PLATFORM=fake` in front of it.

On a Mac (2026-12-20, phase 2) everything in `run_all.py` passes, on the fake platform. `ctrl_taps_check` installs the
real Mac key watch when run by hand.

### What a Mac asks for

The app that runs Bubbl (Bubbl.app, or Terminal when run from source) needs, in System Settings > Privacy & Security:

| Permission | For | Without it |
|---|---|---|
| Accessibility | sending keys and clicks; reading windows' controls; moving, raising, minimising and closing windows; what is under the pointer | events are dropped silently; window calls do nothing; windows read as empty |
| Screen Recording | other apps' window titles in the window list; screen grabs | titles come from Accessibility instead; grabs show only the desktop |
| Input Monitoring | the Ctrl taps and Ctrl+scroll (listen-only event taps) | `Hook.ok` is False: the taps do nothing |
| Bluetooth | connecting and disconnecting (IOBluetooth) | macOS ends a process that touches IOBluetooth without declaring it in its Info.plist, so it runs in a child process: run from source it is refused, Bubbl says so and opens Bluetooth settings. Bubbl.app declares `NSBluetoothAlwaysUsageDescription` and runs that child as `Bubbl --bluetooth` |

Asking a program about its windows can take a long time when it is busy, so `windows.top(minimised=True)` asks each one once,
waits 0.4 seconds, and leaves one that did not answer alone for 20.

Two things found on macOS 15: events from a private event source are dropped at the HID tap but arrive at the session tap
(inputs.py posts there), and CGWindowListCopyWindowInfo will not return a minimised window on its own, only in the whole
list (windows.py looks there).

## Phase 1 (done)

- `base.py`, `win/`, `fake.py`, and the `mac/` stub.
- Moved behind the platform: `hands.py` (keyboard, mouse, clipboard), `screen.py` (windows, screens, reading a window),
  the settings folder (every `%APPDATA%\Bubbl` path), the personal folders (`findfiles.home_folder`), secrets (four
  copies of the DPAPI code became `P.protect_secret` / `P.unprotect_secret`), spoken replies' voice (`P.speech_voice`),
  push to talk's key state, `mag/base.py`'s key state, pointer, DPI and secrets, the lens's live glass, and `sysctl.py`.
- Every module imports on a Mac, and the unit tests, phrase files and practice-mode leak check run there on the fake platform.
- Found on the way: `brepbuild.mjs` exited before its answer had been written to the pipe, which cut the BREPcode
  catalogue short on a Mac (Windows writes to pipes at once, so it never showed there).

## Phase 2 (done)

- The rest of the pieces behind the platform, Windows code moved unchanged: screens (`monitors`, `monitor_rect`,
  `frame_margins`), `screen_grab` (every `ImageGrab.grab`), `element_at` ("point at this"), `idle_seconds`, `beep`,
  `play_sound`, `claim_single` (one listener at a time), `watch_keys` and `watch_wheel` (the Ctrl taps, Ctrl+scroll),
  Bluetooth (`bluetooth_devices`, `bluetooth_switch`, `open_settings`), `start_detached` (the lens), `restore_cursors`,
  `vk_from_native` (Settings' key picker).
- The Mac platform for: keyboard and mouse, the clipboard, windows and screens (snapping, layouts, fill, minimise,
  activate, close), screen grabs, the system voice, startup and timer sounds, the one-listener lock, the Ctrl taps and
  Ctrl+scroll, Bluetooth headphones.
- Tried live on a Mac (2026-12-20), on a window of the test's own: moving, every spot, fill and restore, minimise,
  activate, close; typing, shortcuts, pasting, undo; the clipboard's text, pictures and files; the Ctrl taps (a tap from
  the hardware source pauses, Bubbl's own taps are ignored); the voice (to a file); grabs; the paired-device list.
  Not tried: connecting real headphones.

## Phase 3 (in progress)

- Reading windows (`platforms/mac/ax.py`): `controls`, `focus_box`, `focused_text`. The window's Accessibility tree is
  walked, one AXUIElementCopyMultipleAttributeValues per element; a subtree wholly outside the window or its scroll area
  is not entered, so a long list costs only its rows on screen (a window reads in well under 0.2 s). Roles get the
  Windows names (button, edit, link, listitem, tab...). Password fields are never read: AXSecureTextField, and a value
  made only of dots (Qt does not mark its password boxes).
- Chrome and Electron apps keep their pages out of Accessibility until asked: AXManualAccessibility (Electron) and, for
  the browsers, AXEnhancedUserInterface (what VoiceOver sets) are set once per app; moving a window turns the second off
  for the move, as Rectangle does, since some apps fight a move while it is on.
- The lens's one-copy guard is a file lock off Windows: Qt's shared memory outlives a stopped lens on a Mac, and the next
  lens quit thinking one was still running.
- `Set up from source.command` and `Start Bubbl (dev).command`.
- Tried live (2026-12-21): `tests/mac_reading_live.py`; Bubbl itself (`--once`, local matching) clicked a button, a
  check box, a tab and a text box and typed into it, in a window of the test's own, with the lens up and gone after;
  reading System Settings, Notes, Terminal, Chrome and Electron windows (counts and timings only).
- Permissions (`platforms/mac/permissions.py`, `mag/permissions.py`): `P.permissions()` lists Microphone,
  Accessibility, Screen Recording and Input Monitoring, whether each is allowed, and the app macOS gives them to (Bubbl
  from source runs inside Terminal, the Claude app...). At start a missing one prints what to switch on and shows a card
  with a button for each; Settings > Permissions opens it again. Windows lists none.
- `os.startfile` on a Mac (`platforms/mac/opener.py`): `open` for files, folders, web addresses and apps by name; a few
  Windows names mapped (Notepad is TextEdit); Windows-only addresses raise OSError. "Open X" looks in the Applications
  folders (`appfind.app_ids`).
- Setup: the time to answer starts once Bubbl has said the question (`steer/speech.py` `finish_speaking`).
- Screen recordings (`screenrec.py`, `platforms/mac/recorder.py`, `P.record_screen` / `stop_recording`): "record my
  screen" starts one at once, "stop recording" saves it to Movies. The screen only (no camera, no sound), one at a time,
  ended and saved after an hour if nobody stops it. On a Mac it is `screencapture -v` in its own session, so it outlives a
  dev-mode reload. Found on macOS 26: only SIGINT saves the movie (SIGTERM or a kill leaves no file); with `-V` (its own
  time limit) SIGINT is ignored, so the hour is a separate timer process; Bubbl's own screen pictures work while it
  records. Windows has no recorder Bubbl can start without the person picking an area (Snipping Tool's launch protocol
  always asks), so there Bubbl records the main screen itself: 8 pictures a second into an MP4 with OpenCV, and only
  without OpenCV opens Snipping Tool's recorder. `voice.STOP` lets "stop recording" through. Tried live:
  `tests/mac_screenrec_live.py`; `tests/screenrec_check.py` runs everywhere on the pretend computer.
- The desktop (`tidy.py`, `platforms/mac/desktop.py`): `P.move_item` (renamex_np with RENAME_EXCL: never over another
  file), `P.window_app` and `P.can_minimise`. Written without a Mac: `tests/mac_tidy_live.py` tries the real ones, on a
  throwaway folder. For showing the work: `P.desktop_icons` (Finder's desktop through Accessibility), `P.wallpaper` (the
  desktop picture's own window, by screencapture) and `P.file_picture` (qlmanage). `python tidy.py --icons` tries those.
- Still Windows-only: the places that talk to UI Automation directly (below), OCR, the lens's tray and hotkeys.

## What still calls Windows directly

Each of these loads on a Mac but its Windows calls raise when used there (through `platforms.winapi`, or because the
import of a Windows-only package sits inside the function). `grep -rn "windll\|comtypes\|winreg\|winrt\|win32\|powershell\|startfile\|screen._client\|platforms.winapi" --include=*.py` lists them.

| Where | What it does with Windows | Mac will use |
|---|---|---|
| `steer/windows.py`, `freefall.py`, `everyday.py`, `extras.py` | Brightness (PowerShell/WMI), Explorer folders and the Recycle Bin, Windows Sticky Notes, Visio, the Start menu | `brightness`/IOKit, Finder (AppleScript) |
| `platforms/win/sysctl.py` | Volume and devices (Core Audio), radios | CoreAudio, `networksetup` |
| `edits.py`, `mailfields.py`, `seek.py`, `keyspeak.py`, `textmove.py`, `source.py`, `steer/models.py`, `steer/mail.py` | UI Automation directly (`screen._client()`): text ranges, focused element, fields by name | AXUIElement (AXSelectedTextRange, AXFocusedUIElement) |
| `mag/shelves.py`, `mag/base.py` (`force_foreground`, the blank cursor) | Global hotkey, giving focus back, hiding the system cursor | Carbon hotkeys or a CGEventTap, NSRunningApplication, NSCursor |
| `ocr.py` | Windows.Media.Ocr (winrt) | Vision framework (VNRecognizeTextRequest) |
| `apps.py`, `appfind.py`, `knowme.py`, `findfiles.py`, `usage.py` | Start menu shortcuts, the registry, Recent files, the search index, the clipboard watcher | `/Applications` + LaunchServices, Spotlight (`mdfind`), NSPasteboard change count |
| `eyes.py`, `clips.py`, `zoomer.py` | Window lookups, the copy watcher, starting the lens detached | as above; `subprocess` with `start_new_session` |
| `magnifier.py`, `mag/menu.py`, `mag/panels.py` | Tray and window flags tuned for Windows | Qt does most of it; menu bar item instead of the tray |
