"""Whose city: told in any words, or found once from the internet address, put right with "no, Tacoma", and asked for when nothing
is found. No internet here: GeoJS and Open-Meteo are stand-ins (made-up answers), and one real request goes to a server on
this computer, to see what would be sent. Pretend computer, once as each system. Run: python tests/city_check.py"""
import argparse, contextlib, http.server, io, json, os, sys, tempfile, threading, time, urllib.parse
os.environ["BUBBL_PLATFORM"] = "fake"; os.environ["APPDATA"] = tempfile.mkdtemp(prefix="bubbl_city_"); os.environ.setdefault("FREEFALL_PORT", "47853")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT); os.chdir(ROOT)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from platforms import P
import freefall, zoomer, brain, common, mycity
for _n in dir(zoomer):
    if not _n.startswith("_") and callable(getattr(zoomer, _n)): setattr(zoomer, _n, lambda *a, **k: {"ok": True})
class Listener: stop = threading.Event(); busy = threading.Event()
bad = []; real_get = common._get
def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name + (f"   ({extra})" if extra and not ok else "")); ok or bad.append(name)

PLACES = [("Seattle", "Washington", "US", 47.6, -122.3), ("Tacoma", "Washington", "US", 47.2, -122.4), ("Bothell", "Washington", "US", 47.8, -122.2), ("Portland", "Oregon", "US", 45.5, -122.7),
          ("Portland", "Maine", "US", 43.7, -70.3), ("Lyon", "Auvergne", "FR", 45.7, 4.8), ("Kansas City", "Missouri", "US", 39.1, -94.6), ("Perfection", "Kansas", "US", 38.0, -98.0)]
net = {"geo": None, "on": True, "asked": []}
def get(url, timeout=5.0):
    net["asked"].append(url); common.REACHED[0] = net["on"]
    if not net["on"]: return None
    if "geojs" in url: common.REACHED[0] = net["geo"] is not None; return net["geo"]
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
    if "geocoding" in url:
        want = q["name"][0].lower(); hits = [p for p in PLACES if p[0].lower().startswith(want)][: int(q["count"][0])]
        return {"results": [{"name": n, "admin1": a, "country": {"US": "United States", "FR": "France"}[c], "country_code": c, "latitude": la, "longitude": lo, "timezone": "UTC"} for n, a, c, la, lo in hits]}
    net["at"] = (float(q["latitude"][0]), float(q["longitude"][0]))
    return {"current": {"temperature_2m": 48, "apparent_temperature": 45, "weather_code": 3, "wind_speed_10m": 5}, "daily": {"time": ["2026-12-22"] * 7, "weather_code": [3] * 7, "temperature_2m_max": [50] * 7, "temperature_2m_min": [40] * 7, "precipitation_probability_max": [60] * 7}}
common._get = get
TACOMA = {"city": "Tacoma", "region": "Washington", "country": "United States", "country_code": "US", "latitude": "47.2529", "longitude": "-122.4443", "ip": "203.0.113.9", "accuracy": 20}

models = []
brain.run_api = lambda command, observe, execute, **k: (models.append((command, k.get("header", lambda: "")())), observe(), "Model.")[2]
def settings(): return json.load(open(freefall.SETTINGS_FILE, encoding="utf-8"))
def fresh(dry=False, **cfg):
    freefall.SETTINGS_FROZEN = False; os.makedirs(os.path.dirname(freefall.SETTINGS_FILE), exist_ok=True)
    json.dump({"claude_key": "stand-in", "key_ok": True, "ai": True, "units": "us", **cfg}, open(freefall.SETTINGS_FILE, "w", encoding="utf-8"))
    net.update(geo=dict(TACOMA), on=True, asked=[]); models.clear()
    s = freefall.Steerer(argparse.Namespace(window=None, dry_run=dry, yes=False, quiet=True, no_llm=False, model=None, model_given=False, brain_url=None, brain_model=None,
                                            brain_key_env=None, record=False, dev=False, ptt=False, no_open=False, vision=False), Listener(), None)
    s.better = lambda *a: None; s.open_app = lambda name: f"now in {name}"; return s
def ask(s, words):
    s.forced = None; buf = io.StringIO()
    with contextlib.redirect_stdout(buf): s.handle(words)
    return buf.getvalue()
geos = lambda: sum("geojs" in u for u in net["asked"])
NOTE = "I got Tacoma from your internet address. If that's wrong, tell me the city you'd like."

for system in ("mac", "win"):
    P.name = system
    for scene in ("nothing open", "a window open"):
        P.reset(empty=True)
        if scene != "nothing open": P.add_window("Shop - Notepad", klass="Notepad", controls=[{"role": "button", "name": "Save", "rect": (10, 10, 60, 30), "value": ""}])
        at = f"{system}, {scene}: "
        s = fresh(); check(at + "nothing is looked up at the start", not net["asked"])
        out = ask(s, "what's the weather")
        check(at + "no city yet: the weather for the internet address, and the note", "Right now in Tacoma: 48 degrees" in out and NOTE in out and geos() == 1 and net["at"] == (47.25, -122.44), out)
        out = ask(s, "do I need an umbrella"); check(at + "the note comes once, and nothing is looked up again", "Tacoma" in out and "internet address" not in out and geos() == 1, out)
        out = ask(s, "no, I'm in Bothell"); check(at + "a correction answers the weather there and is kept", "Right now in Bothell" in out or "Bothell" in out and "umbrella" in out, out)
        check(at + "kept as home_city, the guess dropped", settings()["home_city"] == "Bothell, Washington" and not settings()["city_guess"], settings())
        out = ask(s, "what's the weather"); check(at + "and used from then on", "Right now in Bothell" in out and "internet address" not in out and geos() == 1, out)
        s = fresh(); out = ask(s, "you should default to Seattle being your city")
        check(at + "'you should default to Seattle being your city'", "Got it: I'll use Seattle, Washington for the weather." in out and settings()["home_city"] == "Seattle, Washington" and not models, out)
        out = ask(s, "what's the weather"); check(at + "then no look-up of the address at all", "Right now in Seattle" in out and geos() == 0, out)
        s = fresh(); out = ask(s, "default to steering"); check(at + "'default to steering' is not a city", "home_city" not in settings(), out)
P.name = "fake"; P.reset(empty=True)

SAY = {"default to Seattle": "Seattle", "remember that my city is Seattle": "Seattle", "use Tacoma as my city": "Tacoma", "my city is Portland, Maine": "Portland, Maine", "my city is Portland Maine": "Portland, Maine",
       "set my location to Bothell": "Bothell", "I live in Lyon": "Lyon, France", "for weather, use Seattle by default": "Seattle", "make Seattle my default city": "Seattle", "I actually live in Tacoma, not Seattle": "Tacoma",
       "Seattle should be your default city": "Seattle", "so for anything like that just assume that Seattle is where I'm at": "Seattle", "change my city to Kansas City": "Kansas City", "from now on my home city is Bothell please": "Bothell",
       "Seattle is where I live": "Seattle", "your default location should be Seattle": "Seattle", "always use Seattle as my city": "Seattle",
       "can you default to Seattle for everything": "Seattle", "Seattle's my city": "Seattle", "make my city Seattle": "Seattle", "set Seattle as default": "Seattle"}
wrong = {}
for w, want in SAY.items():
    s = fresh(); out = ask(s, w)
    if want not in settings().get("home_city", "") or "Got it" not in out: wrong[w] = (settings().get("home_city"), out[-120:])
check(f"{len(SAY)} ways to say it, with nothing open", not wrong, wrong)
LEAVE = ["default to showing me", "default to dark mode", "I'm in a meeting", "change the location to Downloads", "set the default location to Documents", "what time is it in Seattle", "how far is Seattle", "move your location to the top left",
         "I just want you to click things", "always make a window", "ask me again", "switch to Chrome", "email Dana that my city is Seattle", "is Seattle my city", "I live in a house", "find flights from Seattle to my city"]
took = {w: mycity.said(w) for w in LEAVE if mycity.said(w)[0]}
check(f"{len(LEAVE)} requests that only look alike are left alone", not took, took)

FIX = {"Tacoma": "Tacoma", "it's Bothell": "Bothell", "that's wrong, it's Bothell": "Bothell", "not Seattle, Tacoma": "Tacoma", "Tacoma, not Seattle": "Tacoma", "I'd like Seattle": "Seattle", "actually Portland, Maine": "Portland, Maine", "make it Bothell": "Bothell", "Bothell": "Bothell"}
wrong = {}
for w, want in FIX.items():
    s = fresh(); net["geo"].update(city="Spokane"); ask(s, "what's the weather"); out = ask(s, w)
    if want not in (settings().get("home_city") or "") or "Right now in" not in out: wrong[w] = (settings().get("home_city"), out[-150:])
check(f"{len(FIX)} ways to put the guess right, each answered with the weather there", not wrong, wrong)
s = fresh(); ask(s, "what's the weather"); out = ask(s, "that's wrong"); check("'that's wrong' alone: it asks which", "Which city should I use instead?" in out, out)
out = ask(s, "Bothell"); check("and takes the answer", "Right now in Bothell" in out, out)
s = fresh(); ask(s, "what's the weather")
for w in ("thanks", "perfect", "flip a coin", "minimize everything", "open Chrome", "what a day", "switch to Spotify", "yeah that's right"): ask(s, w)
check("other things said after a guess don't change the city", not settings().get("home_city") and settings()["city_guess"]["name"] == "Tacoma, Washington", settings())
s = fresh(); ask(s, "what's the weather")
heard = {"no, Bothell": "yes", "that's not right": "yes", "Bothell": "maybe", "did you see the game last night": "", "I told him it was fine": "", "we should get going": ""}
got = {w: mycity.is_fix(s, w) for w in heard}; check("without the wake phrase, only a correction is taken", got == heard, got)
s._city_open = 0; check("and only for two minutes", not mycity.is_fix(s, "no, Bothell"))
s = fresh(); check("and never before a guess was told", not mycity.is_fix(s, "no, Bothell"))
out = ask(s, "my city is Zzyzxville"); check("no such place: it says so and keeps nothing", "couldn't find a place called Zzyzxville" in out and not settings().get("home_city"), out)

for name, change in (("blocked or down", {"geo": None}), ("no city in the answer", {"geo": {**TACOMA, "city": None}}), ("no internet", {"on": False}), ("nonsense", {"geo": ["x"]}), ("a bad position", {"geo": {**TACOMA, "latitude": "nil"}})):
    s = fresh(); net.update(change); out = ask(s, "what's the weather")
    check(f"look-up gives nothing ({name}): it asks, as before", "Which city should I use for the weather? Say: my city is Seattle." in out, out)
    if name == "blocked or down":
        out = ask(s, "Seattle"); check("   and the bare city is the answer", "Right now in Seattle" in out and settings()["home_city"].startswith("Seattle"), out)
s = fresh(); net["on"] = False; out = ask(s, "my city is Seattle"); check("no internet: the city they give is still kept", settings()["home_city"] == "seattle" and "I'll use Seattle" in out, out)

s = fresh(); out = ask(s, "don't guess my city"); out += ask(s, "what's the weather"); check("'don't guess my city': no look-up, it asks", geos() == 0 and "Which city should I use" in out and settings()["guess_city"] is False, out)
s = fresh(); out = ask(s, "what's my city"); ask(s, "what's the weather"); out2 = ask(s, "what city are you using"); ask(s, "my city is Seattle"); out3 = ask(s, "what's my city")
check("'what's my city': none, guessed, told", "don't have one yet" in out and "Tacoma, Washington. I got it from your internet address" in out2 and "Seattle, Washington. You told me" in out3, (out, out2, out3))
ask(s, "forget my city"); check("'forget my city'", not settings()["home_city"], settings())
s = fresh(); net["geo"].update(city="Lyon", region="Auvergne", country="France", country_code="FR"); out = ask(s, "what's the weather"); check("abroad: the country, not the region", settings()["city_guess"]["name"] == "Lyon, France", settings())
s = fresh(dry=True); out = ask(s, "what's the weather"); check("practice mode asks nobody", not net["asked"] and "Checking the weather where you are" in out, out)

# the AI
s = fresh(); ask(s, "what's the weather"); ask(s, "write me a haiku about rain"); check("the AI is never told a guessed city", models and "Tacoma" not in models[-1][1], models)
ask(s, "my city is Seattle"); ask(s, "plan my weekend"); check("it is told a city the person gave", "Seattle, Washington" in models[-1][1], models[-1])
s = fresh(); s.turn = ["put me down as a bothell person", []]
with contextlib.redirect_stdout(io.StringIO()): a = s.execute({"do": "city", "name": "Bothell"}, []); b = s.execute({"do": "city", "name": "Lyon"}, [])
check("the AI can keep a city the person said, and not one they didn't", a.startswith("saved") and b.startswith("failed") and settings()["home_city"] == "Bothell, Washington", (a, b))
check("the tool and the step shape reach every kind of AI", any(t["name"] == "set_city" for t in brain.TOOLS) and '"do":"city"' in brain._LOOP_PROMPT and brain._parse_plan('[{"do":"city","name":"Lyon"}]', []))

# what is really sent: one request to a server on this computer
seen = []
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        seen.append((self.path, dict(self.headers))); out = json.dumps(TACOMA).encode(); self.send_response(200); self.send_header("Content-Length", str(len(out))); self.end_headers(); self.wfile.write(out)
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
common._get = real_get; url, mycity.URL = mycity.URL, f"http://127.0.0.1:{srv.server_port}/v1/ip/geo.json"
found = mycity.look_up(); mycity.URL = url
check("the request holds the app's name and nothing about the person", found == {"name": "Tacoma, Washington", "lat": 47.25, "lon": -122.44} and len(seen) == 1 and seen[0][0] == "/v1/ip/geo.json"
      and set(seen[0][1]) <= {"Host", "User-Agent", "Accept", "Accept-Encoding"} and "Bubbl" in seen[0][1]["User-Agent"], seen)
check("over HTTPS", url.startswith("https://"))
print(f"\n{'all passed' if not bad else 'FAILED: ' + ', '.join(bad)}"); sys.exit(1 if bad else 0)
