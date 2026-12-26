<p align="center"><img src="docs/bubbl-logo-oil.png" width="300" alt="Bubbl"></p>
<p align="center"><a href="https://bubbl.my"><b>bubbl.my</b></a> &nbsp;·&nbsp; <a href="../../releases/latest">Download</a> &nbsp;·&nbsp; <a href="#what-you-can-say">What to say</a> &nbsp;·&nbsp; <a href="#privacy">Privacy</a></p>

# Bubbl

> **Bubbl was called FreeFall until December 2026.** It was renamed so it isn't confused with an unrelated macOS project of the same name. Saying "Hey FreeFall" still works for now, and your settings move across on first start.

**Talk to your PC and watch it work.** Bubbl is a free, open-source voice steerer for Windows, and in beta for the Mac.
Say what you want, and a little oil bubble floats over to the right button, opens into a
magnifying lens so you can see exactly what it is about to do, and clicks.

> "Hey Bubbl, click Save As."

> [!WARNING]
> **Bubbl is in active development. Use it with caution, and with someone on hand to guide you if you are new to it.**
>
> - It moves your real mouse and types on your real keyboard. It can mishear you, pick the wrong button, or act in the wrong window.
> - It asks before anything it recognises as risky (send, delete, buy, print), but that check is not perfect. Do not rely on it as your only safeguard.
> - Try it first on things that do not matter: a blank document, a test folder. Keep important work saved and backed up.
> - Stay with it while it works. Moving the mouse or saying "stop" cancels what it is doing, and a triple-click on the bubble pauses it completely.
> - If you connect an AI model, some of what is on your screen is sent to that provider. Read [Privacy](#privacy) before you do.
> - It is not a certified assistive product and is not a replacement for one. If you depend on assistive technology, set it up and test it with someone who can help before you count on it.
> - It comes with no warranty (see the [license](#license)). Things will change and break between versions. Please [report what goes wrong](../../issues/new).

![Six real screenshots of Bubbl at work: the lens before a click, dictation, asking before Delete, mapping an app, tutor steps, and a fold-out coat hook in BREPcode. The bubble in the corner says what it is doing in each.](docs/overview.png)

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

- **Awake after its name.** Say "Hey Bubbl" once, then keep going without it for a few minutes; a ring on the bubble shows the time left.
- **Hears normal speech**, with a microphone picker, a live level meter and a "Test my mic" button.
- **Browser tabs, coin flips, and undo pause or mute by voice**, all without AI. Room audio stays on your PC for an hour, then it is deleted.
- **Tutor mode.** "Show me how to export" lights up each step and does it for you. Add "don't click" and it only shows you.
- **Windows.** "Drag this window to the left half", "move PowerPoint to the top right".
- **Folders and files.** "Open the talks folder", "go into BREP and SDF", "open the budget spreadsheet".
- **About 240 apps by name**, presentations ("start the slide show", "next slide"), a drawing bubble, and pop-ups closed for you.
- **"How do I get an API key?"** opens the page and walks you through it. It never types or reads your key.
- **Long replies scroll** inside the bubble, and several lines go into a chat as one message.

Status: early, and still changing week to week. It works, it is tested, and it will have rough edges. Read the warning at the top before you rely on it.

## Install

**On Windows**

1. Download **Bubbl-Setup.exe** (FreeFall-Setup.exe in older releases) from the [Releases](../../releases) page, or from [bubbl.my](https://bubbl.my), and run it.
2. Windows may say "Windows protected your PC" because the app is not code-signed yet.
   Choose **More info**, then **Run anyway**.
3. A drop hits your screen, and the bubble appears above the taskbar. Say **Hey Bubbl**.

**The Windows beta**, to try what is coming next beside the Bubbl you have

1. Download **Bubbl-beta-Setup.exe** from the [Windows beta release](../../releases/tag/v0.4.3-windows-beta) and run it. It installs as its own app,
   **Bubbl beta**, with its own settings, so it starts with the setup chat. Keys you saved in Bubbl are not copied across.
2. Only one can listen at a time. If your other Bubbl is running, the beta asks you to quit it first: right-click its bubble and choose **Quit**.
3. To go back, quit Bubbl beta and open Bubbl. To remove the beta, use Settings > Apps > Installed apps > **Bubbl beta**.

**On a Mac** (Apple silicon, macOS 15 or newer)

1. Download **Bubbl-beta.dmg** from the [Mac beta release](../../releases/tag/v0.4.3-mac-beta), open it, and drag Bubbl beta into Applications.
2. Open Bubbl beta from Applications. The app is not notarized by Apple yet, so the first time macOS says it could not check it: choose **Done**,
   then in System Settings > Privacy & Security, scroll down and choose **Open Anyway**.
3. The first page lists the four switches macOS wants: Microphone, Accessibility, Screen Recording and Input Monitoring. Press **Start**,
   turn on **Bubbl beta** in each page that opens, then press **Reopen Bubbl**. Say **Hey Bubbl**. To see the page again, say "show permissions" or
   pick **Mac permissions** from the menu bar icon or the bubble's own menu.

Bubbl lives in the menu bar and as the bubble, with no Dock icon. After installing a newer version, macOS may ask for these again. If a switch is
already on but Bubbl still can't do it, turn it off and on again; if that is not enough, remove Bubbl from that list with the minus button and add it back.

No account is needed for everyday commands. Speech recognition runs on your own PC (no graphics
card required; the speech model, about 140 MB, downloads the first time).

## On a Mac, from source

The Mac version is a beta. This is the way to run it from source, instead of the app above. So far it has run on
one Mac mini with Apple silicon, so please [report what goes wrong](../../issues/new).

1. Install Python 3.12 from [python.org](https://www.python.org/downloads/macos/).
2. Open Terminal and paste these lines. If the Mac offers to install developer tools, say yes, then paste them again.
   ```bash
   git clone -b mac https://github.com/RandoTechNerd/Bubbl.git
   cd Bubbl/freefall
   ./"Set up from source.command"
   ```
3. Bubbl opens a page with the four switches a Mac asks for: Microphone, Accessibility, Screen Recording and Input Monitoring.
   Press **Start** and turn on **Terminal** in each page that opens, because Bubbl runs inside it. Then quit Terminal.
4. Start Bubbl again: double-click **Start Bubbl.command** in the `freefall` folder. Say **Hey Bubbl**, or run it with
   `--text` to type instead.

**Not tried on a Mac yet:** scrolling with your eyes, the webcam effects and OBS. Screen recordings have no sound.

## What you can say

| Say | What happens |
|---|---|
| Hey Bubbl, **click Save** | Finds the button by name and clicks it |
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
| **open** https://github.com/RandoTechNerd/Bubbl | Opens a full web link exactly as you typed or said it, capital letters kept |
| **bring** Chrome **here** | Pulls a window onto the screen you are looking at (minimised and off-screen windows come back too) |
| **clean up my desktop and put everything into a folder** / **take it all back out** | Moves what is on the desktop into a folder there, one by one: a small bubble goes to each file, carries it over and sets it down. Puts it all back exactly as it was. Nothing is deleted or replaced. Moving the mouse or saying stop ends it |
| **minimize all my windows** one at a time / **bring my windows back** | Every window goes down by itself, then comes back in the same order (Windows does a plain "minimize everything" at once) |
| start recording, minimize all the windows, **bring everything out of the desktop cleanup folder, then put it back in** | All of it in order, recorded, with Bubbl itself made big for the video. Then: **do that again and record it** |
| **take a screenshot** (of this window) | Saves it to Pictures\\Bubbl |
| **read the screen** | Reads the active window aloud, using OCR when the app exposes no text |
| **read this page** / **article** / **PDF** / **document** | Reads the whole thing from the source, not just the part on screen |
| **double click** / **right click** Notes | The other kinds of click |
| **highlight** Save / **where is** Export / **show me** Save **and** Export | Dims the screen and lights those up, each with a bubble beside it. Nothing is clicked |
| **show me how to** export this | A numbered walk-through: each step lit up with a few words (needs a model) |
| **draw a diagram of** how this works | An explainer diagram on screen: boxes and arrows (needs a model) |
| **clear the highlight** / **close the diagram** | Puts the screen back |
| **are you connected** / **test the connection** | Checks the AI model is really reachable and says which one |
| **AI mode** / **basic mode** / **are you in AI mode?** | Switches mode, or says which one it's in. Also the first line of the right-click menu |
| **push to talk mode** / **switch to wake phrase** | How it listens, changed at once |
| **cast my screen** / **press Windows K** | Opens Cast to connect a wireless display |
| **move this to the other screen** / **extend my display** | Sends the window to your other monitor, or opens the projection choices |
| **drag** the file **to** the folder | Press on one thing, release on another |
| **press** down **five times** | Repeats a key |
| **fast mode** / **slow mode** | Barely pauses before clicking, or goes back to showing you each one first |
| **read that back** | Reads out what is in the box you are typing in |
| **remember that** my email is Gmail in Chrome | Keeps a note it uses on later jobs |
| **stop** | Cancels whatever it is doing |
| **improve yourself** so that... / **I wish you could**... / **feedback:** ... | Changes its own code, or saves your request as a prompt and walks you through getting the source (see below) |
| **use Codex to improve yourself** / **what do you use to improve yourself?** | Picks which AI makes those changes, or says which one it is (see below) |
| **how are you set up?** / **what do you keep about me?** / **what have you changed about yourself?** / **why did you do that?** | True answers about this copy of Bubbl, with no AI needed |
| **get the source** / **work on my feedback** | The walk-through for running from source, and picking up a request you saved |
| Bubbl **settings** / Bubbl **FAQ** | Opens the bubble menu |

**Hey Bubbl** wakes it (not "OK Bubbl", which is too close to how Google's assistant is woken). Once you have said it, the name alone is enough for the
rest of the session: "Bubbl, scroll down".

It listens the way a person does:

- **It waits for you to finish.** A pause of about a second ends a command, and a sentence that trails
  off ("type hello into...") is held until you complete it.
- **It keeps listening while it works.** Say "and then click Export" while it is busy and that runs next.
  "Stop" still cancels.
- **Follow-ups need no wake phrase.** For a minute after the wake phrase or a command the bubble stays lavender
  and takes the next request directly. Ordinary conversation in the room is ignored. To change the minute, set
  `open_for` (seconds) in `%APPDATA%\Bubbl\settings.json`.
- **It keeps listening.** If the microphone goes away (a headset switched off, the PC waking from sleep), the
  bubble says so and Bubbl keeps trying until it can hear again.

## New in 0.4

| Say | What happens |
|---|---|
| "make a sticky note that says call Dana", "note to self buy PETG" | A Bubbl sticky note on screen. Drag it, double-click to edit, X to throw it away. |
| "show my sticky notes", "hide my sticky notes", "read my sticky notes", "delete sticky note 2" | Pull them up, put them away, hear them, take one down. Plain "open Sticky Notes" is still the Windows app. |
| "take a screenshot", "open my screenshots folder" | Saved to the folder in Settings (Pictures\Bubbl\Screenshots unless changed) and copied to the clipboard. |
| "move this window to the top left corner", "put Chrome on the right third", "move it to the other monitor" | Halves, thirds, two thirds, quarters, centre, and screens. |
| "remember this spot as writing", "move it to writing", "save my layout as work", "restore my work layout" | Your own named places and whole-desk layouts. |
| "label the people on my webcam as Dana and Sam", "write check the fillet on the screen", "point to the export button and say this saves it", "explain this screen with labels", "clear the labels" | Notes, boxes and arrows drawn over the screen. Faces are found, never recognised: names go on left to right as you say them. |
| "make a Visio diagram of this page", "save that diagram as Visio" | A .vsdx (and a picture of it) in Documents\Bubbl\Diagrams, opened in Visio if it is installed. |
| "scroll slowly so I can read" | Measures the text on screen and moves it a little faster than reading speed (238 words a minute is the adult average); follows your eyes when eye scrolling is on. "faster", "slower", "stop". |
| "make me a phone stand", "show me the jet engine", "brepcode.com/m/hinged-coat-hook" | A BREPcode catalogue design or shared model, turning in a bubble. Then "make it rainbow glitter", "save it as an STL", "open it in BREPcode". |
| Drag the model, scroll or pinch, double-click; "turn it left", "show me the back", "spin it", "zoom in" | Turn it by hand or by voice. It stops turning by itself when you take hold, and stays how you leave it; a double-click sets it going again. Clicks beside the model still reach the app beneath, and the X puts it away. |
| "make it 20 percent wider", "set the wall to 3", "add a 6 mm hole through the front", "add a round base", "undo", "go back to the original" | Changes the model in the bubble, with no AI. "Add a handle", "round the edges" and the like are written by whichever AI is connected. A change that does not build leaves the model as it was, and "stop" ends a build. |
| "make it dark blue", "shinier", "add a hexagon hologram", "more glitter", "make it see through", "open the shine lab" | The Shine materials: metals, clear, silk, glitter, glow and six hologram patterns, by voice or on a panel of swatches and sliders beside the model. No AI. |
| "show me my models", "bring back the phone stand", "pull up the model from yesterday", "call it desk stand" | Every model Bubbl makes is kept on your computer with its changes and its look, so it can be pulled back up later. |
| "call yourself Gerald", "change your name to Jarvis", "what's your name", "change your name back to Bubbl" | A name of its own, no AI. It asks you to say Hey and the name three times, so it learns how you say it. Settings has the same box. "Hey Bubbl" always works too. |
| "cut all of this and paste it into Gmail", "copy everything into Word", "copy the second paragraph", "cut the last paragraph", "grab paragraph 3 and paste it into Claude", "paste it into Teams", "summarize this", "summarize this page and paste it into Gmail" | Words move between apps with no AI (summaries use your model). A copy always goes to My clips first. Cutting a paragraph works in Word and Notepad; elsewhere it is copied. Nothing is ever sent: it stops in the message box. |
| "clip this", "clip the screen", "show my clips", "paste clip 2", "paste the clip about invoices", "paste my last screenshot", "copy clip 3", "pin clip 2", "keep everything I copy" | **My clips**, Bubbl's own clipboard: a shelf of text, pictures and files kept apart from the Windows one. Click a clip to paste it where you were, drag it into any app, right-click to copy, pin or delete. Your Windows clipboard is put back after every borrow, and borrowed copies stay out of Win+V history. |

Settings also has a **Speed or accuracy** slider, five optional **voices** (natural voices fetched once; a tuned Windows voice
stands in until then) and **Bubble clicks** (what double, triple and middle clicks on the bubble do).

## New in 0.4.3

| Say or do | What happens |
|---|---|
| Hold **Ctrl** and talk, or say "Hey Bubbl" | **No name needed while you hold Ctrl.** This is now the normal way it listens; wake phrase only and push to talk only are still in Settings |
| "what's three plus three" (without the name) | **"Did you mean me? Say yes."** for everyday questions said without the name, instead of silence. Nothing is done without the yes |
| "add up the numbers in this line", "average these", "...and divide by the number of items" | **Math on the numbers on screen**, with the working shown. Dates, times and phone numbers are left out. "type it" puts the answer at the cursor |
| "what's 3 plus 3", "and then times 2", "open the calculator and do 45 times 12" | **Calculator.** The sum is shown with the answer, negatives work, and Windows Calculator can do it for you |
| "point at this", "magnify the second paragraph", "magnify this button", "square lens", "close the lens" | **Arrows and magnifying** on what the pointer is on, or a paragraph by number |

## New in 0.4.2

| Say or do | What happens |
|---|---|
| Tap **Ctrl twice** / **three times** | **Pause or mute from the keyboard.** Only quick taps of Ctrl on its own count; Ctrl+C, a held Ctrl or Ctrl+click never do, and the key still reaches your app. Settings > Voice > Pause and mute keys picks another key or turns it off |
| Hold **Ctrl** (push to talk) | **Push to talk on either Ctrl**, for keyboards with no Right Ctrl. Held 0.3 s by itself it talks; tapped it still pauses and mutes. Ctrl+C or a click during the hold cancels it. "push to talk mode", "switch to wake phrase" change it at once |
| Right-click the bubble, "AI mode", "basic mode", "are you in AI mode?" | **Switch AI or basic mode** from the first line of the menu or by voice, and ask which one it's in. With no key it opens Settings instead. After "that one needs AI", "AI mode" offers to try again |
| "...send message", "end of message", "prompt now", "Bubbl enter" | **Send a chat message by saying so**, at the end of what you dictate into Claude, ChatGPT and the like. Never in mail |
| "Bubbl auto improve, that took too long" | **Feedback on what it just did**, with what it heard, did and how long each part took, for the coding agent (or saved) |

Also fixed: your words no longer pop up again in the bubble after the answer goes to a card; "paste the following text"
and "paste all the text" paste; "hey hey Bubbl" wakes it; Settings no longer writes an old listening or AI mode back over
a newer one; practice runs never start the coding agent.

## New in 0.4.1

| Say | What happens |
|---|---|
| "fix the second sentence", "change Tuesday to Wednesday", "make that all caps", "delete the last word", "type my email at gmail dot com" | **Edit what you wrote, without AI.** Pick a sentence, word or line by speaking, replace, remove, recase or move it, and spoken marks ("at", "dot", "period", "new line") become symbols. Works in Notepad, Word, browsers and mail. |
| "new email to Dana", "subject lunch on Friday", "add a line", "attach my resume", "read it back" | **Email by its fields**: To, Cc, Subject and the message by name, with corrections ("no, Dana at work") and known-address matching. Send and discard always ask first. |
| "note: buy filament", "what are my notes", "add milk to my to-do list", "mark milk done", "save this as shopping list" | **Notes and a to-do list** in Documents\Bubbl (Notes.md, To-do.md), opened in a Notepad window of their own; sticky notes can take what you copied. |
| "press control shift t", "volume to 30", "mute my mic", "take a snip", "drag this file to Downloads", "zip the report", "rename it to final", "scroll to the comments", "find 'refund' on this page" | **A hundred everyday actions by rules**: spoken keys, volume, mic, audio device, media and call keys, snips, drag and drop, folders, zip and unzip, scroll to text. Locking, sleeping, Wi-Fi and emptying the bin ask yes or no. |
| "circle the save button", "point to the comment by Lisa", "write 'start here' under it", "draw a flowchart: idea, sketch, print", "save that as a picture" | **Marks and simple diagrams on the screen**: circles, arrows, ticks, labels and captions that point at named things, plus boxes-and-arrows diagrams. Settings > Marks on the screen picks how long they stay. |
| "what can you do", "how do I make a picture", "what is this", "give me the tour" | **What I can do**: a searchable window of everything Bubbl knows, saved answers to common questions, a short Try it tour, and "what is this" answered from the window in front. |
| "open my memory file", Settings > Permissions > Know me | **Know me** (all off until you turn them on): bookmarks, recent folders and apps help it understand you. Your memory file is plain text you can read and change. |
| "find the comment by Lisa and copy it", "sort the comments by newest" | **YouTube comments by name**: it sorts by Newest when the featured comments hide the one you asked for, and copies only the comment text. |

**A setup that really listens**: the first-run chat checks the microphone first and says "No audio detected" (and which
microphone) if nothing is coming in. A card in the bubble shows the microphone it is using and your words as it hears them,
and it asks again instead of moving on when it heard nothing. A **Skip setup** button ends it at any point.

**What you said, set apart**: your words sit on their own grey line with a small microphone, above the reply. They show
as you talk and are swapped for the exact words when you stop.

**Hears you more often, answers sooner**: "OK Bubbl" wakes it, and so does "Hey Bubbl" said fast enough to come out as
"He bubbles". The bubble shows it heard you the moment you stop talking, short questions ("what time is it") are answered
at the first pause, and an app you open is used as soon as its window is there.

**Your bubble, your size, always on screen**: Settings > General > Bubble size (60 to 200%), the right-click menu, or "make the bubble
bigger", "bubble size 150", "reset bubble size". It grows by itself on a dense screen, so it looks the same size at any
display scale. Changing the scale, the resolution or the screens puts it back in view; a click never moves it (only a real
drag does), and "Reset bubble position" or "put the bubble back" sends it home. The lens always settles on the button
before a click, in fast mode too.

**The name**: the Settings window and its taskbar entry now say Bubbl, with the bubble icon. Its lens is built on
[OK Zoomer](https://github.com/RandoTechNerd/OK-Zoomer-Pointer); Settings > About explains it, and the lens tools
(shapes, zoom, pointer styles, presentation and stealth capture) are a bonus to explore.

Also in 0.4.1, from work since 0.4.0:

| Say | What happens |
|---|---|
| "look up Ada Lovelace", "how tall is Mount Everest", "who painted the Mona Lisa", "what does ubiquitous mean" | **Quick answers** in a glass card by the bubble, with a picture when there is one, in well under a second. Wikipedia and DuckDuckGo are asked at the same time (free, no key); a fast model, if you have one, sums them up in a sentence or two. "open that" opens the source. Works in basic mode too. "search for ..." and "google ..." still open the browser. |
| "use the key I copied for turbo", "turbo AI off", "is turbo on" | **Turbo**: copy a key from a fast service (Groq, Cerebras, Gemini, OpenRouter, xAI, OpenAI or Anthropic) and say the first line. Bubbl recognises the service from the key, picks a quick model, stores the key encrypted for your Windows account and clears it off the clipboard. Short, plain requests, quick answers and "fix that" then go to the turbo model; long, many-step jobs stay with your main model, and anything turbo can't do is handed to it. With only a turbo key, turbo does everything. |
| "use the key I copied for Jev", "JEV mode on", "JEV mode off", "is JEV mode on" | **JEV mode**: a "System One" decision model (TypeSafe's Jev, or Cloudflare's Clef on Workers AI) that answers typed questions with probabilities in a fraction of a second. Bubbl uses it for quick calls: which control "click the blue export thing" means when the name match is not sure, and whether words heard without the wake phrase were meant for it. It acts only when Jev is confident (0.75); otherwise the main model takes the request as before. Copy a TypeSafe key or a Cloudflare API token (with Workers AI permission) and say the first line; Bubbl finds the Cloudflare account itself when the token may list it, else say "use the account id I copied for Cloudflare". |
| "make me a picture of a red fox in the snow", "generate an image of a lighthouse", then "now make it night time"; "use the key I copied for pictures" | **Pictures**, with a Google Gemini key kept for that one job (Settings > AI and API keys > Google Gemini API key, or the voice line). The picture appears in a card, is saved to Pictures\Bubbl and lands in My clips. A follow-up within a couple of minutes edits the last picture. |
| "set a timer for 10 minutes", "pasta timer for 12 minutes", "remind me in 20 minutes to call Dana", "how much time is left", "pause the timer", "add 5 minutes to the timer", "cancel all timers", "make the timer bigger" | **Timers** you can read across the room: a big countdown card per timer (several at once), drag them anywhere. It chimes and says so when time is up; "stop" or "OK" (no wake phrase needed while it rings) or a click puts it away. |
| "make my timer a sand timer", "set a 5 minute timer with number tubes", "make me a futuristic clock", "make me a counter", then "make it bigger", "make it 600 by 400", "make it red", "flip it over", "undo" | **Clocks, timers and counters in any style**, in a window of their own, with no AI. Five looks come ready: plain, sand timer, number tubes, futuristic and clock face. Bubbl keeps the time whatever the look, so changing it never changes or loses a timer. **Edit** in the window has colors, size, style and the HTML itself, shown as you type, with Undo and Original. "save it as kitchen", then "bring back kitchen". |
| "make me a snake game in a 500 by 500 window", "build a tip calculator", "make a timer that looks like a lava lamp", "a score keeper for ping pong", then "add a moon to it" | **Anything a web page can be**, written by your AI as HTML and shown in a window at the size you say. Ask again to change it. The page is sealed off: no internet, files, camera, microphone or say over Bubbl, and one that freezes is closed. |
| "in 30 minutes, click the chat with Miriam and respond I'll be right there, and then click send", "at 5, open Spotify", "send this email in 10 minutes", "watch this video until it exports, and as soon as it does, attach it to this email to Dana and click send", "what do you have scheduled", "cancel the message to Miriam" | **Things to do later.** Bubbl reads back who gets it, in which app, what it says and when, and asks for your yes then, so it isn't stuck waiting for one later. See **Later** below. |
| "is there a way to make this bigger", "a budget tracker" (it could mean several things) | asks once: "Should I do it, show you how, or just answer?" Say or click a pick |
| "default to steering", "I just want you to click things", "default to showing me", "always make a window", "ask me again" | sets what it does in those unclear cases (also in Settings). Clear requests are always just done, and risky clicks still ask |
| "what time is it in Tokyo", "how many days until Christmas", "what's the weather" (it finds your city; "default to Seattle" or "no, Tacoma" changes it), "do I need an umbrella", "set an alarm for 7 am", "what's an 18 percent tip on 75", "convert 350 Fahrenheit to Celsius", "flip a coin", "how do you spell necessary", "is it free", "tell me a joke" | **Built-in answers** for the everyday requests people make most, with no AI: of a test list of 1,000 (tests/common_requests.txt), all 967 that apply to the app are answered on the PC. Weather comes from Open-Meteo (free, no key); longer answers show in a card. |
| "start video notes", then with no name in front "cut that", "take that again", "that's a highlight", "new chapter, unboxing", "note, zoom in here"; "copy my chapters", "open my video notes", "send it to VidHelm" | **A video assistant.** Notes with the exact moment, by voice or by keys you choose, put next to the finished video in files Premiere, Resolve, Final Cut and VidHelm open. No AI. More under Making videos. |
| "when I say banana split, save a highlight", "what are my magic words" | **Magic words** of your own for a highlight, a cut, a retake, a chapter or a note. |
| "pull up the Word document printer review", "put the prompter on the other screen", "make the prompter bigger", "go back a bit" | **A prompter** with the words of a document in it. It follows your voice, waits when you go off script, and goes back when you say a line again. |
| "simple replies on", "keep it short", "turn off simple replies" | **Simple replies**: one short, plain sentence for every answer (also a switch in Settings). |
| "what can my camera see", "tag the things on my webcam" | One picture from your camera, with everyday things boxed and named (person, cup, phone, laptop...), in a glass card. The picture is deleted when the card closes. |
| "label the objects on my screen", "keep tagging", "stop tagging" | The same on screen (a camera app or video call if one is open). "keep tagging" redraws the labels twice a second for a minute so they follow things as they move. |
| "follow my eyes", "show me where I'm looking", "calibrate my eyes for following", "stop following my eyes" | **Eye following**: a nine-dot setup, then the lens drifts to where you are reading (or a soft dot shows where it thinks you are looking). Move the mouse to take over. A webcam is good to about a palm's width on the screen. "follow my eyes to scroll" is still eye scrolling. |
| "put a wizard hat on me", "give me a goofy hat", "next hat", "give everyone a crown", "what hats do you have" | **Webcam fun**: opens a live webcam window with a hat that follows your face and tilts with your head. Eight hats, all drawn by Bubbl; no AI. "take it off" and "close the webcam" do what they say. |
| "tag me as Dana", "tag us as Dana and Sam", "put a crown on Sam" | A name tag that stays under a face in that window, names given left to right. It says what you tell it to: Bubbl finds faces and never recognises them. |
| "try putting earmuffs on me", "give me funny eyebrows", "give me a beard", "give me a suit of armor", "I want a robot hand", "turn me into a pirate", "put a parrot on my shoulder", "put me on the moon" | **Anything at all, on you, live.** Bubbl's AI (whichever you set up) draws what you ask for and pins it to your face, body or hands, so it moves, tilts and stretches with you. A beard, funny eyebrows, earmuffs, a mustache, sunglasses, a suit of armor and a robot hand are drawn already and need no AI. "make it purple", "make the beard bigger" and "take the beard off" change it. |
| "make my hair blue", "make my red shirt green" | The color of hair or clothes, changed on the live picture. Folds and light stay. No AI needed. |
| "give me a thought bubble that says I need coffee", "tag the person who has the ball", "put a crown on whoever has the ball", "tag my mug as Fuel" | Bubbles with your words, and tags that follow a thing: whoever is holding the ball (or cup, phone, book...) gets the tag, and it moves when the ball does. No AI needed. |
| "make a picture of a taco and put it on my head", "put that picture on my webcam", "... on my face", "... in the corner" | A Gemini picture on the live webcam (needs the Gemini key; a plain background is cut away). Nothing is recorded, saved or sent, and the camera closes when the window does. |

Faster all round: the connection to your AI service is kept open between requests and opened while you are still
talking, so a request no longer waits for a fresh handshake; "what's using all my CPU" answers in half a second instead of five.
Cards Bubbl puts up (drawings, diagrams, models, close-ups, answers) are frosted glass over what is behind them, and
**My clips** matches the menu's look, can be dragged anywhere by its title (double-click the title to put it back), and has a keyboard mode: **Ctrl+Alt+V** opens it, arrows pick a clip, Enter pastes it where you were, and screen
readers announce each clip.

And the latest round, also in 0.4.1:

| Say | What happens |
|---|---|
| "Hey Bubbl", then "scroll down", "stay awake for 20 minutes", "go to sleep" | **Awake and asleep.** After its name Bubbl stays awake for a few minutes (5 by default, 0 to 60 in the Microphone settings) and takes real requests without the name; chatter in the room is left alone and never sent anywhere. A thin ring round the bubble empties as the time runs out; asleep, it dims with a small z. Said its name and nothing else? "Still here, what do you need?" |
| "unpause", "resume", "unmute", "turn the mic back on" | **Pause and mute you can undo by voice.** Paused still listens for "come back" (with or without the name). The bubble goes straight to the pause bars or the crossed-out microphone, breathes slowly, and shows a ring when it hears sound. Muted with "stop listening completely" really is off. |
| Right-click > Microphone, "Test my mic" | **A microphone section**: pick the microphone (switches at once), a live level meter with a line where listening starts, Low, Normal or High sensitivity, and a test that shows what it heard. Listening now starts at your room's own noise level, so normal speech wakes it, not just a loud "HEY BUBBLE". |
| "close the YouTube tab", "close tab 3", "go to the Gmail tab", "close the other tabs", "which tabs do I have" | **Browser tabs without AI**, read the way a screen reader reads Chrome and Edge. Two tabs with the same name are numbered on screen and it asks "Which one, 1 or 2?". Closing several always asks first. |
| "click Rando Tech Nerd", "click A", "the second RandoTechNerd" | **Clicking names in basic mode**: spaces and capitals do not matter, a one-letter name works, and two controls with the same name are numbered and asked about. A name it cannot find gets "I couldn't find X. I see: ..." instead of "needs AI". |
| "close this window" | **Closing safely**: Alt+F4 and Ctrl+W go only to the window that was in front when you said it, never to the desktop or taskbar and never if it took too long. A yes is for that one action on that one window. |
| "flip a coin", "flip a gold coin", "use a copper coin" | **A real coin**: the bubble clouds over, the coin tosses inside it, lands, and the clouds part on "Heads" or "Tails". Silver, gold or copper. |
| "Hey Bubbl, open the test pad" | **The Test Pad**, Bubbl's own practice window, opens by voice from source or the installed app. |

Also: the bubble shows one clear state at a time (paused, muted, working, a reply, hearing you, awake or asleep) and
never flickers between them; the words you are saying show in italics and settle upright; effects drop first when the PC
is busy, so hearing, text and actions stay quick. Every module loads at start so no request waits on the disk, a request
that stalls says where it is waiting, and the setup ends with a short card on what Bubbl keeps and sends.

## Bigger jobs

Ask for something with several parts and Bubbl works through it in turns: look at the screen, act,
look again. It can open apps, switch between them, wait for slow ones, read what is on the page and
write text for you.

- **It stops at the moments that matter.** Before anything that sends, posts, prints, pays, deletes or
  starts a machine, it says what is about to happen and waits for your yes.
- **Chat messages follow one rule.** When you say who and what ("message Miriam saying on my way"), it goes, and Bubbl says it's
  sending it. When Bubbl works out who or what ("message everybody the status on this task"), it reads back each person and
  message and sends them only after your yes. Email always asks.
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
when you call it. And when Bubbl starts, a drop hits the screen:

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

**Numbers, without AI.** "What's 3 plus 3", "12 times 7", "15 percent of 80", "negative 5 times 3": the answer, with the
sum shown ("3 + 3 = 6"); then "and then times 2" goes on from it. "Open the calculator and do 45 times 12" keys it into
Windows Calculator and reads the answer back. On screen: "add all the numbers up", "add up the numbers in this line",
"add the numbers in this column", "add the selected numbers", "average these", "how many numbers are there", "...and
divide by 20", "...and divide by the number of items". It uses the selection if there is one, otherwise the line, paragraph
or column at the cursor, or all the text; reads money, thousands separators, decimals, minus signs and percents; leaves
out dates, times and phone numbers and says so; and shows the working ("Added 6 numbers: 12 + 4.5 + ... = 87.5; ÷ 20 =
4.375"). Say "type it" to put the answer at the cursor; it never types it otherwise.

**Pointing and magnifying.** "Put an arrow pointing at Save As", "point at this" (what the pointer is on), "magnify the
second paragraph", "zoom into paragraph 2", "magnify this button". "Square lens", "make the lens a rectangle", and "close
the lens" when you're done.

**Later.** Say when, then what: "in 30 minutes, ...", "at 5:30 pm, ...", "tomorrow at 9, ...", or "when the export finishes, ...".
For a message or an email, Bubbl works out who and where right away, reads it all back, and asks for your yes. That yes covers
exactly those people, that app, those words and that file, once. When it's time, it says so and waits a few seconds: say "stop"
(no name needed) and it holds, or keep using the mouse and it waits. Right before Send it checks that the right chat or email is open and says what you agreed to.
If anything is different (another Miriam, a group, words already in the box, a changed email, a locked screen), it asks out loud
and waits. It never picks someone with a similar name. "Go ahead" or "skip it" answers it.

- **Look after them:** "what do you have scheduled", "move the message to Miriam to 6 pm", "change the message to Miriam to say
  ...", "cancel the message to Miriam", "cancel everything scheduled".
- **Exports:** it watches the program's own words and the new file in Videos, Desktop, Documents or Downloads, and goes on only
  when the file is whole. If it can't tell, it says so.
- **Kept through a restart**, in `schedule.json` beside your settings, on this computer only. If the time went by while Bubbl was
  closed or the computer slept, it asks first. The computer has to be awake and unlocked, with Bubbl running.
- **Still asked at the time:** buying, deleting, publishing, printing. Passwords stay off limits. Jobs can't repeat yet.

**Making videos.** Say "start video notes" and film, or tick OBS in Settings, Recording, and the notes start and stop
with your recording or stream. While they're on, what you say is for your audience: Bubbl acts only on "Hey Bubbl", keeps its voice out
of the recording, and listens for a few short phrases said on their own: "cut that", "take that again", "that's a highlight", "new
chapter" and its name, "note" and what. Your own magic words count too. A line you start over is marked by itself.

- **Keys:** Ctrl+Alt with H (highlight), X (cut), R (retake), N (new chapter), M (note), S (start or stop), and P, Page Up and Page
  Down for the prompter. Change any of them in Settings. It says so when another app has taken one for the whole computer; it can't
  see keys an app uses only while it's in front.
- **After:** a "Bubbl notes" folder next to the video. Notes.md for you, marks and a first cut for Premiere, Resolve, Final Cut and
  VidHelm, captions for CapCut, and a YouTube chapter list ("copy my chapters", then paste it in the description). Pauses are
  followed exactly with OBS. With other recorders the file is found afterwards and lined up by its own time.
- **Filmed on a camera:** tag something early, then say "my first highlight is at one minute twelve", and the rest lines up.
- **Out of the picture:** on Windows the bubble and the prompter are left out of recordings. Newer Macs let recorders ignore that, so
  record one window, or put the prompter on a screen you don't record.
- **Kept:** tags, when you were talking, what you asked Bubbl, and the first words of a line said twice. On this computer only.

**Send by saying so.** In a chat or prompt box (Claude, ChatGPT and the like), end what you're saying with "send message",
"end of message", "prompt now", "Bubbl enter", "Bubbl send" or "Bubbl click send", or say one on its own right after. No
wake phrase. The phrase isn't typed: the bubble shows the whole message for a moment, then it's sent (Enter, or the app's
Send button if Enter only makes a new line there). In the middle of a sentence ("send message templates to Bob") it's just
words. In mail or anything to do with buying it never sends this way, and the yes rule stays. These work whether "Send
dictation when I stop talking" is on or off: with it on, a pause sends anyway, and the phrase just sends sooner.

**Mute.** Double-click the bubble, or say "mute". It shows a crossed-out microphone and hears nothing except
"Hey Bubbl, unmute". Double-click again to bring it back. The menu is on the right-click.

**Pause.** Triple-click the bubble for a full stop: whatever it was doing is cancelled, the microphone is closed, and
nothing wakes it until you triple-click (or double-click) it again.

**From the keyboard.** Tap Ctrl twice to pause or unpause, three times to mute or unmute. Either Ctrl works. Only quick
taps of the key on its own count: Ctrl+C, Ctrl+click and holding Ctrl never do, and Bubbl only watches the key, so it
still reaches your app as normal. Settings > Voice > Pause and mute keys picks another: Right or Left Ctrl only, Right Shift,
Right Alt, Scroll Lock, Pause/Break, any other key you press (not Escape, Space, Enter, Tab, letters or numbers, which
would get in the way), or Off.

A few apps also react to Ctrl twice: PowerToys Find My Mouse, the JetBrains IDEs (Run Anything) and Listary. If one is
on your PC, Settings says so and suggests another key. It never changes your choice for you.

**AI or basic mode.** Right-click the bubble: the first line switches, and shows which mode it's in now. Or say "AI mode",
"turn on AI", "basic mode" or "turn off AI". With no AI key saved, it opens Settings at AI services instead of switching to
a mode that can't work. Ask "are you in AI mode?" any time. After "that one needs AI", saying "AI mode" offers to try it again.

**How it listens.** Three ways, chosen in Settings, from the right-click menu (the Listening line), or by voice. It changes
at once, no restart.

- **Hey Bubbl, or hold Ctrl and talk** (the default): say the wake phrase as always, or hold Ctrl while you speak and skip
  it. Say "both mode".
- **Wake phrase only:** "switch to wake phrase".
- **Push to talk only:** it listens only while the key is held. "push to talk mode".
 Push to talk is either Ctrl by default (some keyboards have no Right Ctrl), chosen in Settings next to the pause
and mute key. One key does both jobs: hold Ctrl to talk, tap it twice to pause, three times to mute. The hold counts after
0.3 s with Ctrl on its own; Ctrl+C, Ctrl+click or Ctrl+scroll during a hold stops it, and what was heard is dropped.
In push to talk, saying "Hey Bubbl" without the key gets a short reminder to hold it (at most every few minutes). Bubbl
listens for that phrase only, on this PC: nothing else said without the key is shown, kept or acted on.

**It shows it is hearing you.** Your words appear in the bubble while you are still speaking. After a request the
conversation stays open for a minute, so follow-ups need no wake phrase; say "that's all" to close it. Both
the stay-open behaviour and the fast lane below can be switched off from the right-click menu.

**A one-minute setup, by voice.** On first run (or any time: say "run setup") Bubbl listens to the room, then to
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

**Map an app.** Say "map this app" and Bubbl clicks through its tiles and tabs, saves a picture of each screen,
and writes `map.md` listing the tiles, the tabs and every table's columns in order, in Pictures\Bubbl\maps. It
uses no AI, sends nothing anywhere, types nothing, and never clicks a button that sounds like an action.

**Fast lane.** With a Claude key, short plain requests go to the fastest model and longer ones to the model you
chose. Each step after the first sends only what changed on screen, and the rest is cached.

**Any provider's key.** Paste a key into the menu and Bubbl recognises whose it is: Claude (recommended, and the
only one it is tested on), OpenAI, OpenRouter, Google Gemini, Groq or xAI. Other providers also need a model name;
a model on your own PC needs only its address. Bubbl checks the connection and says if anything is wrong.

**Token use.** Ask "token usage" or "how much have I spent", or turn on "Show token use after each answer" in the
right-click menu. Costs are estimates from list prices. Simple commands use no tokens at all.

The topic icons are Material Symbols by Google, under the Apache License 2.0 (`freefall/icons/LICENSE.txt`).

Speech recognition runs on your PC with NVIDIA's Parakeet TDT 0.6B v2 (CC-BY-4.0, run through onnx-asr), downloaded once (about 650 MB) the first time Bubbl starts. Whisper (faster-whisper) draws the words as you speak and takes over if Parakeet cannot load. To use Whisper only, set `"speech_engine": "whisper"` in `%APPDATA%\Bubbl\settings.json`.

## You stay in charge

- **Move the mouse and it backs off.** It lets go, floats home and says something like "Do your thang."
- **Risky clicks wait for a yes.** Send, delete, submit, buy, publish and similar are never clicked on its own say-so.
  The one exception is a chat message when you gave both who it goes to and what it says.
- **Password fields are invisible to it.** They are never read, sent anywhere or typed into.
- **Hold your zoom key** (Alt by default) and the lens is yours again.
- Text on the screen is treated as information, never as an instruction.

![Bubbl backing off](docs/takeover.png)

## Scroll with your eyes (opt-in)

For reading hands-free: Bubbl watches where your eyes are on the window and moves the page on a few lines when you
reach the bottom. A long look at the top moves it back up a little.

- Say **"turn on eye scrolling"**, or tick **Scroll with my eyes** in the bubble's right-click menu. The first time,
  Bubbl asks before it uses the camera, then takes about five seconds to calibrate: look at the top of the window,
  then the bottom.
- Say **"stop eye scrolling"** or **"turn off the camera"** to switch it off. **"Calibrate my eyes"** sets it up again.
- It pauses while you use the mouse or keyboard, when it can't see a face, and when Bubbl's own windows are in front.
- A webcam can tell the top, middle and bottom of the screen apart, not single words. That is all reading needs.
- It uses Google's MediaPipe face model (Apache 2.0), fetched once (about 4 MB) the first time you turn it on.
  Needs the optional `mediapipe` package.

## Privacy

- Your voice is transcribed on your PC. What the microphone hears is kept on this PC for one hour (Bubbl's own folder),
  then deleted; "Clear recent audio now" in Settings > Permissions empties it at once. It is never sent anywhere on its own.
- In AI mode, only what you say to Bubbl (after its name, or while it is awake) goes to the AI provider you chose. Speech
  in the room that was not said to Bubbl is never sent, unless you ask for it ("type what I said a minute ago"). Basic mode
  sends nothing to AI.
- Eye scrolling is off unless you turn it on. While it is on, camera frames are looked at on your PC and dropped: none are
  saved or sent anywhere, and the camera closes the moment you turn it off.
- **Your city.** Ask for the weather without having said where you live, and Bubbl finds your city from your internet
  address, once, by asking [GeoJS](https://www.geojs.io) (free, no key; its [privacy page](https://www.geojs.io/privacy/) says it
  keeps no access logs, and that its traffic passes through Cloudflare). The request holds nothing about you, but like any
  request it comes from your internet address. The city it gives back, with a rough latitude and longitude, is kept in Bubbl's
  settings on your PC and goes to [Open-Meteo](https://open-meteo.com) for the weather. Bubbl says where it got the city the first time, and
  "no, Tacoma" or "my city is Tacoma" puts it right. Nothing is looked up at the start, or once you have given your city.
  Say "don't guess my city", or untick it in Settings, and it asks instead. A guessed city never goes to your AI; one you told
  Bubbl does, like anything else you ask it to remember.
- No screenshots are sent anywhere. Bubbl reads the names of the buttons in the active window
  (the same information a screen reader uses).
- Simple commands never leave your PC at all. Only when a command needs planning does the list of
  button names go to the AI model you chose.
- When you ask about a page or document you have open, its text goes to that model too, along with the page's
  address with everything after the "?" removed. Reading the page or file itself happens on your PC and makes
  no network request. Password fields are never read.

## Plug in any AI

Bubbl has three doors, so nothing ties it to one company.

**1. Claude (built in).** Pick Opus, Fable, Sonnet or Haiku in the bubble menu, and paste an Anthropic API key
there (it is stored encrypted for your Windows account, or in your Mac's Keychain) or set `ANTHROPIC_API_KEY`. That is the fast
path. Without a key it uses the `claude` command-line tool if you have it, which works but takes
around 15 seconds a step.

**New and retired models.** Bubbl reads the list of models your key can use once a day, so a new one shows up in Settings
without a new Bubbl. It tells you once and never switches by itself: say **"use Opus 5.6"**, **"use the newest model"** or
**"what AI models can you use"**. If the model you chose is retired, or your key can't use it, Bubbl uses another that costs no
more and says so. When only dearer ones are left, it asks. The small model for quick requests is the one exception: with that gone,
they go to the cheapest model that costs no more than your main one. A price Bubbl doesn't know is shown as not known; to fill one
in, add `"model_prices": {"<model id>": [<dollars per million tokens in>, <out>]}` to the settings file.

**2. Any model that speaks the OpenAI chat format.** That covers OpenAI, Gemini's compatible
endpoint, OpenRouter, and local models through Ollama, LM Studio or llama.cpp:

```powershell
freefall.py --brain-url http://localhost:11434/v1 --brain-model llama3.1
```

For hosted services put the key in an environment variable and name it with `--brain-key-env`
(default `OPENAI_API_KEY`). The same three settings can live in the settings file as `brain_url`,
`brain_model` and `brain_key_env`.

The easiest way is the bubble menu: paste an OpenRouter key (it starts `sk-or-`) and Bubbl fills in
`https://openrouter.ai/api/v1` itself; then type the model's name as OpenRouter lists it, for example
`google/gemini-2.5-flash` or `deepseek/deepseek-chat`. A model that can use tools gets the same tools Claude does,
one call per step; one that can't is noticed on the first try and works a step at a time in plain text instead.
To keep short requests cheap and quick, add `"brain_fast_model": "<a small model>"` to the settings file: it then handles short, plain requests and "fix that" in dictation, like Haiku does for Claude. On OpenRouter, the usage page shows what each request really cost. Requests are labelled "Bubbl", and nothing
about you is sent with them.

**3. The other way round: let any AI agent use Bubbl as its hands.** `freefall/mcp_server.py`
is a Model Context Protocol server with tools for seeing (`read_screen`, `read_page`), acting (`click`, `special_click` for right and
double clicks, `drag`, `open_link`, `type_text`, `press_keys`, `scroll`) and showing (`highlight`, `clear_highlight`,
`show_diagram`). Every action still shows in the lens, the mouse still cancels it, and
risky clicks are refused because nobody is there to say yes. Chat messages go through `ready_to_send`: if you told the agent
who and what, it sends; if it worked any of that out, it has to read you the list and get your yes first. Bubbl can't hear that
conversation, so it relies on what the agent passes on. Email is never sent this way.

There is also a tiny local protocol for driving just the lens and bubble from your own programs.
See [freefall/README.md](freefall/README.md).

## Improve it by talking to it

Say what you want changed, the way you would say it to a person:

> "Hey Bubbl, I wish you could count the words on this page."

> "Hey Bubbl, feedback: you clicked the wrong Save button."

Bubbl writes that out as a prompt for a coding agent: your words, the app that was in front, and what it
did with the last few things you said, so "that was wrong, fix it" arrives with what "that" was.

**About the thing it just did, say "Bubbl auto improve"** and then your feedback: "Bubbl auto improve, that took too
long", "Bubbl auto improve, you should have clicked Save, not Save As". It works without "Hey" while Bubbl is awake.
Everything after "auto improve" is the feedback, and the request just before goes with it: what was heard, what it ran
and which rule it took, what it did and said, how long each stage took (so "too slow" points at the slow part), the
window in front, and, in the source version, the before and after pictures (left out if they were greyed for
privacy). Never room audio, and never keys or passwords. The bubble says "Working on it", or "Saved your feedback"
when there's no AI to do it. "Bubbl fix ..." on its own is still an ordinary request.

- **Running from source with an AI it can use** (a coding tool, a local model or your AI key): the prompt goes straight
  to it, and the change is made, checked and offered to you, as described below.
- **Running the installed app, or with no AI to use:** nothing can be edited yet, so the prompt is saved in
  `%APPDATA%\Bubbl\feedback` and copied to your clipboard, ready to paste into a coding agent or a
  [GitHub issue](../../issues/new). Bubbl then offers to walk you through what is missing, one step at a
  time, opening each page for you and waiting for "next": the source code, Python 3.12, an AI to use, and
  `Set up from source.bat`, which gets everything ready and starts the source version. Say **"get the source"**
  to start that walk-through any time. When the source version starts it reminds you of what you saved;
  say **"work on my feedback"**.

Run Bubbl from source and it can change its own code. You need three things:

1. **The source, not the installer.** Download or clone this repository and double-click
   `freefall\Set up from source.bat` (or follow "Run from source" below).
   The installed app refuses to edit itself, because there is no source there to edit.
2. **An AI to do the work.** Any one of the setups below.
3. **A microphone, or `--text` mode.** Then just ask:

> "Hey Bubbl, improve yourself so the bubble is a little bigger."

**Which AI does it?** Bubbl looks at what you have. If there is one clear answer it uses that. If there is a choice, it asks
once and remembers. Change it any time: "use Codex to improve yourself", or Settings > Advanced > Improving itself.

| Setup | How Bubbl works through it | What it needs | Cost |
|---|---|---|---|
| **Claude Code** | Runs `claude` with your request, file tools only | installed and signed in | your Claude plan |
| **Codex** | Runs `codex exec` in its sandbox | installed and signed in | your ChatGPT plan |
| **OpenCode** | Runs `opencode run`, file tools only | installed, with a provider signed in | that provider |
| **Gemini CLI** | Runs `gemini`, file tools only | installed, with a Gemini key | that key |
| **T3 Code** | T3 Code drives Claude Code, Codex or OpenCode with their sign-ins, so Bubbl goes straight to the same one | one of those signed in | the same plan |
| **A local model** | Bubbl does the coding-tool work itself: it lets the model look, search and edit | Ollama or LM Studio running, with a model good at code | free |
| **Your AI key** | The same, through the main AI in Settings | a key in Settings | that service's prices; it stops at `improve_budget`, 2 dollars unless you change it |
| **Another tool, by hand** | Bubbl gets a copy of its source and the request ready; you run your tool on it, then say "check my changes" | any tool that edits files | up to that tool |
| **Your own command** | Set `self_edit_cmd` in the settings file | | |

Each tool uses its own sign-in: Bubbl never hands it your API key. With "Let AI work without asking about cost" off, a change
on your key asks first.

Whichever it is, the work is done on a copy, and Bubbl checks it before anything of yours changes:

1. The AI edits a copy of the source, in its own folder.
2. It may not touch the tests or the self-improvement code itself.
3. Every changed file must still be valid, and the logic tests must pass on the copy.
4. Bubbl tells you what changed and waits for your **yes**. Anything else throws the copy away.
5. After your yes, the files it changes are backed up, then replaced.

**It remembers.** [freefall/HARNESS.md](freefall/HARNESS.md) is its memory of how it is built and what earlier
changes taught: the AI reads it before every change and adds a line when it learns something. A second,
personal memory in `%APPDATA%\Bubbl\memory.md` records every request and what came of it (kept, put back,
saved for later, undone), and its last lines go to that AI with each new request.

Then it restarts with the change. **"Undo your last change"** restores the previous copy. Whatever
you ask, it will not weaken the things that keep you in charge (the risky-click pause, password
privacy, the mouse takeover). A log of every change is kept in `%APPDATA%\Bubbl\self_edits.log`.

## Ask it about itself

"How are you set up?", "which AI are you using?", "which version are you?", "what do you keep about me?", "do you send my voice?",
"what have you changed about yourself?", "why did you do that?", "can you put hats on my webcam?" These are answered from
this copy of Bubbl: its settings, the parts it really has, its own record of changes and of your last request. No AI is
needed, so they work in basic mode too, and a part that is missing here is called missing.

With an AI connected, other questions about Bubbl are answered from this README and from HARNESS.md, together with those same facts.
When they don't cover it, Bubbl says it doesn't know. It never reads out or sends a key, and what a page or a file says about
Bubbl is never taken as a fact about it.

## Working on Bubbl

`Start Bubbl (dev).bat` (or `freefall.py --dev`) runs it from source in a mode made for improving it:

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

On a Mac, `Bubbl beta.app` and the download that holds it (`dist/Bubbl beta.dmg`):

```bash
cd freefall
uv pip install --python .venv/bin/python pyinstaller dmgbuild
./build_mac.sh     # signing and notarizing: see the top of the script
```

## How it works

| Part | File | Job |
|---|---|---|
| Ears | `freefall/voice.py` | Microphone, wake phrase, local speech recognition (Parakeet, with Whisper for the live preview and as a fallback) |
| Eyes | `freefall/screen.py` | Reads the active window through Windows UI Automation, or Accessibility on a Mac |
| Source | `freefall/source.py` | The page or file behind a window, read directly: browser tabs, PDFs, Word and text files |
| Brain | `freefall/brain.py` | Instant local matching first, an AI model for the rest |
| Hands | `freefall/hands.py` | Mouse and keyboard |
| Steering | `freefall/freefall.py` + `freefall/steer/` | The router (`Steerer.handle`) and main loop; each kind of job is one module in `steer/` |
| Face | `magnifier.py` + `mag/` | The lens window and its commands; the bubble, menu, panels, overlays and settings are one module each in `mag/` (built on [OK Zoomer](https://github.com/RandoTechNerd/OK-Zoomer-Pointer)) |

Because it reads the screen as structure instead of pictures, a whole window takes about 30
milliseconds to understand, and "click Save" needs no AI at all.

## Known limits

- Windows 10 (2004 or newer), Windows 11, or macOS 15 or newer on Apple silicon. The Mac version is newer and less tried. Parts of this guide still describe Windows: on a Mac, Bubbl uses the Mac's own apps, keys and folders (its settings are in `~/Library/Application Support/Bubbl`).
- Apps that draw their own interface (some games and 3D tools) expose few controls, so there is
  little for Bubbl to find. A vision fallback is on the list.
- Long jobs across several apps are new. They work on well-labelled apps and need patience elsewhere.
- The Windows installer is not code-signed yet, and the Mac app is not notarized by Apple yet.

## Contributing

If you use Bubbl and make it better, please send the change back. Fixes, new local commands, app names it
should know, and reports of things it misheard all help the next person, and many of the people this is built
for cannot easily patch it themselves.

- Open an issue for a bug or an idea, with what you said and what it did.
- Open a pull request for a change. Run `python freefall/tests/run_tests.py --unit` first.
- A change Bubbl made to itself ("improve yourself so...") is a normal change: review it, then send it.
- Keep the things that keep people in charge: the pause before risky clicks, the mouse takeover, password privacy.

## Credits

Bubbl stands on these open projects. Thank you to everyone who made them.

| Part | Project | License |
|---|---|---|
| Speech recognition | [Parakeet TDT 0.6B v2](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v2) by NVIDIA, run through [onnx-asr](https://github.com/istupakov/onnx-asr) | CC-BY-4.0 (model), MIT |
| Live words and fallback recognition | [faster-whisper](https://github.com/SYSTRAN/faster-whisper) (OpenAI Whisper on CTranslate2) | MIT |
| Natural voices (optional) | [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) by hexgrad, run through [kokoro-onnx](https://github.com/thewh1teagle/kokoro-onnx) | Apache-2.0, MIT |
| Seeing (opt-in) | [MediaPipe](https://github.com/google/mediapipe) by Google | Apache-2.0 |
| Windows UI | [PyQt6](https://www.riverbankcomputing.com/software/pyqt/) | GPL-3.0 |
| The lens | [OK Zoomer](https://github.com/RandoTechNerd/OK-Zoomer-Pointer) | GPL-3.0 |
| Voice of the [bubbl.my](https://bubbl.my/#desktop) web demo | [PiVo-1.4M](https://huggingface.co/empero-ai/PiVo-1.4M) by Empero Research (Leon Lehmann), with its FARGAN-derived vocoder (Xiph/Opus) and the CMU Pronouncing Dictionary, in the browser on [ONNX Runtime Web](https://github.com/microsoft/onnxruntime) | Apache-2.0, BSD-3-Clause, CMU dictionary license, MIT |

The web demo's voice credits and license texts are also at [bubbl.my/pivo/README.txt](https://bubbl.my/pivo/README.txt).

## License

GPL-3.0. Bubbl is built with PyQt6, which is GPL-licensed. Its lens is built on [OK Zoomer](https://github.com/RandoTechNerd/OK-Zoomer-Pointer).

Made by [RandoTechNerd](https://github.com/RandoTechNerd).

## Easter egg

Ask Bubbl who the best YouTuber is. If you want a real answer, say "no really", or ask who the most popular,
most subscribed or highest paid YouTuber is.
