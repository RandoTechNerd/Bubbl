"""New, missing, retired and awkward AI models (2026-12-21), against a pretend Anthropic service and a pretend OpenAI-style one on
this computer. Nothing leaves it, no key is needed, and everything saved goes to a temporary folder.
Run: python tests\\aimodels_check.py"""
import argparse, contextlib, io, json, os, random, subprocess, sys, tempfile, threading, time
if sys.platform != "win32": os.environ.setdefault("BUBBL_PLATFORM", "fake")      # the pretend computer (platforms/fake.py) off Windows
TMP = tempfile.mkdtemp(prefix="bubbl-models-"); os.makedirs(os.path.join(TMP, "Bubbl")); os.environ["APPDATA"] = TMP
for k in [k for k in os.environ if k.endswith("_API_KEY") or k.startswith("ANTHROPIC_")]: del os.environ[k]
for k in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"): os.environ.pop(k, None)
os.environ["NO_PROXY"] = "*"
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path[:0] = [ROOT, HERE]; sys.path.append(os.path.dirname(ROOT)); os.chdir(ROOT)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import claude_standin
S = claude_standin.Service(); print("Using", claude_standin.library(S.url))
import freefall, aimodels, brain, brainlink, hands, screen, turbo, usage, zoomer

shown, tags, said, clicks = [], [], [], []
for n in dir(zoomer):
    if not n.startswith("_") and callable(getattr(zoomer, n)): setattr(zoomer, n, lambda *a, **k: {"ok": True})
zoomer.bubble = lambda text="", *a, **k: (shown.append(text), {"ok": True})[1]; zoomer.tag = lambda text, *a, **k: (tags.append(text), {"ok": True})[1]
for n in ("press", "type_text", "click", "right_click", "double_click", "scroll", "glide_to", "paste_text", "move_like_a_hand"):
    if hasattr(hands, n): setattr(hands, n, lambda *a, _n=n, **k: clicks.append(_n))
screen.activate = lambda *a, **k: True; freefall.unprotect = lambda h: h; freefall.window_words = lambda h: []
BUTTONS = [{"id": 0, "role": "button", "name": "Save", "rect": (0, 0, 90, 30), "value": ""}, {"id": 1, "role": "button", "name": "Export", "rect": (0, 40, 90, 70), "value": ""}]

fails, total = [], [0]
def check(name, ok, extra=""):
    total[0] += 1; print(("PASS " if ok else "FAIL ") + name + (f"  [{str(extra)[:600]}]" if extra and not ok else "")); ok or fails.append(name)

def settle():
    for t in threading.enumerate():
        if t.name == "models": t.join(10)

def fresh(**cfg):
    """A new person: empty folder, the pretend service as it comes, and these settings."""
    settle()
    for f in os.listdir(os.path.join(TMP, "Bubbl")):
        try: os.remove(os.path.join(TMP, "Bubbl", f))
        except FileNotFoundError: pass                            # a half-written file that a thread put in its place meanwhile
    S.reset(); aimodels._MEM.update(at=None, path=None, data={}); aimodels._NOTICE.update(text="", at=0.0); brain._CLAUDE.clear(); brain.NO_TOOLS.clear(); brainlink.retry_at[0] = 0.0
    os.environ["ANTHROPIC_BASE_URL"] = S.url
    os.environ["ANTHROPIC_API_KEY"] = "stand-in-key"
    cfg = {"ai": True, "claude_key": "stand-in-key", "key_ok": True, "setup_done": True, "welcomed": True, **cfg}
    with open(freefall.SETTINGS_FILE, "w") as f: json.dump(cfg, f)
    for l in (shown, tags, said, clicks): l.clear()
    brain.used = {"in": 0, "out": 0, "model": ""}

def quiet(fn, *a, **k):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        try: got = fn(*a, **k)
        except Exception as e: got = e
    quiet.out = buf.getvalue(); return got

def know(): return quiet(aimodels.refresh, brain.claude(5.0, 0))
def ask(model="claude-opus-5-6", **k): return quiet(brain.ask_text, "hello", model, **k)
st = freefall.Steerer(argparse.Namespace(window=None, dry_run=False, yes=True, quiet=True, no_llm=False, model=None, model_given=False, brain_url=None, brain_model=None, brain_key_env=None,
                                         record=False, dev=False, ptt=False, no_open=False, vision=False), None, None)
st.say = lambda text, *a, **k: said.append(text); st.marks_words = lambda *a: False        # (it asks Windows where the screen ends)
def think(words="work out what this page is about and draft something about it", model=None):
    """The part of Bubbl that hands a request to a model, with two buttons on the screen."""
    st.args.model = model or freefall.load_settings().get("model") or brain.DEFAULT_MODEL; st.acted = False; st.yielded = False; st.unsure = False; st._careful = True; st.raw_heard = None
    keep = (screen.read, st.execute, st.window); screen.read = lambda *a, **k: [dict(b) for b in BUTTONS * 5]; did = []
    st.execute = lambda a, els: (did.append(a), "done")[1]; st.window = lambda *a: 4242
    think.t = time.monotonic()
    try: err = quiet(st.think_here, words)
    finally: screen.read, st.execute, st.window = keep
    think.t = time.monotonic() - think.t; think.did = did
    if isinstance(err, Exception): said.append(f"CRASH {type(err).__name__}: {err}")
    return " ".join(said)
def think_here(words):
    st.hwnd = 4242; return st.think(words, words, time.perf_counter(), False)
st.think_here = think_here; real_cli = brain.ask_cli; brain.ask_cli = lambda *a: None       # never the claude command on this computer

# ---------------------------------------------------------------- 1. Opus 5.6 is there
fresh(); ok, note = quiet(freefall.check_brain); check("Opus 5.6 is what a new person gets, and it is found", ok and note == "Claude Opus 5.6" and brain.DEFAULT_MODEL == "claude-opus-5-6", note)
fresh(); S.script = [{"text": "", "tools": [("find_controls", {"words": "export"})], "written": 7000}, {"tools": [("finish", {"say": "It exports the page."})], "cached": 7000}]
out = think(); b = S.bodies()
check("a request with tools, two steps, answered by Opus 5.6", "exports the page" in out and S.asked() == ["claude-opus-5-6"] * 2, (out, S.asked(), quiet.out))
check("what was said before goes back unchanged (Opus 5.6 refuses an edited conversation)", len(b) == 2 and b[1]["messages"][:1] == b[0]["messages"] and b[1]["system"] == b[0]["system"] and b[1]["tools"] == b[0]["tools"]
      and b[1]["messages"][1]["content"][0]["type"] == "thinking" and b[1]["messages"][1]["content"][0]["signature"] == "sig")
check("nothing Opus 5.6 refuses is sent; effort, caching and the safety net are", not {"temperature", "top_p", "top_k", "thinking", "tool_choice"} & set(b[0]) and b[0]["output_config"] == {"effort": "low"} and b[0]["cache_control"] and b[0]["fallbacks"] == "default")
want = (1000 * 4 + 7000 * 4 * 1.25 + 100 * 20 + 1000 * 4 + 7000 * 4 * 0.05 + 100 * 20) / 1e6
check("its cost comes from its own prices, cached words included", abs(freefall.load_usage()["last"]["cost"] - want) < 2e-5 and "about" in tags[-1], (freefall.load_usage()["last"], want, tags))
from PIL import Image
pic = os.path.join(TMP, "cup.png"); Image.new("RGB", (40, 40), "red").save(pic)
fresh(); S.script = [{"text": "a red cup; height 80 mm, width 60 mm, depth 60 mm"}, {"text": "// a cup\nconst h = 80;\nreturn cylinder({ r: 30, h });"}]
what = quiet(brain.describe_for_cad, pic); code = quiet(brain.write_cad, what, image=pic)
check("looking at a picture and writing BREPcode, on Opus 5.6", "red cup" in str(what) and "cylinder" in str(code) and S.asked() == ["claude-opus-5-6"] * 2 and all(any(p["type"] == "image" for p in x["messages"][0]["content"]) for x in S.bodies()), (what, code))
fresh(); S.script = [{"text": "// half", "stop": "max_tokens"}]; check("half a model is not kept", quiet(brain.write_cad, "a cup") is None)
fresh(); S.script = [{"text": "Fixed."}]; check("'fix that' asks Haiku, with room to think", quiet(brain.fix_text, "fixt") == "Fixed." and S.asked() == ["claude-haiku-5-5"] and S.bodies()[0]["max_tokens"] >= 2000)
fresh(); S.script = [{"tools": [("click", {"id": 0, "risky": False})], "stop": "max_tokens"}]; out = think(); check("a step cut off halfway is not carried out", "cut off" in out and not think.did, (out, think.did))
fresh(); S.script = [{"stop": "refusal"}]; out = think(); check("a declined request says so", "can't help with that one" in out, out)

# ---------------------------------------------------------------- 2. Opus 5.6 is not open to this key
fresh(); S.models.remove("claude-opus-5-6"); out = think()
check("5.6 missing: Opus 5.5 answers at once, and Bubbl says so once", S.asked() == ["claude-opus-5-6", "claude-opus-5-5"] and "Opus 5.6 isn't available with this key, so I'm using Opus 5.5." in out, (out, S.asked(), quiet.out))
check("the cost is Opus 5.5's", freefall.load_usage()["last"]["model"] == "claude-opus-5-5")
S.calls.clear(); said.clear(); out = think(); check("and next time it goes straight there, without saying it again", S.asked() == ["claude-opus-5-5"] and "isn't available" not in out, (out, S.asked()))
ok, note = quiet(freefall.check_brain); check("the connection check says which one is used", ok and "Opus 5.5" in note and "Opus 5.6 isn't available" in note, note)
check("the choice itself is left as it was", "model" not in freefall.load_settings())
fresh(); S.closed = {"claude-opus-5-6"}; out = think()
check("5.6 refuses this account (no data kept for 30 days): Opus 5.5 answers", S.asked()[-1] == "claude-opus-5-5" and "Done." in out and len(S.asked()) <= 4, (out, S.asked()))
S.calls.clear(); think(); check("and next time straight there", S.asked() == ["claude-opus-5-5"], S.asked())
check("nothing was wrongly noted about the settings", not aimodels._part("refuses"), aimodels.state())
fresh(); S.models.remove("claude-haiku-5-5"); ask("claude-haiku-5-5")
check("the quick model gone: the cheapest one that costs no more than the person's main model", S.asked() == ["claude-haiku-5-5", "claude-sonnet-5-6"], S.asked())
check("and it says that costs more", "That costs more a request." in aimodels.notice(), aimodels.notice())
fresh(model="claude-haiku-5-5"); S.models.remove("claude-haiku-5-5"); out = think()
check("Haiku chosen and gone: nothing dearer is used unasked, and it says what to say", S.asked() == ["claude-haiku-5-5"] and "Say use Sonnet 5.6 to switch" in out, (out, S.asked(), quiet.out[-300:]))

# ---------------------------------------------------------------- 3. a model from the future
fresh(model="claude-opus-5-5"); know(); quiet(freefall.offer_newer)
check("Opus 5.5 chosen: 5.6 is offered, with its price", shown and shown[-1] == "Opus 5.6 is out. It costs the same. Say: use Opus 5.6.", shown)
shown.clear(); quiet(freefall.offer_newer); check("only once, and nothing is switched", not shown and freefall.load_settings()["model"] == "claude-opus-5-5")
S.models.insert(0, "claude-opus-7"); S.models.insert(0, "claude-saga-1"); know(); quiet(freefall.offer_newer)
check("a made-up Opus 7: found on the list and offered, price not known", shown and shown[-1] == "Opus 7 is out. I don't know its price yet. Say: use Opus 7.", shown)
rows = aimodels.choices(freefall.load_settings()); check("both show in Settings, beside Opus 5.6 and the one chosen", {"claude-opus-7", "claude-saga-1", "claude-opus-5-6", "claude-opus-5-5"} <= {m for _, m in rows} and ("Opus 7 (new, price not known yet)", "claude-opus-7") in rows, rows)
think(); check("until asked, the chosen one is used", set(S.asked()) == {"claude-opus-5-5"})
quiet(st._route_which_model, "use opus 7", "use opus 7"); check("'use Opus 7' switches", freefall.load_settings()["model"] == "claude-opus-7" and "I don't know its price yet" in said[-1], said)
S.calls.clear(); said.clear(); tags.clear(); think()
check("it works, and the cost is said to be unknown, not guessed", S.asked() == ["claude-opus-7"] and tags and "price not known yet" in tags[-1] and freefall.load_usage()["last"]["cost"] is None, (tags, freefall.load_usage()["last"]))
said.clear(); quiet(st.handle, "token usage"); check("'token usage' counts it apart", "not counting 1 request whose price I don't know" in " ".join(said), said)
S.models.remove("claude-opus-7"); S.calls.clear(); said.clear(); out = think(); check("the future model goes away again: Opus 5.6", S.asked() == ["claude-opus-7", "claude-opus-5-6"] and "Opus 7 isn't available" in out, (S.asked(), out))
fresh(model_prices={"claude-opus-7": [6, 30]}); check("a price can be filled in by hand", aimodels.cost("claude-opus-7", 1_000_000) == 6.0)

# ---------------------------------------------------------------- 4. retired or renamed
for old, new in (("claude-opus-4-1", "claude-opus-5-6"), ("claude-opus-5-5", "claude-opus-5-6"), ("claude-sonnet-4-5-20250929", "claude-sonnet-5-6"), ("claude-fable-5-1", "claude-fable-5-2"), ("claude-3-opus-20240229", "claude-opus-5-6")):
    fresh(model=old); S.models = [m for m in S.models if m != old]; know(); out = think(); check(f"{old} retired: {new}", S.asked() == [old, new] and "Done." in out, (S.asked(), out))
random.seed(7); worst = []
for _ in range(3000):
    fresh_state = {"claude": {"models": [{"id": m} for m in random.sample(list(aimodels.KNOWN) + ["claude-opus-9", "claude-saga-1"], random.randint(0, 9))]}, "trouble": {m: {"why": "x", "at": time.time()} for m in random.sample(list(aimodels.KNOWN), 4)}}
    aimodels._MEM.update(at=None, path=aimodels.path(), data=fresh_state)
    if os.path.exists(aimodels.path()): os.remove(aimodels.path())
    m = random.choice(list(aimodels.KNOWN)); got = aimodels.stand_in(m)
    if got and (aimodels._dearer(got, m) or aimodels.price(got) is None or aimodels.trouble(got)): worst.append((m, got))
check("3,000 made-up situations: a stand-in never costs more, and its price is always known", not worst, worst[:3])

# ---------------------------------------------------------------- 5. a setting is refused
for key, words in (("output_config", "output_config.effort: this level is not supported on this model"), ("cache_control", "cache_control: Extra inputs are not permitted"), ("fallbacks", "Unexpected value(s) for the `anthropic-beta` header"), ("output_config", "Something about this request is not right")):
    fresh(); S.refuses = {"claude-opus-5-6": {key: words}}; out = think(); n = len(S.asked()); S.calls.clear(); out2 = think()
    check(f"{key} refused ({words[:30]}...): left out, same model, and remembered", "Done." in out and n == 2 and S.asked() == ["claude-opus-5-6"] and key not in S.bodies()[0], (out, n, S.asked(), quiet.out[-200:]))
fresh(); S.refuses = {m: {"messages": "messages: this request is broken"} for m in S.models}; got = quiet(aimodels.create, brain.claude(5.0, 0), "claude-opus-5-6", max_tokens=100, output_config={"effort": "low"}, messages=[{"role": "user", "content": "x"}])
check("a request every model refuses ends quickly, and no model is blamed", isinstance(got, Exception) and len(S.asked()) <= 4 and not aimodels._part("trouble") and not aimodels._part("refuses"), (got, S.asked(), aimodels.state()))
fresh(); S.most = 8000; know(); think(); check("a smaller limit on the length of answers is kept to", S.bodies()[-1]["max_tokens"] == 8000)

# ---------------------------------------------------------------- 6. no internet, a slow or broken list, a busy service
fresh(); os.environ["ANTHROPIC_BASE_URL"] = "http://127.0.0.1:9"; brain._CLAUDE.clear(); cli = []; brain.ask_cli = lambda *a: cli.append(a)
out = think(); check(f"no internet: said plainly in {think.t:.1f} s, nothing blamed on the model, the slow command not tried", "can't reach Claude" in out and think.t < 15 and not cli and not aimodels._part("trouble"), (out, cli))
ok, note = quiet(freefall.check_brain); check("the connection check says so and will look again", not ok and note == "could not reach Claude" and brainlink.retry_at[0] > 0, note)
os.environ["ANTHROPIC_BASE_URL"] = S.url; brainlink.retry_at[0] = time.monotonic() - 1; quiet(freefall.look_again); check("the internet is back: connected again by itself", freefall.load_settings()["key_ok"] is True and freefall.load_settings()["key_note"] == "Claude Opus 5.6")
for mode in ("slow", "broken", "nonsense", "500", "trickle"):
    fresh(); S.list_mode = mode; t0 = time.monotonic(); got = quiet(aimodels.refresh, brain.claude(2.0, 0), 1.5); t = time.monotonic() - t0; S.list_mode = mode; out = think()
    check(f"a list that is {mode}: given up on in {t:.1f} s, and requests still work", got is False and t < 3 and "Done." in out and S.asked() == ["claude-opus-5-6"] and len(aimodels.choices({})) == 4, (got, out))
fresh(); S.list_mode = "500"; ok, note = quiet(freefall.check_brain); check("no list, but the model answers: connected", ok and note == "Claude Opus 5.6", note)
for code, words in ((529, "busy"), (429, "limit"), (401, "did not accept the key"), (402, "out of credit")):
    fresh(); S.fail = (code, "error", "no"); t0 = time.monotonic(); out = think(); check(f"error {code}: said plainly, no other model tried", words in out and set(S.asked()) == {"claude-opus-5-6"} and not aimodels._part("trouble"), (out, S.asked()))
brain.ask_cli = lambda *a: None

# ---------------------------------------------------------------- 7. no key, basic mode, a wrong key
fresh(claude_key=""); del os.environ["ANTHROPIC_API_KEY"]; got = quiet(freefall.check_brain); quiet(freefall.look_again); check("no key: nobody is asked anything", got == (False, "no key") and not S.calls, (got, S.calls))
fresh(ai=False); quiet(freefall.look_again); time.sleep(0.3); check("basic mode: nobody is asked anything", not S.calls, S.calls)
fresh(claude_key="wrong"); ok, note = quiet(freefall.check_brain); check("a wrong key: said, and it is not taken for a missing model", (ok, note) == (False, "the key was not accepted") and not aimodels._part("trouble"), note)
fresh(); quiet(freefall.look_again); time.sleep(0.6); n = len(S.calls); quiet(freefall.look_again); time.sleep(0.3); check("the list is read once a day", n == 1 and len(S.calls) == 1, S.calls)
fresh(); quiet(freefall.check_brain); time.sleep(0.5); txt = open(aimodels.path()).read(); check("no key is ever written with the lists", "stand-in-key" not in txt and "claude-opus-5-6" in txt)

# ---------------------------------------------------------------- 8. by voice
fresh(); know()
for words, got in (("use opus 5.6", "already"), ("use opus five point five", "claude-opus-5-5"), ("switch to claude opus 5.6", "claude-opus-5-6"), ("use sonnet", "claude-sonnet-5-6"), ("change the model to fable", "claude-fable-5-2"), ("use the newest model", "already"),
                   ("go back to opus", "claude-opus-5-6"), ("use opus 9", "don't see Opus 9"), ("what ai models can you use", "With Claude I can use")):
    said.clear(); quiet(st.handle, words); settle(); have = " ".join(said); check(f"'{words}'", (freefall.load_settings().get("model") == got) if got.startswith("claude-") else got in have, (have, freefall.load_settings().get("model")))
quiet(st.handle, "use fable"); check("a dearer one, asked for by name: switched, and its price said", "It costs more: $8 in and $40 out per million tokens." in said[-1], said)
import screen; windows_, screen.list_windows = screen.list_windows, lambda *a, **k: [(4242, "Restore pages?")]
settle(); said.clear(); quiet(st.handle, "go back to opus"); settle(); check("...and an open window whose name sounds a little like the model is not taken for it", freefall.load_settings().get("model") == "claude-opus-5-6" and "Restore" not in " ".join(said), said)
screen.list_windows = windows_
for words in ("switch to claude", "make a model of a phone stand", "change the model to blue", "use the model from yesterday", "what models do you have", "use the mouse", "open the haiku file", "write a haiku", "switch to chrome"):
    check(f"'{words}' is not about AI models", aimodels.wanted(words) is None or quiet(st._route_which_model, words, words) is freefall.NOT_MINE)

# ---------------------------------------------------------------- 9. the claude command
fresh(); runs = []; real_run, real_which = subprocess.run, brain.shutil.which; brain.shutil.which = lambda n: "claude"
def pretend(args, **k):
    m = args[args.index("--model") + 1]; runs.append(m); bad = m not in pretend.has
    return argparse.Namespace(stdout=json.dumps({"is_error": bad, "result": "There's an issue with the selected model" if bad else "[]"}))
brain.subprocess.run = pretend
pretend.has = {"claude-opus-5-6"}; brain.ask_cli = real_cli; got = quiet(brain.ask_cli, "x"); check("the claude command knows 5.6: asked once", got == "[]" and runs == ["claude-opus-5-6"], runs)
runs.clear(); pretend.has = {"opus"}; got = quiet(brain.ask_cli, "x"); check("an older claude command: the newest Opus it knows", got == "[]" and runs == ["claude-opus-5-6", "opus"], runs)
runs.clear(); pretend.has = set(); got = quiet(brain.ask_cli, "x"); check("neither: no answer, and its error is not taken for one", got is None and len(runs) == 2, (got, runs))
brain.subprocess.run, brain.shutil.which = real_run, real_which; brain.ask_cli = lambda *a: None

# ---------------------------------------------------------------- 10. other services and local models
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
class Other(BaseHTTPRequestHandler):
    models, prices, takes, asked, raw = [], {}, set(), [], None
    def log_message(self, *a): pass
    def send(self, code, obj, raw=None):
        out = raw if raw is not None else json.dumps(obj).encode(); self.send_response(code); self.send_header("Content-Length", str(len(out))); self.end_headers(); self.wfile.write(out)
    def do_GET(self): self.send(200, {"data": [{"id": m, **({"pricing": {"prompt": str(Other.prices[m][0] / 1e6), "completion": str(Other.prices[m][1] / 1e6)}} if m in Other.prices else {})} for m in Other.models]}, Other.raw)
    def do_POST(self):
        b = json.loads(self.rfile.read(int(self.headers["Content-Length"]))); Other.asked.append(b); m = b["model"]
        if m not in Other.models: return self.send(404, {"error": {"message": f"The model `{m}` does not exist or you do not have access to it.", "code": "model_not_found"}})
        bad = next((k for k in b if k in Other.refuse), None)
        if bad: return self.send(400, {"error": {"message": f"Unsupported parameter: '{bad}' is not supported with this model.", "param": bad, "code": "unsupported_parameter"}})
        self.send(200, {"choices": [{"message": {"content": "All done."}}], "usage": {"prompt_tokens": 10, "completion_tokens": 5}})
Other.refuse = set(); srv = ThreadingHTTPServer(("127.0.0.1", 0), Other); srv.daemon_threads = True; threading.Thread(target=srv.serve_forever, daemon=True).start(); HOME = f"http://127.0.0.1:{srv.server_address[1]}/v1"
def service(models, chosen, local=False, prices=None, refuse=(), **more):
    fresh(brain_url=HOME, brain_model=chosen, brain_key="k", **more); Other.models, Other.prices, Other.refuse, Other.asked, Other.raw = list(models), prices or {}, set(refuse), [], None
    aimodels.is_local = lambda url: local                       # the pretend service is on this computer either way
real_local = aimodels.is_local
check("local addresses are told from the rest", real_local("http://localhost:11434/v1") and real_local("http://192.168.1.5:1234/v1") and not real_local("https://api.openai.com/v1") and not real_local("https://10.example.com/v1"))
service(["gpt-5"], "gpt-5", refuse=("temperature", "max_tokens")); out = think(); n = len(Other.asked)
check("a service that refuses two settings: left out one by one, the limit under its new name", "All done." in out and n == 3 and "temperature" not in Other.asked[-1] and Other.asked[-1]["max_completion_tokens"] == 2000, (out, n, Other.asked[-1].keys()))
Other.asked.clear(); think(); check("and remembered", len(Other.asked) == 1)
service(["gpt-6", "gpt-6-mini", "whisper-2"], "gpt-5"); out = think()
check("a hosted model gone: nothing is switched, the nearest names are offered", "gpt-5 isn't there any more" in out and "gpt-6" in out and "whisper" not in out and {b["model"] for b in Other.asked} == {"gpt-5"}, (out, Other.asked and Other.asked[-1]["model"]))
said.clear(); quiet(st.handle, "use the model g p t 6 mini"); check("and 'use the model G P T 6 mini' picks one", freefall.load_settings()["brain_model"] == "gpt-6-mini", (said, freefall.load_settings()["brain_model"]))
service(["llama4:latest", "qwen3:8b"], "llama3", local=True); out = think()
check("a local model gone: another there takes over, since none costs anything", "All done." in out and Other.asked[-1]["model"] == "llama4:latest" and "llama3 isn't there any more, so I'm using llama4:latest." in out, (out, [b["model"] for b in Other.asked]))
service(["llama3:latest"], "llama3", local=True); check("'llama3' listed as 'llama3:latest' is there", quiet(freefall.check_brain) == (True, "llama3"))
service(["maker/big-2", "maker/small-2", "other/cheap"], "maker/big-1", prices={"maker/big-2": (9, 30), "maker/small-2": (1, 4), "other/cheap": (.1, .1)}); aimodels.note_prices(HOME, {"maker/big-1": (3, 15)}, "maker/big-1"); out = think()
check("a price list (OpenRouter): one from the same maker that costs no more takes over", "All done." in out and Other.asked[-1]["model"] == "maker/small-2", (out, [b["model"] for b in Other.asked]))
service(["maker/big-2"], "maker/big-1", prices={"maker/big-2": (9, 30)}); aimodels.note_prices(HOME, {"maker/big-1": (3, 15)}, "maker/big-1"); out = think(); check("only a dearer one left: it asks", "Say use the model" in out and Other.asked[-1]["model"] == "maker/big-1", out)
for raw in (b"<html>hello</html>", b"[1, 2, 3]", b'{"data": "x"}', b"\xff\xfe"):
    service(["m"], "m"); Other.raw = raw; got = quiet(freefall.check_brain); out = think(); check(f"a list that makes no sense ({raw[:12]}): the name typed is used", got[0] and "All done." in out, (got, out))
service(["fast-9", "slow-9"], "slow-9"); turbo.PROVIDERS.insert(0, ("zz_", "Test", HOME, ["fast"])); aimodels.is_local = lambda u: False
freefall.save_settings({"turbo": True, "turbo_key": "zz_1", "turbo_url": HOME, "turbo_model": "fast-8"}); got = quiet(turbo.ask, "hi"); check("the turbo model gone: Bubbl, which picked it, picks again the same way", got == "All done." and Other.asked[-1]["model"] == "fast-9", (got, [b["model"] for b in Other.asked], quiet.out))
turbo.PROVIDERS.pop(0); aimodels.is_local = real_local

# ---------------------------------------------------------------- 11. the pickers in Settings
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtWidgets import QApplication
app = QApplication.instance() or QApplication([]); from mag import base, modelpick
fresh(model="claude-opus-5-5"); S.models.insert(0, "claude-opus-7"); know(); pressed = []; p = modelpick.ModelPick(lambda: pressed.append(p.chosen())); p.load(freefall.load_settings())
check("Settings shows what the key has, the choice marked", p.chosen() == "claude-opus-5-5" and [m for _, m in p.rows][:2] == ["claude-opus-7", "claude-opus-5-6"], p.rows)
next(b for b in p.group.buttons() if b.text().startswith("Opus 5.6")).click(); check("a click chooses", pressed == ["claude-opus-5-6"], pressed)
stop = lambda i, cfg: modelpick.for_speed(base.FF_SPEED[i][1], cfg)["model"]
check("the slider: today's models, and an Opus chosen by hand is kept", [stop(i, {}) for i in range(5)] == ["claude-haiku-5-5"] + ["claude-opus-5-6"] * 3 + ["claude-fable-5-2"] and stop(2, {"model": "claude-opus-7"}) == "claude-opus-7")

import shutil; shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{total[0] - len(fails)} of {total[0]} passed" + ("" if not fails else "\nFAILED: " + "; ".join(fails)))
sys.stdout.flush(); os._exit(1 if fails else 0)
