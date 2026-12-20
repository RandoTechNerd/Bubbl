"""What Bubbl keeps and sends (2026-12-19), checked without a microphone or the internet:

  1. AI mode, with a model "connected" (a local address; every web call is caught and recorded, none goes out): a
     private sentence said in the room without the name, and chatter while it is awake, never appear in anything sent
     to the model, even when a real request then goes to it.
  2. Basic mode: the same script makes no network call at all (none to the internet, none to a model).
  3. The room buffer (APPDATA\\Bubbl\\recent): kept an hour, then deleted (a pretend clock), and Clear empties it.

The listening loop is the real one; a stand-in listener "hears" the script; practice mode, so nothing is done on the
screen; its own lens off screen on a test port.
Run: python tests\\privacy_check.py
"""
import json, os, queue, subprocess, sys, tempfile, threading, time
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
SECRET = "lighthouse"


def run_loop(mode):
    sys.path.insert(0, ROOT); os.chdir(ROOT)
    appdata = tempfile.mkdtemp(prefix=f"bubbl_priv_{mode}_"); os.makedirs(os.path.join(appdata, "Bubbl"), exist_ok=True)
    os.environ.update(APPDATA=appdata, FREEFALL_PORT=os.environ.get("PRIV_PORT", "47949" if mode == "ai" else "47951"), FREEFALL_INSTANCE=f".priv{mode}",
                      QT_QPA_PLATFORM="offscreen", BUBBL_TEST_SYSTEM_OFF="1")
    cfg = {"setup_done": True, "welcomed": True, "speak": False, "awake_minutes": 5, "ai": mode == "ai"}
    if mode == "ai":
        cfg.update(brain_url="http://127.0.0.1:9/v1", brain_model="stub-model")
    json.dump(cfg, open(os.path.join(appdata, "Bubbl", "settings.json"), "w"))
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sent, outside = [], []                    # every web call's body (caught, never sent), and any connection off this PC
    import socket, urllib.request
    real_connect = socket.socket.connect
    def connect(self, addr, *a, **k):
        host = addr[0] if isinstance(addr, tuple) else str(addr)
        if host not in ("127.0.0.1", "::1", "localhost"):
            outside.append(host); raise OSError("no internet in this check")
        return real_connect(self, addr, *a, **k)
    socket.socket.connect = connect
    def body_of(x):
        try: return x.decode("utf-8", "replace") if isinstance(x, (bytes, bytearray)) else str(x)
        except Exception: return repr(x)
    real_open = urllib.request.OpenerDirector.open
    def opener(self, url, data=None, *a, **k):
        u = url if isinstance(url, str) else url.full_url; d = data if data is not None else getattr(url, "data", None)
        if not str(u).startswith(("http://127.0.0.1:47", "http://localhost:47")):
            sent.append((str(u), body_of(d or b""))); raise OSError("caught by the check")
        return real_open(self, url, data, *a, **k)
    urllib.request.OpenerDirector.open = opener
    try:
        import httpx
        real_send = httpx.Client.send
        def hsend(self, request, *a, **k):
            sent.append((str(request.url), body_of(request.content))); raise httpx.ConnectError("caught by the check")
        httpx.Client.send = hsend
    except Exception:
        pass
    import freefall, voice
    class FakeListener:
        def __init__(self, *a, **k):
            self.heard = queue.Queue(); self.busy = threading.Event(); self.stop = threading.Event(); self.muted = threading.Event(); self.off = threading.Event()
            self.timing = None; self.early_last = True
        def start(self):
            def feed():
                time.sleep(2.5)
                for text, wait in ((f"My secret plan is the blue {SECRET} on Tuesday.", 1.6), ("Hey Bubbl, what time is it?", 2.0),
                                   (f"Honestly the {SECRET} thing stays between us, okay?", 1.6),
                                   ("Hey Bubbl, write a short poem about the ocean.", 8.0), ("Hey Bubbl, goodbye", 0.5)):
                    self.heard.put(text); time.sleep(wait)
            threading.Thread(target=feed, daemon=True).start()
        def next(self, timeout=None):
            try: return self.heard.get(timeout=timeout)
            except queue.Empty: return None
    voice.Listener = FakeListener; voice.Whisper = lambda *a, **k: None
    sys.argv = ["freefall.py", "--quiet", "--dry-run", "--no-setup"]
    try:
        freefall.main()
    except SystemExit:
        pass
    to_model = [s for s in sent if "/v1" in s[0] or "anthropic" in s[0] or "openai" in s[0]]
    print("RESULT " + json.dumps({"sent": len(sent), "to_model": len(to_model), "secret_sent": any(SECRET in b.lower() for _, b in sent),
                                  "outside": sorted(set(outside)), "hosts": sorted({u.split('/')[2] for u, _ in sent if '//' in u})}))
    sys.stdout.flush(); os._exit(0)


def main():
    fails = []
    def check(name, ok, extra=""):
        print(("PASS " if ok else "FAIL ") + name + (f"  [{extra}]" if extra else "")); ok or fails.append(name)
    out = {}
    for mode in ("ai", "basic"):
        r = subprocess.run([sys.executable, __file__, "--loop", mode], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=240)
        line = next((l for l in r.stdout.splitlines() if l.startswith("RESULT ")), None)
        out[mode] = json.loads(line[7:]) if line else {"error": (r.stdout + r.stderr)[-400:]}
    ai, basic = out["ai"], out["basic"]
    check("AI mode: the real request went to the model (the stand-in caught it)", ai.get("to_model", 0) >= 1, str(ai))
    check("AI mode: speech in the room without the name, and chatter while awake, never reach the model", ai.get("secret_sent") is False, str(ai))
    check("basic mode: no network call at all, to a model or the internet", basic.get("sent") == 0 and basic.get("outside") == [], str(basic))
    # the room buffer: an hour, then gone
    sys.path.insert(0, ROOT); appdata = tempfile.mkdtemp(prefix="bubbl_recent_"); os.makedirs(os.path.join(appdata, "Bubbl"), exist_ok=True)
    os.environ["APPDATA"] = appdata; os.chdir(ROOT)
    import numpy as np
    import freefall as ff, heardlog
    ff.SETTINGS_FILE = os.path.join(appdata, "Bubbl", "settings.json"); heardlog.ff.SETTINGS_FILE = ff.SETTINGS_FILE
    t = 1_900_000_000.0; tone = (np.sin(np.linspace(0, 200, 8000)) * 0.02).astype("float32")
    heardlog.keep_recent("said 70 minutes ago", tone, False, now=t - 4200)
    heardlog.keep_recent("said 59 minutes ago", tone, False, now=t - 3540)
    heardlog.keep_recent("Hey Bubbl, said just now", tone, True, now=t - 5)
    d = heardlog.recent_dir(); before = sorted(n for n in os.listdir(d) if n.endswith(".wav"))
    gone = heardlog.prune_recent(now=t)
    rows = [json.loads(l) for l in open(os.path.join(d, "recent.jsonl"), encoding="utf-8")]; wavs = sorted(n for n in os.listdir(d) if n.endswith(".wav"))
    check("the room buffer: over an hour old is deleted (words and sound), the rest stays", gone == 1 and [r["text"] for r in rows] == ["said 59 minutes ago", "Hey Bubbl, said just now"] and len(before) == 3 and len(wavs) == 2)
    check("the room buffer lives on this PC, in Bubbl's own folder", d.startswith(appdata) and d.endswith("recent"))
    heardlog.clear_recent()
    check("Clear recent audio now: nothing left", os.listdir(d) == [])
    # dev pictures: the ones Bubbl wrote go after an hour; anything else in the folder is left alone
    ff.SESSIONS = os.path.join(appdata, "sessions"); heardlog.ff.SESSIONS = ff.SESSIONS; day = os.path.join(ff.SESSIONS, "2026-12-20"); os.makedirs(day, exist_ok=True)
    old_mine, new_mine, kept = (os.path.join(day, n) for n in ("040000_1_before.jpg", "050000_1_before.jpg", "043743_1_before.jpg"))
    for f in (old_mine, new_mine, kept): open(f, "wb").write(b"jpg")
    heardlog.note_pictures([old_mine], now=t - 4000); heardlog.note_pictures([new_mine], now=t - 100)
    gone = heardlog.prune_pictures(now=t)
    check("dev pictures Bubbl wrote over an hour ago are deleted; newer ones stay", gone == 1 and not os.path.exists(old_mine) and os.path.exists(new_mine))
    check("a picture Bubbl did not list (kept on purpose) is never deleted", os.path.exists(kept))
    hits = [x for x in ("*gemini.env.txt - Notepad", ".env - Visual Studio Code", "api_keys.json - Notepad", "passwords.txt - Notepad", "Bitwarden") if heardlog.SECRET_TITLE.search(x)]
    miss = [x for x in ("Claude", "Who's using Chrome?", "Notes.txt - Notepad", "YouTube - Google Chrome") if heardlog.SECRET_TITLE.search(x)]
    check("a window that looks like it holds keys or passwords is not pictured", len(hits) == 5 and not miss, f"{hits} {miss}")
    print("ALL PASS" if not fails else "FAILED: " + "; ".join(fails))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--loop":
        run_loop(sys.argv[2])
    else:
        main()
