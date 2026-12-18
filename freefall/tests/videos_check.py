"""Videos without a real Google: a fake Interactions API on this PC. Checks the availability test (nothing made or charged),
making a video from words (inline base64 in steps[]), from a picture (the input becomes an image + text list), a files
uri answer, the progress callback, the paid-tier refusals, the price, and the phrases.
Run: python tests\\videos_check.py"""
import base64, json, os, sys, tempfile, threading, time
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PIL import Image
import images, videos

MP4 = b"\x00\x00\x00\x18ftypmp42" + b"fake-video-bytes" * 64
mode = {"models": ["gemini-omni-1.1-flash", "gemini-omni-1.2-flash", "gemini-nano-banana-3"], "post": "inline", "wait": 0.0}
seen = {}
class Fake(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def _send(self, code, obj, raw=None):
        out = raw if raw is not None else json.dumps(obj).encode(); self.send_response(code); self.send_header("Content-Length", str(len(out))); self.end_headers(); self.wfile.write(out)
    def do_GET(self):
        if self.headers.get("x-goog-api-key") != "AQ.good": return self._send(400, {"error": {"message": "API key not valid"}})
        if "/files/" in self.path:
            seen["download"] = self.path; return self._send(200, None, MP4)
        self._send(200, {"models": [{"name": "models/" + n, "supportedGenerationMethods": ["generateContent"]} for n in mode["models"]]})
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"]))); seen["body"] = body
        fmt = body["response_format"]
        if int(fmt["duration"].rstrip("s")) > 15: return self._send(400, {"error": {"message": f"Requested video duration {fmt['duration']} exceeds the maximum allowed 15s", "code": "invalid_request"}})
        if mode["post"] == "unpaid": return self._send(403, {"error": {"message": "Gemini Omni Flash is only available on the paid tier."}})
        if mode["post"] == "quota": return self._send(429, {"error": {"message": "Quota exceeded for video generation."}})
        time.sleep(mode["wait"])
        if mode["post"] == "uri": return self._send(200, {"output_video": {"uri": f"http://127.0.0.1:{srv.server_address[1]}/v1beta/files/abc:download?alt=media"}})
        self._send(200, {"id": "i1", "steps": [{"type": "thought"}, {"type": "model_output", "content": [{"type": "video", "mime_type": "video/mp4", "data": base64.b64encode(MP4).decode()}]}]})

srv = ThreadingHTTPServer(("127.0.0.1", 0), Fake); threading.Thread(target=srv.serve_forever, daemon=True).start()
videos.API = images.API = f"http://127.0.0.1:{srv.server_address[1]}/v1beta"; videos.OUT = tempfile.mkdtemp()
videos.key = lambda cfg=None: "AQ.good"
fails = total = 0
def check(name, ok):
    global fails, total
    total += 1; print(("PASS " if ok else "FAIL ") + name); fails += 0 if ok else 1

check("picks the newest Omni model", videos.pick_model("AQ.good") == "gemini-omni-1.2-flash")
ok, words = videos.check("AQ.good"); check(f"available: the length probe ({words[:60]})", ok and seen["body"]["response_format"]["duration"] == "99s")
mode["post"] = "unpaid"; ok, words = videos.check("AQ.good"); check(f"probe stops at the length check before billing ({words[:50]})", ok)
mode["models"] = ["gemini-nano-banana-3"]; ok, words = videos.check("AQ.good"); check(f"no video model on the key: says paid tier ({words[:60]})", not ok and "paid tier" in words)
mode["models"] = ["gemini-omni-1.2-flash"]
p, why = videos.make("a fox in snow", seconds=5); check(f"an unpaid key is explained ({why[:60]})", p is None and "paid tier" in why)
mode["post"] = "quota"; p, why = videos.make("a fox in snow", seconds=5); check("no quota is explained", p is None and "quota" in why)
mode["post"] = "inline"; mode["wait"] = 6.0; ticks = []
p, why = videos.make("make a video of a fox running through snow", seconds=5, aspect="9:16", resolution="360p", progress=ticks.append)
check(f"makes a video from words ({why})", p and open(p, "rb").read() == MP4 and p.endswith(".mp4"))
f = seen["body"]["response_format"]; check("asks for the length, shape and size said", f == {"type": "video", "aspect_ratio": "9:16", "resolution": "360p", "duration": "5s"} and isinstance(seen["body"]["input"], str))
check(f"progress while it waits ({len(ticks)} ticks)", len(ticks) >= 1)
mode["wait"] = 0.0
ref = os.path.join(tempfile.mkdtemp(), "ref.png"); Image.new("RGB", (640, 360), (30, 90, 200)).save(ref)
p, _ = videos.make(videos.ref_prompt("animate that", "last"), ref=ref, seconds=8)
inp = seen["body"]["input"]; check("a picture goes first, as image + text", p and isinstance(inp, list) and inp[0]["type"] == "image" and inp[0]["mime_type"] in ("image/jpeg", "image/png") and inp[1]["type"] == "text" and "picture you made" in inp[1]["text"])
mode["post"] = "uri"; p, _ = videos.make("waves", seconds=3); check("a files uri answer is downloaded with the key", p and open(p, "rb").read() == MP4 and "alt=media" in seen["download"])
check("price: 8 s at 720p is about 56 cents", videos.price_words(8, "720p") == "about 56 cents" and videos.price_words(15, "4k") == "about $3.13")
P = {"make a video of a fox running through snow": (True, ""), "animate that": (True, "last"), "turn my screen into a video": (True, "screen"), "make a clip from my webcam of me waving": (True, "camera"),
     "turn this file into a short clip": (True, "file"), "bring it to life": (True, "last"), "make the video bigger": (False, ""), "play the video": (False, ""), "make a picture of a fox": (False, "")}
bad = [t for t, (w, s) in P.items() if videos.wanted(t) != w or (w and videos.source(t) != s)]
check(f"phrases {bad}", not bad)
check("settings from the words", videos.settings_from("make me a 5 second vertical video") == (5, "9:16", "720p") and videos.settings_from("a 30 second 4k video") == (15, "16:9", "4k"))
print(f"\n{total - fails} of {total} passed"); sys.exit(1 if fails else 0)
