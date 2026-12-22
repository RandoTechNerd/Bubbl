"""Hears from OBS when a recording or a stream starts, pauses and stops, and where the file went, so video notes line up with it.

OBS answers on this computer only, through its own WebSocket server (built in since OBS 28; it is off until the person turns it
on: Tools, WebSocket Server Settings). Bubbl only listens and asks: it never starts, stops or changes anything in OBS. The
password is read from OBS's own settings file each time, when the person has chosen to connect; it is not kept, shown or logged.

The protocol is small, so it is spoken here directly: no extra library. Everything has a time limit, and a closed, slow or
crashed OBS only means the link is tried again later.
"""
import base64
import configparser
import hashlib
import json
import os
import secrets
import socket
import struct
import sys
import threading
import time

OUTPUTS = 1 << 6                       # the only events asked for: recordings and streams
RETRY, ASK_EVERY, GONE = 4.0, 15.0, 25.0


def settings_dir():
    home = os.path.expanduser("~")
    if os.environ.get("BUBBL_OBS_DIR"): return os.environ["BUBBL_OBS_DIR"]
    if sys.platform == "win32": return os.path.join(os.environ.get("APPDATA") or home, "obs-studio")
    if sys.platform == "darwin": return os.path.join(home, "Library", "Application Support", "obs-studio")
    return os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.join(home, ".config"), "obs-studio")


def installed():
    return os.path.isdir(settings_dir())


def server():
    """{"on", "port", "password"} from OBS's own settings, or None when OBS has never run here."""
    d = settings_dir()
    try:
        with open(os.path.join(d, "plugin_config", "obs-websocket", "config.json"), encoding="utf-8-sig") as f: c = json.load(f)
        return {"on": bool(c.get("server_enabled")), "port": int(c.get("server_port") or 4455), "password": str(c.get("server_password") or "") if c.get("auth_required", True) else ""}
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    for name in ("user.ini", "global.ini"):                             # OBS 28 to 30 keep it here
        try:
            ini = configparser.RawConfigParser(strict=False); ini.optionxform = str
            with open(os.path.join(d, name), encoding="utf-8-sig") as f: ini.read_file(f)
            s = dict(ini["OBSWebSocket"]); yes = lambda k, d_: str(s.get(k, d_)).lower() == "true"
            return {"on": yes("ServerEnabled", "false"), "port": int(s.get("ServerPort") or 4455), "password": s.get("ServerPassword", "") if yes("AuthRequired", "true") else ""}
        except (OSError, KeyError, ValueError, configparser.Error):
            continue
    return {"on": False, "port": 4455, "password": ""} if installed() else None


class Closed(OSError):
    pass


class Socket:
    """Just enough of a WebSocket to talk to OBS."""

    def __init__(self, port, limit=3.0):
        self.s = socket.create_connection(("127.0.0.1", port), timeout=limit); self.buf = b""; self.parts = []; self.lock = threading.Lock()
        key = base64.b64encode(secrets.token_bytes(16)).decode()
        self.s.sendall((f"GET / HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n"
                        "Sec-WebSocket-Version: 13\r\nSec-WebSocket-Protocol: obswebsocket.json\r\n\r\n").encode())
        end = time.monotonic() + limit
        while b"\r\n\r\n" not in self.buf:
            if time.monotonic() > end or len(self.buf) > 20000: raise Closed("no answer")
            self._more()
        head, self.buf = self.buf.split(b"\r\n\r\n", 1)
        want = base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest())
        if b" 101 " not in head.split(b"\r\n")[0] or want not in head: raise Closed("that isn't OBS")

    def _more(self):
        got = self.s.recv(65536)
        if not got: raise Closed("closed")
        self.buf += got

    def _frame(self, op, data):
        n = len(data); head = bytes([0x80 | op]) + (bytes([0x80 | n]) if n < 126 else bytes([0x80 | 126]) + struct.pack(">H", n) if n < 65536 else bytes([0x80 | 127]) + struct.pack(">Q", n))
        mask = secrets.token_bytes(4)
        with self.lock: self.s.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def send(self, obj): self._frame(1, json.dumps(obj).encode())

    def _one(self):
        """A whole frame out of what has arrived, or None."""
        b = self.buf
        if len(b) < 2: return None
        n, at = b[1] & 0x7F, 2
        if n == 126:
            if len(b) < 4: return None
            n, at = struct.unpack(">H", b[2:4])[0], 4
        elif n == 127:
            if len(b) < 10: return None
            n, at = struct.unpack(">Q", b[2:10])[0], 10
        if n > 16_000_000: raise Closed("too long")
        if len(b) < at + n: return None
        self.buf = b[at + n:]; return b[0], b[at:at + n]

    def recv(self, limit):
        """The next message, or None when none came in time."""
        end = time.monotonic() + limit
        while True:
            f = self._one()
            if f is None:
                left = end - time.monotonic()
                if left <= 0: return None
                self.s.settimeout(left)
                try: self._more()
                except (socket.timeout, TimeoutError): return None
                continue
            op = f[0] & 0x0F
            if op == 9: self._frame(10, f[1])
            elif op == 8: raise Closed("OBS closed the connection" + (f" ({struct.unpack('>H', f[1][:2])[0]})" if len(f[1]) >= 2 else ""))
            elif op in (0, 1, 2):
                self.parts.append(f[1])
                if f[0] & 0x80:
                    data = b"".join(self.parts); self.parts = []
                    try: return json.loads(data)
                    except ValueError: continue

    def close(self):
        try: self.s.close()
        except OSError: pass


def answer(password, salt, challenge):
    h = lambda x: base64.b64encode(hashlib.sha256(x.encode()).digest()).decode()
    return h(h(password + salt) + challenge)


class Obs:
    """One connection, signed in."""

    def __init__(self, port, password, limit=3.0):
        self.ws = Socket(port, limit); self.n = 0; self.late = []
        hello = self.ws.recv(limit) or {}
        if hello.get("op") != 0: self.ws.close(); raise Closed("that isn't OBS")
        d = {"rpcVersion": 1, "eventSubscriptions": OUTPUTS}; auth = (hello.get("d") or {}).get("authentication")
        if auth: d["authentication"] = answer(password, auth["salt"], auth["challenge"])
        self.ws.send({"op": 1, "d": d})
        try: got = self.ws.recv(limit) or {}
        except Closed as e:
            self.ws.close(); raise Closed("OBS didn't take the password" if "4009" in str(e) else str(e))
        if got.get("op") != 2: self.ws.close(); raise Closed("OBS didn't answer")

    def ask(self, what, limit=3.0):
        """One question. What else arrives meanwhile is kept for next()."""
        self.n += 1; rid = str(self.n); self.ws.send({"op": 6, "d": {"requestType": what, "requestId": rid}}); end = time.monotonic() + limit
        while time.monotonic() < end:
            m = self.ws.recv(max(0.01, end - time.monotonic()))
            if m is None: break
            if m.get("op") == 7 and (m.get("d") or {}).get("requestId") == rid:
                d = m["d"]; return (d.get("responseData") or {}) if (d.get("requestStatus") or {}).get("result") else None
            if m.get("op") == 5: self.late.append((time.time(), m["d"]))
        raise Closed("OBS stopped answering")

    def next(self, limit):
        if self.late: return self.late.pop(0)
        m = self.ws.recv(limit)
        return (time.time(), m["d"]) if m and m.get("op") == 5 else None

    def close(self): self.ws.close()


STATES = {"OBS_WEBSOCKET_OUTPUT_STARTED": "start", "OBS_WEBSOCKET_OUTPUT_STOPPED": "stop", "OBS_WEBSOCKET_OUTPUT_PAUSED": "pause", "OBS_WEBSOCKET_OUTPUT_RESUMED": "resume"}


class Watcher:
    """Keeps the link up on a thread of its own and calls tell(out, what, at, path) as things happen: out is "record" or
    "stream", what is start, joined (it was already running: the start is worked out, and up to a second late), pause, resume, stop, or
    file (OBS went on in a new file). OBS says "started" within a hundredth of a second of the first picture (measured, OBS 30)."""

    def __init__(self, tell, wanted=lambda: True):
        self.tell, self.wanted = tell, wanted; self.live = {}; self.words = "Not connected yet."; self.linked = False; self.folder = ""; self.lost_at = 0.0; self.thread = None

    def start(self):
        if self.thread is None or not self.thread.is_alive():
            self.thread = threading.Thread(target=self._loop, daemon=True, name="obs"); self.thread.start()

    def _say(self, out, what, at=None, path=""):
        if what in ("start", "joined"): self.live[out] = True
        if what == "stop": self.live.pop(out, None)
        try: self.tell(out, what, time.time() if at is None else at, path or "")
        except Exception as e: print(f"   (obs: {type(e).__name__}: {e})")

    def _loop(self):
        while True:
            if not self.wanted():
                self.words, self.linked = "Off.", False; time.sleep(1.0); continue
            obs = None
            try:
                s = server()
                if s is None: self.words = "I can't find OBS on this computer."; time.sleep(RETRY); continue
                if not s["on"]: self.words = "OBS's connection is off. In OBS: Tools, WebSocket Server Settings, tick Enable WebSocket server, OK."
                obs = Obs(s["port"], s["password"]); self._run(obs)
            except (OSError, ValueError, KeyError, TypeError, struct.error) as e:
                why = str(e) if isinstance(e, Closed) else ""
                if self.linked: self.lost_at = time.monotonic(); print(f"   (obs: the link ended{': ' + why if why else ''})")
                elif s and s["on"]: self.words = why + "." if why else "OBS isn't running. I'll connect when it is."
                self.linked = False
            finally:
                if obs: obs.close()
            if self.live and self.lost_at and time.monotonic() - self.lost_at > GONE:         # it crashed or was closed: those recordings have ended
                for out in list(self.live): self._say(out, "stop", time.time() - (time.monotonic() - self.lost_at))
            time.sleep(1.0 if self.live else RETRY)

    def _run(self, obs):
        self.linked = True; self.words = "Connected to OBS."; self._look(obs, True); asked = time.monotonic()
        try: self.folder = (obs.ask("GetRecordDirectory") or {}).get("recordDirectory") or self.folder
        except Closed: raise
        self.lost_at = 0.0
        while self.wanted():
            got = obs.next(1.0)
            if got:
                at, d = got; kind = d.get("eventType"); x = d.get("eventData") or {}
                what = STATES.get(x.get("outputState")); out = {"RecordStateChanged": "record", "StreamStateChanged": "stream"}.get(kind)
                if out and what:
                    self._say(out, what, at, x.get("outputPath"))
                elif kind == "RecordFileChanged": self._say("record", "file", at, x.get("newOutputPath"))
            if time.monotonic() - asked > ASK_EVERY: self._look(obs); asked = time.monotonic()       # also finds out that OBS has gone quiet

    def _time(self, obs, out):
        r = obs.ask("GetRecordStatus" if out == "record" else "GetStreamStatus"); return (r or {}), time.time()

    def _look(self, obs, first=False):
        """What is running, asked outright: for a recording begun before the link, and for news that was missed."""
        for out in ("record", "stream"):
            r, now = self._time(obs, out); active = bool(r.get("outputActive"))
            if active and out not in self.live:
                self._say(out, "joined", now - float(r.get("outputDuration") or 0) / 1000.0)
                if r.get("outputPaused"): self._say(out, "pause", now)
            elif not active and out in self.live: self._say(out, "stop", now)
