"""Bubbl as a tool for any AI agent (Model Context Protocol, stdio).

Point an MCP-capable agent at:   <venv python> mcp_server.py
It gets eyes (read_screen) and hands (click, type_text, press_keys, scroll) on this PC, and every
action still shows in the OK Zoomer bubble lens so the person can watch and take over.

Safety carries over from Bubbl: password fields are never listed, moving the mouse cancels a
click, and risky clicks (send, delete, buy, publish...) are refused because nobody is there to say yes.
"""
import argparse
import sys

from mcp.server.mcpserver import MCPServer

import freefall
import screen
import source
import zoomer

mcp = MCPServer("freefall")
_args = argparse.Namespace(window=None, dry_run=False, yes=False, quiet=True, no_llm=True, model=None,
                           model_given=True, brain_url=None, brain_model=None, brain_key_env=None)
_steer = freefall.Steerer(_args)
_last = []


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
    """Click a control by the id from the latest read_screen. Risky controls (send, delete, buy...) are refused."""
    return _steer.execute({"do": "click", "id": id, "risky": False}, _last)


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
    """Press a key or shortcut such as enter, tab, ctrl+s."""
    return _steer.execute({"do": "key", "combo": combo, "risky": False}, _last)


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
