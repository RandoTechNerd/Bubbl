"""Bubbl as a tool for any AI agent (Model Context Protocol, stdio).

Point an MCP-capable agent at:   <venv python> mcp_server.py
It gets eyes (read_screen) and hands (click, type_text, press_keys, scroll) on this PC, and every
action still shows in the OK Zoomer bubble lens so the person can watch and take over.

Safety carries over from Bubbl: password fields are never listed, moving the mouse cancels a
click, and risky clicks (delete, buy, publish...) are refused because nobody is there to say yes.

Chat messages follow Bubbl's own rule (sending.py): the agent calls ready_to_send first. A message whose person and words are in
what the person asked goes with no question; anything the agent worked out is read back to them, and goes only after their yes.
Email is never sent from here.
"""
import argparse
import sys

from mcp.server.mcpserver import MCPServer

import freefall
import screen
import sending
import source
import zoomer

mcp = MCPServer("freefall")
_args = argparse.Namespace(window=None, dry_run=False, yes=False, quiet=True, no_llm=True, model=None,
                           model_given=True, brain_url=None, brain_model=None, brain_key_env=None)
_steer = freefall.Steerer(_args)
_last = []
_steer.as_heard = "type"               # an agent's typing is what it was asked for; the check in execute() is for Bubbl's own models
_steer.msg_request = "-"               # what the person asked, once ready_to_send has been told; until then no message is theirs
_waiting = []                          # the list that was handed back to be read to the person
_ASK_FIRST = ("refused: this would send a message, and it hasn't been cleared. Call ready_to_send with the person's request, word for word, "
              "and every message with who gets it. ")


def _nobody_here(what, plain=False):
    """Steerer.confirm, with nobody listening: a message that was cleared may go, and nothing else that needs a yes."""
    return sending.check(_steer) is True


_steer.confirm = _nobody_here


def _window(title):
    return screen.find_window(title) if title else screen.foreground_window()


@mcp.tool()
def read_screen(window: str = "") -> str:
    """List the controls in a window as: id role "name" at (x,y). window is part of its title; empty means the active window."""
    global _last
    hwnd = _window(window)
    if not hwnd:
        return "No such window."
    zoomer.ensure_running()
    _last = screen.read(hwnd)
    return f"Window: {screen.window_title(hwnd)}\n{screen.as_text(_last)}"


@mcp.tool()
def read_page(window: str = "", start: int = 0) -> str:
    """The full text of the web page, PDF or document a window is showing, read from the source rather than the screen:
    every word, including what is scrolled out of view. start is a character offset for long documents."""
    hwnd = _window(window)
    if not hwnd:
        return "No such window."
    return source.excerpt(source.behind(hwnd), start)


@mcp.tool()
def click(id: int) -> str:
    """Click a control by the id from the latest read_screen. Risky controls (delete, buy...) are refused. Send in a chat works
    for a message that ready_to_send cleared."""
    out = _steer.execute({"do": "click", "id": id, "risky": False}, _last)
    return _ASK_FIRST if out == "cancelled: not confirmed" and sending.look(_steer) else out


@mcp.tool()
def special_click(id: int, how: str = "right") -> str:
    """Right-click or double-click a control by id. how is "right" or "double"."""
    return _steer.execute({"do": "click", "id": id, "risky": False, "how": "double" if how == "double" else "right"}, _last)


@mcp.tool()
def drag(from_id: int, to_id: int) -> str:
    """Press on one control and release on another."""
    return _steer.execute({"do": "drag", "from": from_id, "to": to_id}, _last)


@mcp.tool()
def highlight(id: int, text: str = "") -> str:
    """Show the person a control without touching it: the screen dims, the control is lit, and a bubble beside it carries
    your words. Call again to add numbered steps. clear_highlight removes them."""
    return _steer.execute({"do": "point", "id": id, "text": text}, _last)


@mcp.tool()
def clear_highlight() -> str:
    """Remove highlights or a diagram from the screen."""
    _steer.points = []
    zoomer.spot_clear()
    return "cleared"


@mcp.tool()
def show_diagram(title: str, nodes: list[dict], links: list[list[str]] | None = None) -> str:
    """An explainer diagram on the person's screen. nodes: [{"id", "label", "note"}]; links: [[from id, to id, label]].
    No links means steps in order."""
    return _steer.execute({"do": "diagram", "title": title, "nodes": nodes, "links": links or []}, _last)


@mcp.tool()
def open_link(url: str) -> str:
    """Open a full web link (https:// or http://) in the person's browser, exactly as given, capital letters included.
    Never put anything private in a link."""
    return _steer.execute({"do": "link", "url": url}, _last)


@mcp.tool()
def type_text(text: str) -> str:
    """Type text into whatever has keyboard focus. Click a field first."""
    return _steer.execute({"do": "type", "text": text}, _last)


@mcp.tool()
def press_keys(combo: str) -> str:
    """Press a key or shortcut such as enter, tab, ctrl+s. A key that sends a chat message works only for one that
    ready_to_send cleared."""
    if sending.ENTER.match(combo.strip()) and "+" in combo and freefall.MAIL_WINDOWS.search(screen.window_title(screen.foreground_window()) or ""):
        return "refused: that sends an email, which is the person's to send. Leave it ready for them and say so."
    out = _steer.execute({"do": "key", "combo": combo, "risky": False}, _last)
    return _ASK_FIRST if out == "cancelled: not confirmed" else out


@mcp.tool()
def ready_to_send(request: str, messages: list[dict], answer: str = "") -> str:
    """Call this before sending any chat message to people. request: what the person asked you, word for word. messages: every
    message as {"to": person or chat, "text": exactly what it will say}. If their request already gave who and what, you are told
    to go ahead. If you worked any of it out, you get a list to read to the person: ask them, then call this again with the same
    messages and answer set to exactly what they replied. Never write the answer yourself. Afterwards type each message in the
    right chat and press enter, once each."""
    global _waiting
    items = sending.tidy(messages)
    if not items or len(items) != len(messages):
        return "failed: every message needs \"to\" (one person or chat) and \"text\" (exactly what it will say)"
    _steer.msg_request = request.strip() or "-"
    if sending.all_given(request, items):
        _waiting = []; sending.allow(_steer, items)
        return "go ahead: they said who and what themselves. Tell them you're sending it, then send each one exactly as given."
    if answer.strip() and items == _waiting:
        _waiting = []
        if sending.is_yes(answer):
            sending.allow(_steer, items)
            return "go ahead: they said yes. Send each one exactly as you read it out, once."
        return "stop: that isn't a clear yes. Send none of them."
    _waiting = items
    return ("not yet: you worked some of this out, so read it to the person first, all of it: " + sending.aloud(items)
            + " Say yes to confirm. Then call ready_to_send again with the same messages and their answer.")


@mcp.tool()
def scroll(notches: int) -> str:
    """Scroll the window under the pointer. Positive is up, negative is down."""
    return _steer.execute({"do": "scroll", "notches": notches}, _last)


class _LogToStderr:
    """Bubbl prints what it does. Here standard output is the line to the agent, where a stray word is an error, so what is
    printed goes to standard error, and only the protocol (which writes to .buffer) keeps the real one."""
    def __init__(self, real):
        self.buffer, self.encoding, self.errors = real.buffer, "utf-8", "replace"

    def write(self, text):
        return sys.stderr.write(text)

    def flush(self):
        sys.stderr.flush()

    def isatty(self):
        return False


def serve():
    sys.stdout = _LogToStderr(sys.stdout)
    mcp.run()


if __name__ == "__main__":
    serve()
