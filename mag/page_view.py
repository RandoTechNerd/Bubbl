"""One window that Bubbl built, as a program of its own: Bubbl.exe --page. freefall/pages.py starts it and talks to it.

A program of its own because the HTML inside may be anything: a page that freezes, eats memory or crashes takes this window
with it and never Bubbl, whose timers keep time and ring in the main program.

The picture comes from the web view the computer already has (WebView2 on Windows, WKWebView on a Mac), through pywebview, so
Bubbl does not carry a browser of its own. The page itself sits in a sealed box: see page_shell.py.

It talks to Bubbl over 127.0.0.1, one JSON message a line, and says a one-time word first (BUBBL_PAGE_PORT, BUBBL_PAGE_WORD).
When that line closes, the window closes: Bubbl quitting never leaves one behind.
In: page, state, size, top, front, msg, close. Out: ready, alive, err, act, note, size, focus, stuck, closed, frozen, or sorry (it can't open, and why).
"""
import json
import os
import queue
import socket
import sys
import threading
import time

ARGS = "--host-resolver-rules=\"MAP * ~NOTFOUND\" --force-webrtc-ip-handling-policy=disable_non_proxied_udp --disable-background-networking --no-first-run"
PATIENCE = int(os.environ.get("BUBBL_PAGE_PATIENCE", "8"))         # seconds a page may be silent before it is taken away
SMALL = (150, 110)


def _webview():
    """pywebview with this system's own engine, or an ImportError that says what is missing."""
    os.environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = ARGS          # Windows: the engine itself can look up no address, whatever a page tries
    if sys.platform.startswith("linux"):                                # the tests: Chromium through Qt, or WebKit through GTK (BUBBL_PAGE_GUI)
        os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = ARGS
    import webview
    if sys.platform == "win32":
        from webview.platforms import winforms
        if winforms.renderer != "edgechromium":
            raise ImportError("webview2")                               # never the old Internet Explorer one it would fall back to
    webview.settings["ALLOW_DOWNLOADS"] = False
    webview.settings["ALLOW_FILE_URLS"] = False
    webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = False
    return webview


def _mac_no_network(window):
    """A second lock on a Mac: WebKit is told to block every address (the page's own rules already do). Best effort."""
    try:
        import WebKit
        from PyObjCTools import AppHelper
        view = window.native.contentView()
        view = view if hasattr(view, "configuration") else next(v for v in view.subviews() if hasattr(v, "configuration"))
        rules = json.dumps([{"trigger": {"url-filter": "^(https?|wss?|ftp|file)://"}, "action": {"type": "block"}}])

        def add(found, error):
            if found is not None:
                view.configuration().userContentController().addContentRuleList_(found)
        AppHelper.callAfter(lambda: WebKit.WKContentRuleListStore.defaultStore().compileContentRuleListForIdentifier_encodedContentRuleList_completionHandler_("bubbl-page", rules, add))
    except Exception as e:
        print(f"(no second lock on the network: {type(e).__name__}: {e})")


class View:
    def __init__(self):
        self.sock = socket.create_connection(("127.0.0.1", int(os.environ["BUBBL_PAGE_PORT"])), timeout=5)
        self.sock.settimeout(None); self.lock = threading.Lock(); self.inbox = queue.Queue()
        self.window = None; self.calling = 0; self.ended = False; self.size = None; self.front = None
        self.send(word=os.environ.pop("BUBBL_PAGE_WORD", ""), pid=os.getpid())

    def send(self, **m):
        try:
            with self.lock: self.sock.sendall((json.dumps(m) + "\n").encode("utf-8"))
        except OSError:
            os._exit(0)                                                 # Bubbl has gone

    def listen(self):
        try:
            for line in self.sock.makefile("r", encoding="utf-8"):
                m = json.loads(line)
                if m.get("t") == "close": self.end("close")
                self.inbox.put(m)
        except (OSError, ValueError):
            pass
        os._exit(0)

    def end(self, why):
        if not self.ended:
            self.ended = True
            if why != "close": self.send(t=why)
        os._exit(0)                                                     # at once: a page that is stuck must not hold the window open

    def js(self, script):
        self.calling = 1
        try: return self.window.run_js(script)
        finally: self.calling = 0

    def watch(self):
        """If the engine itself stops answering, give up on the window. Counted in this program's own steps, so a computer that
        slept, or was too busy to run this either, is not taken for a stuck page."""
        stuck = 0
        while True:
            t = time.monotonic(); time.sleep(1.0)
            stuck = stuck + 1 if self.calling and time.monotonic() - t < 3 else 0
            if stuck > PATIENCE + 4: self.end("frozen")

    def work(self):
        w = self.window
        if not w.events.loaded.wait(20): self.send(t="sorry", why="the web view did not start"); os._exit(3)
        if sys.platform == "darwin": _mac_no_network(w); time.sleep(0.3)
        threading.Thread(target=self.watch, daemon=True).start()
        self.send(t="ready", gui=getattr(sys.modules["webview"], "renderer", None) or sys.platform)
        while True:
            batch = []
            try: batch.append(self.inbox.get(timeout=0.12))
            except queue.Empty: pass
            while not self.inbox.empty(): batch.append(self.inbox.get())
            for m in [m for m in batch if m["t"] in ("size", "top", "front")]:
                try:
                    if m["t"] == "size": self.resize(m)
                    elif m["t"] == "top": w.on_top = bool(m["on"])
                    else: w.restore(); w.show()
                except Exception as e: print(f"({m['t']}: {e})")
            batch = [m for m in batch if m["t"] in ("page", "state", "msg")]
            if any("title" in m for m in batch): w.set_title(next(m["title"] for m in reversed(batch) if "title" in m) + " - Bubbl window")
            if batch: self.js("Shell.recv(" + json.dumps(batch).replace("\u2028", "\\u2028").replace("\u2029", "\\u2029") + ")")
            try: got = json.loads(str(self.js("Shell.poll()") or "{}"))
            except ValueError: continue
            for e in got.get("ev") or []: self.send(**e)
            size = (got.get("w"), got.get("h"))
            if all(size) and size != self.size: self.size = size; self.send(t="size", w=size[0], h=size[1])
            if got.get("f") is not None and got["f"] != self.front: self.front = got["f"]; self.send(t="focus", on=self.front)

    def area(self):
        s = sys.modules["webview"].screens
        return (s[0].width, s[0].height) if s else (1280, 800)

    def resize(self, m):
        """w and h in points, or a share of the screen ("share": 0.5), or times what it is now ("by": 1.4). Kept on the screen."""
        W, H = self.area(); w, h = self.window.width, self.window.height
        if m.get("share"): w, h = W * m["share"], H * m["share"]
        elif m.get("by"): w, h = w * m["by"] * m.get("bw", 1), h * m["by"] * m.get("bh", 1)
        else: w, h = m.get("w") or w, m.get("h") or h
        w, h = int(max(SMALL[0], min(W, w))), int(max(SMALL[1], min(H - 40, h))); self.window.resize(w, h)
        x, y = self.window.x, self.window.y
        if x is not None and (x + w > W or y + h > H - 30 or x < 0 or y < 0): self.window.move(max(0, min(x, W - w)), max(0, min(y, H - 40 - h)))


def main():
    v = View()
    try:
        webview = _webview()
    except Exception as e:
        missing = "webview2" if "webview2" in str(e) else "pywebview" if isinstance(e, ImportError) else f"{type(e).__name__}: {e}"
        v.send(t="sorry", why=missing); return 3
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from mag import page_shell
    threading.Thread(target=v.listen, daemon=True).start()
    first = json.loads(os.environ.get("BUBBL_PAGE_FIRST") or "{}"); W, H = 1280, 800
    try: W, H = webview.screens[0].width, webview.screens[0].height
    except Exception: pass
    w, h = max(SMALL[0], min(W, int(first.get("w") or 420))), max(SMALL[1], min(H - 40, int(first.get("h") or 340)))
    n = int(first.get("n") or 0); at = first.get("at")
    x, y = (max(0, min(W - 80, int(at[0]))), max(0, min(H - 80, int(at[1])))) if at else (max(0, W - w - 40 - 36 * (n % 8)), min(max(0, H - h - 80), 60 + 36 * (n % 8)))
    v.window = webview.create_window(str(first.get("title") or "Bubbl") + " - Bubbl window", html=page_shell.shell(PATIENCE), width=w, height=h, x=x, y=y,
                                     min_size=SMALL, on_top=bool(first.get("top")), background_color="#06080c", text_select=True)
    v.window.events.closing += lambda: v.end("closed")
    webview.start(v.work, gui=os.environ.get("BUBBL_PAGE_GUI") or None, private_mode=True)
    v.end("closed")
    return 0


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    os._exit(main())
