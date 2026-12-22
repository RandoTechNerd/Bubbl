"""A pretend Anthropic service on this computer, for the checks: which models it has, what it refuses, how slow or broken it is.
It speaks the real service's format, so the real `anthropic` library talks to it when that is installed; without it, a few
lines here stand in for the library as well (the same errors by the same names, over real HTTP). Nothing leaves this computer."""
import json, os, sys, threading, time, types
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler


class Service:
    """The pretend service. Change its settings between requests; `calls` is what it was asked."""
    def __init__(self):
        self.reset()
        outer = self
        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            def log_message(self, *a): pass
            def send(self, code, obj, raw=None):
                out = raw if raw is not None else json.dumps(obj).encode()
                try:
                    self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(out))); self.send_header("x-should-retry", "false"); self.end_headers()
                    if raw is not None and outer.list_mode == "trickle":
                        for b in out: self.wfile.write(bytes([b])); self.wfile.flush(); time.sleep(0.25)
                    else: self.wfile.write(out)
                except OSError: pass
            def error(self, code, kind, words): self.send(code, {"type": "error", "error": {"type": kind, "message": words}, "request_id": "req_test"})
            def key_ok(self):
                if (self.headers.get("x-api-key") or self.headers.get("Authorization", "").replace("Bearer ", "")) == "wrong":
                    self.error(401, "authentication_error", "invalid x-api-key"); return False
                return True
            def do_GET(self):
                p = self.path.split("?")[0]; outer.calls.append(("GET", p, None))
                if not self.key_ok(): return
                if p == "/v1/models":
                    if outer.list_mode == "slow": time.sleep(30); return
                    if outer.list_mode == "500": return self.error(500, "api_error", "oops")
                    if outer.list_mode == "broken": return self.send(200, None, b'{"data": [{"id": "claude-op')
                    if outer.list_mode == "nonsense": return self.send(200, {"data": [{"id": "../../etc"}, {"id": ""}], "has_more": False, "first_id": None, "last_id": None})
                    rows = {"data": [self.card(m) for m in outer.models], "has_more": False, "first_id": None, "last_id": None}
                    return self.send(200, rows, json.dumps(rows).encode() if outer.list_mode == "trickle" else None)
                m = p.rsplit("/", 1)[-1]
                return self.send(200, self.card(m)) if m in outer.models else self.error(404, "not_found_error", f"model: {m}")
            def card(self, m):
                fam = m.split("-")[1]
                return {"type": "model", "id": m, "display_name": "Claude " + fam.title() + " " + ".".join(m.split("-")[2:]), "line": fam, "created_at": "2026-12-21T00:00:00Z", "max_input_tokens": 1000000, "max_tokens": outer.most}
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"]))); outer.calls.append(("POST", self.path.split("?")[0], body))
                if not self.key_ok(): return
                if outer.fail: return self.error(*outer.fail)
                m = body["model"]
                if m not in outer.models: return self.error(404, "not_found_error", f"model: {m}")
                if m in outer.closed: return self.error(400, "invalid_request_error", "In order to access this model, your organization or workspace must have data retention enabled.")
                for k, words in outer.refuses.get(m, {}).items():
                    if k in body: return self.error(400, "invalid_request_error", words)
                # What the real ones refuse on Opus 5.6 (Anthropic's docs, read 2026-12-21): a Bubbl that sends any of these is broken.
                bad = [k for k in ("temperature", "top_p", "top_k") if k in body] + (["tool_choice"] if (body.get("tool_choice") or {}).get("type") in ("any", "tool") else []) \
                    + (["thinking"] if (body.get("thinking") or {}).get("type") in ("disabled", "enabled", "between_tools") else []) + (["prefill"] if body["messages"][-1]["role"] == "assistant" else []) \
                    + (["fallbacks"] if "fallbacks" in body and "haiku" in m else [])
                if bad: return self.error(400, "invalid_request_error", f"{bad[0]}: not supported for this model")
                step = outer.script.pop(0) if outer.script else {"text": "Done."}
                content = [{"type": "thinking", "thinking": "", "signature": "sig"}] + ([{"type": "text", "text": step["text"], "citations": None}] if step.get("text") else [])
                content += [{"type": "tool_use", "id": f"toolu_{len(outer.calls)}_{i}", "name": n, "input": a} for i, (n, a) in enumerate(step.get("tools", []))]
                self.send(200, {"id": "msg_1", "type": "message", "role": "assistant", "model": step.get("by", m), "content": content, "stop_sequence": None,
                                "stop_reason": step.get("stop") or ("tool_use" if step.get("tools") else "end_turn"),
                                "usage": {"input_tokens": 1000, "cache_creation_input_tokens": step.get("written", 0), "cache_read_input_tokens": step.get("cached", 0), "output_tokens": 100}})
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H); self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def reset(self):
        self.models = ["claude-opus-5-6", "claude-opus-5-5", "claude-fable-5-2", "claude-sonnet-5-6", "claude-haiku-5-5"]
        self.closed, self.refuses, self.calls, self.script, self.list_mode, self.fail, self.most = set(), {}, [], [], "", None, 128000

    def asked(self): return [c[2]["model"] for c in self.calls if c[0] == "POST"]
    def bodies(self): return [c[2] for c in self.calls if c[0] == "POST"]


def library(url):
    """Point the real library at the pretend service; put the stand-in library in its place when it isn't installed."""
    os.environ["ANTHROPIC_BASE_URL"] = url
    try:
        import anthropic
        return "the real anthropic library " + str(getattr(anthropic, "__version__", ""))
    except ImportError:
        pass
    import http.client, urllib.parse
    mod = types.ModuleType("anthropic")
    class APIError(Exception): pass
    class APIConnectionError(APIError): pass
    class APITimeoutError(APIConnectionError): pass
    class APIStatusError(APIError):
        def __init__(self, words, code): super().__init__(words); self.status_code = code
    names = {400: "BadRequestError", 401: "AuthenticationError", 403: "PermissionDeniedError", 404: "NotFoundError", 422: "UnprocessableEntityError", 429: "RateLimitError", 529: "OverloadedError"}
    kinds = {c: type(n, (APIStatusError,), {}) for c, n in names.items()}; kinds[500] = type("InternalServerError", (APIStatusError,), {})
    def obj(x): return types.SimpleNamespace(**{k: obj(v) for k, v in x.items()}) if isinstance(x, dict) else [obj(v) for v in x] if isinstance(x, list) else x
    def plain(x): return {k: plain(v) for k, v in vars(x).items()} if isinstance(x, types.SimpleNamespace) else [plain(v) for v in x] if isinstance(x, (list, tuple)) else {k: plain(v) for k, v in x.items()} if isinstance(x, dict) else x
    class Anthropic:
        def __init__(self, api_key=None, timeout=600.0, max_retries=2, **k):
            self.key, self.timeout = api_key or os.environ.get("ANTHROPIC_API_KEY", ""), timeout
            self.messages = types.SimpleNamespace(create=self._create)
            self.beta = types.SimpleNamespace(messages=types.SimpleNamespace(create=lambda betas=(), **kw: self._create(**kw)))
            self.models = types.SimpleNamespace(list=lambda limit=20: iter(obj([dict(m, input={}) and m for m in self._ask("GET", "/v1/models")["data"]])), retrieve=lambda m: obj(self._ask("GET", "/v1/models/" + m)))
        def _create(self, **kw):
            got = self._ask("POST", "/v1/messages", plain(kw)); r = obj(got)
            for a, b in zip(r.content, got["content"]):
                if b["type"] == "tool_use": a.input = b["input"]
            return r
        def _ask(self, how, path, body=None):
            u = urllib.parse.urlsplit(os.environ["ANTHROPIC_BASE_URL"]); c = http.client.HTTPConnection(u.hostname, u.port, timeout=self.timeout)
            try:
                c.request(how, path, json.dumps(body) if body else None, {"x-api-key": self.key}); r = c.getresponse(); out = r.read()
            except TimeoutError: raise APITimeoutError("Request timed out.") from None
            except OSError as e: raise APIConnectionError("Connection error.") from e
            finally: c.close()
            got = json.loads(out)
            if r.status >= 400: raise kinds.get(r.status, kinds[500])(f"Error code: {r.status} - {got}", r.status)
            return got
    mod.Anthropic = Anthropic
    for k in (APIError, APIConnectionError, APITimeoutError, APIStatusError, *kinds.values()): setattr(mod, k.__name__, k)
    sys.modules["anthropic"] = mod
    return "a stand-in for the anthropic library (it isn't installed here)"
