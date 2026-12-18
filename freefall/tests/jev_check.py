"""JEV mode without a real service: a fake System One server on this PC answers like TypeSafe's Jev (flat) and like
Cloudflare (answers wrapped in "result"). Checks setup, picking a control, the for-me call and the confidence gate.
Run: python tests\\jev_check.py"""
import json, os, sys, threading
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import jev

class Fake(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def _send(self, code, obj):
        out = json.dumps(obj).encode(); self.send_response(code); self.send_header("Content-Length", str(len(out))); self.end_headers(); self.wfile.write(out)
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        good = "Bearer cf_good" if "/accounts/" in self.path else "Bearer ts_good"
        if self.headers.get("Authorization") != good:
            return self._send(401, {"errors": [{"message": "bad token"}]})
        body = body.get("input", body)
        answers = {}
        for qid, q in body["questions"].items():
            if q["type"] == "noul":
                answers[qid] = {"type": "noul", "noul": 0.1 if "talking to each other" in body["state"] or "pizza" in body["state"] else 0.92}
            else:
                opts = list(q["criteria"])
                pick = next((o for o in opts if "Export" in q["criteria"][o]), "none")
                answers[qid] = {"type": "choice", "choice": pick, "confidence": 0.93 if pick != "none" else 0.6, "probabilities": {o: (0.93 if o == pick else 0.07 / max(1, len(opts) - 1)) for o in opts}}
        res = {"model": "jev-1.14.0", "answers": answers, "usage": {"input_tokens": 40, "output_tokens": 5}}
        self._send(200, {"result": res, "success": True} if "/accounts/" in self.path else res)

srv = ThreadingHTTPServer(("127.0.0.1", 0), Fake); threading.Thread(target=srv.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{srv.server_address[1]}"
jev.TYPESAFE = base + "/v1/systemone"; jev.CF_RUN = base + "/client/v4/accounts/{acct}/ai/run"
jev.cloudflare_account = lambda token: "a" * 32 if token == "cf_good" else ""
fails = total = 0
def check(name, ok):
    global fails, total
    total += 1; print(("PASS " if ok else "FAIL ") + name); fails += 0 if ok else 1

saved = {}
ok, words = jev.setup("ts_good", saved.update); check(f"TypeSafe key ({words})", ok and saved["jev_provider"] == "typesafe")
saved = {}
ok, words = jev.setup("cf_good", saved.update); check(f"Cloudflare token finds its account ({words})", ok and saved["jev_provider"] == "cloudflare-clef" and saved["cf_account"] == "a" * 32)
ok, words = jev.setup("nope", {}.update); check("a bad key says so", not ok)
for prov, key in (("typesafe", "ts_good"), ("cloudflare-clef", "cf_good"), ("cloudflare-jev", "cf_good")):
    jev.config = lambda cfg=None, p=prov, k=key: (p, k, "a" * 32)
    els = [{"id": 1, "name": "File", "role": "menuitem", "rect": [0, 0, 9, 9]}, {"id": 2, "name": "Export PDF", "role": "button", "rect": [9, 0, 19, 9]},
           {"id": 3, "name": "Share", "role": "button", "rect": [19, 0, 29, 9]}]
    el, conf = jev.pick_control("click the thing that makes a pdf", els)
    check(f"{prov}: picks the control ({el and el['name']}, {conf:.2f})", el is not None and el["id"] == 2 and conf >= jev.sure({}))
    p = jev.for_me("open my downloads folder"); q = jev.for_me("we should order pizza tonight")
    check(f"{prov}: for me {p}, room talk {q}", p > 0.65 and q < 0.35)
el, conf = jev.pick_control("click the fizzbuzz", [{"id": 1, "name": "File", "role": "menuitem", "rect": [0, 0, 9, 9]}])
check("nothing fits: no pick", el is None)
print(f"\n{total - fails} of {total} passed")
sys.exit(1 if fails else 0)
