# FreeFall internals

The main README is one folder up. This page is for people who want to drive the lens and bubble
from their own programs.

## AI Follow protocol

The lens (magnifier.py) listens for JSON datagrams on UDP `127.0.0.1:47800`. It only accepts
connections from this PC, and the toggle is in the lens settings under Controls.
Coordinates are raw screen pixels.

```json
{"cmd": "focus", "rect": [left, top, right, bottom], "label": "Clicking Save", "hold": 2.5}
{"cmd": "focus", "x": 900, "y": 500, "zoom": 3, "color": "#39D353", "label": "Typing"}
{"cmd": "release"}
{"cmd": "ping"}
{"cmd": "splash", "label": "FreeFall"}
{"cmd": "bubble", "text": "", "state": "listening", "ttl": 15}
{"cmd": "bubble", "text": "click save as", "state": "heard", "ttl": 30}
{"cmd": "bubble", "hide": true}
{"cmd": "panel", "page": "faq"}
```

`splash` plays the opening: an oil drop hits the screen and a wake crosses it in about half a
second, bending the screen as it passes. `bubble` shows the home bubble: with empty `text` it is the
small clear bubble, with `text` it stretches and tints to show it, and it hides itself after `ttl`
seconds so a crashed steerer never leaves it on screen. `panel` opens the bubble menu on `settings` or `faq` (`"close": true` shuts it). `state` is the
bubble's mood: idle, listening, heard, working, happy, sad or yield.
Add `"ripple": true` to a `focus` to send two quick rings across the lens, which FreeFall does on every click.

`zoom` is optional; without it the lens picks a zoom that fits the rectangle. `hold` is how many
seconds the lens stays before it lets go on its own. Every message gets a JSON reply, and a
`focus` sent while the person is zooming is refused with `"reason": "user is zooming"`.
