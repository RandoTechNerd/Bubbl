"""Live look-ups without the web: which questions are live, the place and dates pulled out ("this week" from a fixed
today), a misheard place offered back as a question, the price summary with no model, the off-topic Wikipedia filter,
and the click guards (never a profile, account or sign-in control; never in a profile picker).
Run: python tests\\livefacts_check.py"""
import argparse, datetime as dt, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT); os.chdir(ROOT)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import livefacts as L, lookup
fails = total = 0
def check(name, ok):
    global fails, total
    total += 1; print(("PASS " if ok else "FAIL ") + name); fails += 0 if ok else 1
T = dt.date(2026, 12, 17)    # a Thursday
check("his two questions are live flight look-ups", L.wants("what's the average cost of a flight to sanity") == "flight" and L.wants("What is the cost of a flight to Santa Fe, New Mexico for this week?") == "flight")
fp = L.flight_parts("What is the cost of a flight to Santa Fe, New Mexico for this week?")
check(f"place and time pulled out ({fp})", fp == {"to": "Santa Fe, New Mexico", "from": "", "when": "this week"})
check("'this week' is real dates: tomorrow through Sunday", L.dates("this week", T) == (dt.date(2026, 12, 18), dt.date(2026, 12, 20)))
check("'next week' is Monday to Friday", L.dates("next week", T) == (dt.date(2026, 12, 21), dt.date(2026, 12, 25)))
check("'this weekend' is Friday to Sunday", L.dates("this weekend", T) == (dt.date(2026, 12, 18), dt.date(2026, 12, 20)))
u = L.flights_url("Santa Fe, New Mexico", "Seattle", L.dates("this week", T))
check("a Google Flights address with the dates", u.startswith("https://www.google.com/travel/flights?q=Flights+to+Santa+Fe") and "2026-12-18+through+2026-12-20" in u)
geo = lambda n: {"name": "Santa Fe, New Mexico"} if "santa fe" in n.lower() else None
check("a real place is kept; 'sanity' is not a place", L.place_check("Santa Fe, New Mexico", geo)[0] == "Santa Fe, New Mexico" and L.place_check("sanity", geo)[0] == "")
check("a misheard place gets a best guess to offer back", L.guess_place("sanity", lambda p: "Santa Fe, New Mexico") == "Santa Fe, New Mexico" and L.guess_place("blorp", lambda p: "NONE") == "")
page = "Best departing flights  Alaska  $289 round trip  1 stop  United  $312 round trip  1 stop  Delta $412 nonstop"
check("no model: the cheapest price seen", L.summarize("flight", "Google Flights", page, None, "Santa Fe", "Seattle").startswith("The cheapest fare to Santa Fe I can see is $289, from Seattle"))
check("not live: on-screen prices, ordinary questions, clicks", not L.wants("what's the price of this") and not L.wants("how tall is Mount Everest") and not L.wants("click the flight button"))
check("an off-topic Wikipedia hit is dropped", not lookup.related("what's the average cost of a flight to sanity", ("Attempted assassination of Ronald Reagan", "On March 30, 1981...")))
# the click guards, through the steerer
import freefall, screen, zoomer, hands, source
for name in dir(zoomer):
    if callable(getattr(zoomer, name)) and not name.startswith("_"): setattr(zoomer, name, lambda *a, **k: {"ok": True})
clicked = []
for name in ("glide_to", "click", "type_text", "press"): setattr(hands, name, lambda *a, _n=name, **k: clicked.append(_n))
st = freefall.Steerer(argparse.Namespace(window=None, dry_run=False, yes=True, quiet=True, no_llm=True, model=None, model_given=False, brain_url=None, brain_model=None, brain_key_env=None,
                                         record=False, dev=False, ptt=False, no_open=False, vision=False), None, None)
st.as_heard = "What is the cost of a flight to Santa Fe, New Mexico for this week?"
screen.foreground_window = lambda *a, **k: 5; screen.window_title = lambda h: "Google Chrome"; source.where = lambda h: "https://www.google.com/"
prof = {"id": 3, "role": "button", "name": "Open A profile. Google membership", "rect": (0, 0, 50, 50), "value": ""}
r = st.execute({"do": "click", "id": 3}, [prof]); check(f"a profile button is never clicked for a flight question ({r[:50]})", r.startswith("refused") and not clicked)
source.where = lambda h: "chrome://profile-picker/"
r = st.execute({"do": "type", "text": "flights to Santa Fe this week"}, [prof]); check("nothing is typed into the profile picker", r.startswith("refused") and not clicked)
st.as_heard = "switch to my work profile"; source.where = lambda h: "https://www.google.com/"
r = st.execute({"do": "click", "id": 3}, [prof]); check(f"asked for by name, a profile button can be clicked ({r[:30]})", not str(r).startswith("refused"))
print(f"\n{total - fails} of {total} passed"); sys.exit(1 if fails else 0)
