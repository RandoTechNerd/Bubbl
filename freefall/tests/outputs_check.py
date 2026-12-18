"""Output routing and the Jev / Clef compare, without real services: a fake Cloudflare on this PC answers for Jev
(typesafe/jev, wrapped in "input"), Clef (@cf/cloudflare/clef) and Clef flash (@cf/cloudflare/clef-flash), each with its
own pick, confidence and delay. Checks the rule table, the request shapes, the confidence gate and the compare.
Run: python tests\\outputs_check.py"""
import json, os, sys, threading, time
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import jev, outputs

seen = []
PICKS = {"jev": ("image", 0.91, 0.05), "clef": ("image", 0.82, 0.12), "clef-flash": ("answer", 0.55, 0.02)}
class Fake(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def _send(self, code, obj):
        out = json.dumps(obj).encode(); self.send_response(code); self.send_header("Content-Length", str(len(out))); self.end_headers(); self.wfile.write(out)
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.headers.get("Authorization") != "Bearer cf_good": return self._send(401, {"success": False, "errors": [{"code": 10000, "message": "Authentication error"}]})
        if self.path.endswith("/ai/run"):
            assert body["model"] == "typesafe/jev" and "input" in body; who = "jev"; inner = body["input"]
        elif self.path.endswith("/@cf/cloudflare/clef"):
            assert body["model"] == "clef"; who = "clef"; inner = body
        elif self.path.endswith("/@cf/cloudflare/clef-flash"):
            assert body["model"] == "clef-flash"; who = "clef-flash"; inner = body
        else: return self._send(404, {"errors": [{"message": "no route"}]})
        seen.append((who, self.path))
        q = inner["questions"]["pick"]; pick, conf, wait = PICKS[who]
        assert q["type"] == "choice" and set(q["criteria"]) == {"video", "image", "overlay", "window", "answer"}
        time.sleep(wait)
        probs = {k: (conf if k == pick else (1 - conf) / 3) for k in q["criteria"]}
        self._send(200, {"result": {"model": who, "answers": {"pick": {"type": "choice", "choice": pick, "probabilities": probs, "confidence": conf}}, "usage": {"input_tokens": 120, "output_tokens": 0}}, "success": True})

srv = ThreadingHTTPServer(("127.0.0.1", 0), Fake); threading.Thread(target=srv.serve_forever, daemon=True).start()
jev.CF_RUN = f"http://127.0.0.1:{srv.server_address[1]}" + "/client/v4/accounts/{acct}/ai/run"
cfg = {"jev_provider": "cloudflare-jev", "cf_account": "d" * 32, "jev": True, "ai": True}
jev._unprotect = lambda v: {"T": "cf_good", "BAD": "cf_bad"}.get(v, "")
cfg["cf_token"] = "T"
fails = total = 0
def check(name, ok):
    global fails, total
    total += 1; print(("PASS " if ok else "FAIL ") + name); fails += 0 if ok else 1

# 1. the rules alone (no model)
TABLE = {"draw an arrow on that button": "overlay", "circle the total": "overlay", "highlight the save button": "overlay", "show me where the export button is": "overlay",
         "put a label on the chart saying sales are up": "overlay", "draw a smiley on my screen": "overlay",
         "make me a picture of a fox": "image", "generate a logo for a bakery": "image", "turn my screen into a watercolour painting": "image",
         "make a video of a fox running through snow": "video", "animate that": "video", "turn my screen into a 5 second video": "video", "create an animation of a bouncing ball": "video",
         "open that in a window": "window", "show the weather in a separate window": "window", "pop it out": "window", "make a picture of a fox in a new window": "window",
         "what time is it in Tokyo": "answer", "click save": "answer", "open a new chrome window": "answer", "close this window": "answer", "make the lens a heart": "answer",
         "summarize this page": "answer", "send an email to Pat": "answer"}
for text, want in TABLE.items():
    got = outputs.decide(text, model=False)
    check(f"rule: {text} -> {want} (got {got['kind']}, {got['by']})", got["kind"] == want and got["sure"])
w = outputs.decide("make a picture of a fox in a new window", model=False); check("a window request keeps what goes in it", w["rest"] == "make a picture of a fox" and w["inner"] == "image")
check("overlay words as Bubbl's marks take them", outputs.to_overlay("draw an arrow on that button") == "point to that button" and outputs.to_overlay("put a red circle around the total") == "circle total")
check("ambiguous with no model: unsure, guessed", outputs.decide("draw a sunset over the ocean", model=False) == {**outputs.decide("draw a sunset over the ocean", model=False), "kind": "image", "sure": False})
check("a diagram is never guessed as a picture", outputs.decide("sketch a diagram of the water cycle", model=False)["kind"] == "answer")

CMP = {"compare Jev and Clef. Can you draw a sunset": "draw a sunset", "compare jeff and clef on draw a sunset": "draw a sunset",
       "Hey Bubbl, compare chef and cleff. Could you animate that?": "animate that", "Jev versus Clef: draw an arrow on that button": "draw an arrow on that button",
       "compare the models": "", "which model are you using": None, "compare these two documents": None, "draw a sunset": None, "run the model": None}
bad = [t for t, want in CMP.items() if (outputs.compare_request(t) or (None, None))[1] != want]
check(f"compare requests found loosely, the compare words never left in ({bad})", not bad)

# 2. the decision model decides the ones the rules can't
d = outputs.decide("draw a sunset over the ocean", cfg=cfg); check(f"Jev on Cloudflare decides ({d['by']}, {d['conf']})", d["kind"] == "image" and d["sure"] and d["by"] == "model: cloudflare-jev")
check("Jev's request went to /ai/run with model typesafe/jev in the body", seen[-1][0] == "jev" and seen[-1][1].endswith("/ai/run"))
low = dict(cfg, jev_provider="cloudflare-clef-flash"); d = outputs.decide("show me the planets", cfg=low)
check(f"low confidence falls back to the rules' guess ({d['by']})", not d["sure"] and d["kind"] == "answer" and "clef-flash" in d["by"])
d = outputs.decide("draw a sunset over the ocean", cfg=dict(cfg, cf_token="BAD")); check(f"a refused token falls back ({d['by']})", not d["sure"])
check("a sure rule never calls a model", (lambda n: (outputs.decide("click save", cfg=cfg), len(seen) == n)[1])(len(seen)))

# 3. compare: the same question to every model at once
t0 = time.perf_counter(); rows = outputs.compare("draw a sunset over the ocean", cfg=cfg); took = time.perf_counter() - t0
by = {r["provider"]: r for r in rows}
check("compare: Jev picks image at 91%", by["cloudflare-jev"]["kind"] == "image" and abs(by["cloudflare-jev"]["conf"] - 0.91) < 1e-6)
check("compare: Clef picks image at 82%", by["cloudflare-clef"]["kind"] == "image" and abs(by["cloudflare-clef"]["conf"] - 0.82) < 1e-6)
check("compare: Clef flash picks answer at 55%", by["cloudflare-clef-flash"]["kind"] == "answer")
check(f"compare: latency measured per model (jev {by['cloudflare-jev']['ms']:.0f} ms, clef {by['cloudflare-clef']['ms']:.0f} ms)", by["cloudflare-clef"]["ms"] > by["cloudflare-jev"]["ms"] > 0)
check(f"compare: run side by side, not one after another ({took:.2f} s)", took < 0.12 + 0.05 + 0.02 + 0.15)
check("compare: TypeSafe direct says it is not set up", by["typesafe"]["kind"] is None and "not set up" in by["typesafe"]["error"])
print(outputs.compare_text("draw a sunset over the ocean", rows))
print(f"\n{total - fails} of {total} passed"); sys.exit(1 if fails else 0)
