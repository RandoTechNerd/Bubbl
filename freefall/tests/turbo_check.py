"""Turbo ("JEV mode") without a real service: a fake OpenAI-style server on this PC stands in for Groq.
Checks key recognition, model picking, a rejected key, a quick question and the look-up summary. Run: python tests\\turbo_check.py"""
import json, os, sys, threading
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import turbo, lookup

class Fake(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def _send(self, code, obj):
        out = json.dumps(obj).encode(); self.send_response(code); self.send_header("Content-Length", str(len(out))); self.end_headers(); self.wfile.write(out)
    def do_GET(self):
        if self.headers.get("Authorization") != "Bearer gsk_good": return self._send(401, {"error": "bad key"})
        self._send(200, {"data": [{"id": "whisper-large-v3"}, {"id": "llama-3.3-70b-versatile"}, {"id": "llama-3.1-8b-instant"}, {"id": "nomic-embed"}]})
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        q = body["messages"][-1]["content"]
        self._send(200, {"choices": [{"message": {"content": "Everest is 8,849 metres tall." if "Everest" in q else "ok"}}], "usage": {"prompt_tokens": 10, "completion_tokens": 5}})

srv = ThreadingHTTPServer(("127.0.0.1", 0), Fake); threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{srv.server_address[1]}/v1"
turbo.PROVIDERS.insert(0, ("gsk_", "Groq", url, ["llama-3.3-70b", "llama"]))
saved = {}
fails = 0; total = 0
def check(name, ok):
    global fails, total
    total += 1; print(("PASS " if ok else "FAIL ") + name); fails += 0 if ok else 1

check("key shapes", turbo.provider_of("csk-123")[0] == "Cerebras" and turbo.provider_of("AIzaX")[0] == "Gemini" and turbo.provider_of("sk-or-v1")[0] == "OpenRouter"
      and turbo.provider_of("sk-ant-x")[0] == "Anthropic" and turbo.provider_of("sk-proj-x")[0] == "OpenAI" and turbo.provider_of("hello") is None)
ok, words = turbo.setup("gsk_bad", saved.update); check(f"rejected key says so ({words})", not ok and "not accept" in words)
ok, words = turbo.setup("gsk_good", saved.update); check(f"good key picks a chat model ({words})", ok and saved.get("turbo_model") == "llama-3.3-70b-versatile")
cfg = {"turbo": True, "turbo_url": saved["turbo_url"], "turbo_model": saved["turbo_model"], "ai": True}
turbo.key_in_use = lambda c=None: "gsk_good"
check("lane", turbo.lane(cfg)[:2] == (url, "llama-3.3-70b-versatile"))
check("off means off", turbo.lane(dict(cfg, turbo=False)) is None)
check("quick question", turbo.ask("say ok", cfg=cfg) == "ok")
check("short plain request suits turbo", turbo.suits("click the save button") and not turbo.suits("draft a reply to Dana and then send it"))
lookup.wikipedia = lambda q: ("Mount Everest", "Mount Everest is Earth's highest mountain above sea level.", "https://en.wikipedia.org/wiki/Mount_Everest", "")
lookup.duck = lambda q: None
a = lookup.answer("how tall is mount everest", ask=lambda p: turbo.ask(p, cfg=cfg))
check(f"look-up summed up by turbo ({a and a['text']})", a and a["text"] == "Everest is 8,849 metres tall." and "AI" in a["source"])
print(f"\n{total - fails} of {total} passed")
sys.exit(1 if fails else 0)
