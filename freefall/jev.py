"""JEV mode: a "System One" decision model in front of the slow one.

TypeSafe AI's Jev (and Cloudflare's Clef, its Workers AI cousin) does not write text. It is given the situation ("state")
and typed questions: a yes/no ("noul"), a pick from named options ("choice", up to 255), or a rating ("score"), and it
answers all of them at once with probabilities, in about a tenth to a half of a second, for a tiny fraction of an LLM's
price. Bubbl uses it for the quick calls that used to wait seconds for a big model:

  * which control on screen "click the blue export thing" means, when the plain name match is not sure;
  * whether a sentence heard without the wake word was meant for Bubbl at all.

Bubbl acts on its pick only when it is confident (0.75 by default, setting "jev_sure"); otherwise the request goes on to
the main model as before. So JEV mode can only make things faster, never stop anything working.

Four ways in (settings "jev_provider", chosen in Settings > AI services > Decision model):
  typesafe               POST https://api.typesafe.ai/v1/systemone, model jev-latest, a TypeSafe key (console.typesafe.ai)
  cloudflare-jev         Jev on Workers AI: POST .../accounts/<id>/ai/run with {"model": "typesafe/jev", "input": {...}}
  cloudflare-clef        Workers AI @cf/cloudflare/clef ({"model": "clef", state, questions}), $0.24 per M input tokens
  cloudflare-clef-flash  Workers AI @cf/cloudflare/clef-flash ({"model": "clef-flash", ...}), $0.038 per M input tokens
(ids from developers.cloudflare.com/ai/models/typesafe/jev and /workers-ai/models/clef, clef-flash, read 2026-12-17.)
Keys are stored protected (Windows DPAPI): a TypeSafe key or a Cloudflare token as "jev_key", and a Cloudflare token of its
own as "cf_token" (used first for the Cloudflare ways in, so Jev and Clef can be compared with one token). The account id
is "cf_account". Env vars: TYPESAFE_API_KEY, CLOUDFLARE_API_TOKEN + CLOUDFLARE_ACCOUNT_ID.
This module imports nothing heavy (no brain, no freefall), so the lens process can use it for the Settings compare.
"""
import json
import os
import re
import time

TYPESAFE = "https://api.typesafe.ai/v1/systemone"
CF_RUN = "https://api.cloudflare.com/client/v4/accounts/{acct}/ai/run"
SURE = 0.75
last = {"ms": 0.0, "used": 0}


def _settings():
    path = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "Bubbl", "settings.json")
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


PROVIDERS = {"typesafe": "Jev (TypeSafe)", "cloudflare-jev": "Jev on Cloudflare (typesafe/jev)",
             "cloudflare-clef": "Clef (@cf/cloudflare/clef)", "cloudflare-clef-flash": "Clef flash (@cf/cloudflare/clef-flash)"}
NAMES = {"typesafe": "TypeSafe's Jev", "cloudflare-jev": "Jev through Cloudflare", "cloudflare-clef": "Cloudflare's Clef", "cloudflare-clef-flash": "Cloudflare's Clef flash"}


def _unprotect(v):
    from images import _unprotect as dp            # images.py carries a self-contained DPAPI reader
    return dp(v) if v else ""


def _http(method, url, body=None, headers=None, timeout=10.0):
    import sys
    if "brain" in sys.modules:                      # inside the steerer: brain keeps connections open, which saves a round trip
        return sys.modules["brain"].http(method, url, body, headers, timeout=timeout)
    from images import _http as plain
    return plain(method, url, body, headers, timeout=timeout)


def keys(cfg=None):
    """(TypeSafe key, Cloudflare token, account id), whichever are set."""
    cfg = cfg if cfg is not None else _settings()
    j = _unprotect(cfg.get("jev_key", "")); typesafe = cfg.get("jev_provider") == "typesafe"   # "jev_key" holds a TypeSafe key only when that is the way in
    ts = (j if typesafe else "") or os.environ.get("TYPESAFE_API_KEY", "")
    cf = _unprotect(cfg.get("cf_token", "")) or ("" if typesafe else j) or os.environ.get("CLOUDFLARE_API_TOKEN", "")
    return ts.strip(), cf.strip(), (cfg.get("cf_account") or os.environ.get("CLOUDFLARE_ACCOUNT_ID", "")).strip()


def config_for(prov, cfg=None):
    """(provider, key, account) for one way in, whether or not it is the chosen one, or None when it is not set up."""
    ts, cf, acct = keys(cfg)
    if prov == "typesafe":
        return (prov, ts, "") if ts else None
    return (prov, cf, acct) if cf and acct else None


def config(cfg=None):
    """(provider, key, account) when JEV mode is on and set up, else None."""
    cfg = cfg if cfg is not None else _settings()
    if not cfg.get("jev", True) or not cfg.get("ai", True):
        return None
    prov = cfg.get("jev_provider") or ("typesafe" if os.environ.get("TYPESAFE_API_KEY") else "cloudflare-clef" if (cfg.get("cf_token") or os.environ.get("CLOUDFLARE_API_TOKEN")) else "")
    if cfg.get("jev_provider") == "typesafe" or (not cfg.get("jev_provider") and prov == "typesafe"):
        key = _unprotect(cfg.get("jev_key", "")) or os.environ.get("TYPESAFE_API_KEY", "")
        return ("typesafe", key.strip(), "") if key else None
    return config_for(prov, cfg) if prov in PROVIDERS else None


def _request(prov, key, acct, state, questions, timeout):
    """(status, answers dict or None, error words)."""
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    if prov == "typesafe":
        url, body = TYPESAFE, {"model": "jev-latest", "state": state, "questions": questions}
    elif prov in ("cloudflare-clef", "cloudflare-clef-flash"):
        model = "clef-flash" if prov.endswith("flash") else "clef"
        url, body = CF_RUN.format(acct=acct) + "/@cf/cloudflare/" + model, {"model": model, "state": state, "questions": questions}
    else:
        url, body = CF_RUN.format(acct=acct), {"model": "typesafe/jev", "input": {"state": state, "questions": questions}}
    try:
        status, out = _http("POST", url, body, headers, timeout=timeout)
    except OSError as e:
        return 0, None, str(e)[:120]
    try:
        data = json.loads(out.decode("utf-8"))
    except ValueError:
        data = {}
    if status >= 400:
        errs = data.get("errors") or data.get("error") or out[:200].decode("utf-8", "replace")
        return status, None, str(errs)[:200]
    while isinstance(data.get("result"), dict) and "answers" not in data:   # Cloudflare wraps the reply in "result", and a third-party model like Jev once more
        data = data["result"]
    if isinstance(data.get("output"), dict) and "answers" not in data:
        data = data["output"]
    return status, data.get("answers") if isinstance(data.get("answers"), dict) else None, ""


def ask(state, questions, timeout=4.0, cfg=None, via=None):
    """All the questions at once. Returns {id: answer dict} or None (not set up, or it did not answer in time).
    via: a (provider, key, account) to use instead of the chosen one (the compare uses it)."""
    c = via or config(cfg)
    if not c:
        return None
    t0 = time.perf_counter()
    status, answers, err = _request(*c, state, questions, timeout)
    last["ms"] = (time.perf_counter() - t0) * 1000; last["used"] += 1
    if answers is None:
        print(f"   (jev: no answer, {status} {err})")
        return None
    print(f"   (jev: answered in {last['ms']:.0f} ms)")
    return answers


def choose(state, instructions, options, cfg=None, timeout=4.0, via=None):
    """options: {id: description}. Returns (id, confidence) or (None, 0.0)."""
    if not options:
        return None, 0.0
    ans = ask(state, {"pick": {"type": "choice", "instructions": instructions, "criteria": dict(list(options.items())[:255])}}, timeout, cfg, via)
    a = (ans or {}).get("pick") or {}
    pick = a.get("choice")
    conf = a.get("confidence")
    if conf is None and isinstance(a.get("probabilities"), dict) and pick in a["probabilities"]:
        conf = a["probabilities"][pick]
    return (pick, float(conf or 0.0)) if pick in options else (None, 0.0)


def yes(state, instructions, cfg=None, timeout=3.0):
    """The probability (0 to 1) that the answer is yes, or None."""
    ans = ask(state, {"q": {"type": "noul", "instructions": instructions}}, timeout, cfg)
    v = (ans or {}).get("q") or {}
    return float(v["noul"]) if isinstance(v.get("noul"), (int, float)) else None


def sure(cfg=None):
    cfg = cfg if cfg is not None else _settings()
    try:
        return max(0.5, min(0.99, float(cfg.get("jev_sure", SURE))))
    except (TypeError, ValueError):
        return SURE


# ------------------------------------------------------------------ what Bubbl asks it
def pick_control(command, elements, cfg=None):
    """The control a spoken request means, when the plain name match was not sure. Returns (element, confidence) or (None, conf)."""
    import brain
    target = command
    m = brain._CLICK.match(command.strip().rstrip(".!?"))
    if m:
        target = m.group(1)
    ranked = sorted((e for e in elements if e.get("name") and e.get("rect")), key=lambda e: -_closeness(target, e["name"]))[:60]
    if not ranked:
        return None, 0.0
    options = {f"c{i}": f"{e.get('role', 'control')} named \"{e['name'][:80]}\"" for i, e in enumerate(ranked)}
    options["none"] = "None of these is what the person means"
    pick, conf = choose(f"A person said to their voice assistant: \"{command}\". The controls on their screen are listed as the options.",
                        "Which control on the screen does the person want? Choose none if no control fits.", options, cfg)
    if pick and pick != "none":
        return ranked[int(pick[1:])], conf
    return None, conf


def _closeness(a, b):
    import difflib
    a, b = a.lower(), b.lower()
    share = len(set(re.findall(r"[a-z0-9]{3,}", a)) & set(re.findall(r"[a-z0-9]{3,}", b)))
    return share + difflib.SequenceMatcher(None, a, b).ratio()


def for_me(heard, recent="", cfg=None):
    """How likely it is that words heard without the wake word were a request to the assistant (0 to 1), or None."""
    state = (f"Recent conversation with the assistant:\n{recent[-600:]}\n\n" if recent else "") + f"Just heard in the room: \"{heard}\""
    return yes(state, "Is the sentence just heard a request or question addressed to the computer's voice assistant, "
                      "rather than people talking to each other or to themselves?", cfg)


def setup(key, save, provider=None, account=""):
    """Try a key and remember the way in that works. Returns (ok, words for the person)."""
    tries = [provider] if provider else (["typesafe", "cloudflare-clef"] if not account else ["cloudflare-clef", "typesafe"])
    for prov in tries:
        acct = account
        if prov.startswith("cloudflare") and not acct:
            acct = cloudflare_account(key)
            if not acct:
                continue
        status, answers, err = _request(prov, key, acct, "A quick check.", {"q": {"type": "noul", "instructions": "Is this a check?"}}, 10.0)
        if answers is not None:
            save({"jev": True, "jev_provider": prov, "cf_account": acct})
            name = NAMES[prov]
            return True, f"JEV mode is on, with {name}."
        if status in (401, 403) and prov == "typesafe" and not account:
            continue
    return False, ("That key didn't work with TypeSafe or Cloudflare. For Cloudflare, the token needs Workers AI permission"
                   " and I need your account id: copy it and say use the account id I copied for Cloudflare.")


def cloudflare_account(token):
    """The account a Cloudflare token belongs to, if the token may list it."""
    try:
        status, out = _http("GET", "https://api.cloudflare.com/client/v4/accounts?per_page=5", headers={"Authorization": f"Bearer {token}"}, timeout=8.0)
        if status == 200:
            got = json.loads(out.decode("utf-8")).get("result") or []
            return got[0]["id"] if len(got) == 1 else ""
    except (OSError, ValueError, KeyError, IndexError):
        pass
    return ""


# ------------------------------------------------------------------ the voice commands
_NAME = r"(?:jev|j\.? ?e\.? ?v\.?|jeff|jeb|chev|clef|system one|system 1|typesafe|type safe)"
SWITCH = re.compile(r"^(?:turn |switch )?(?P<a>on |off )?(?:the )?" + _NAME + r"(?: mode| model)?(?: (?P<b>on|off))?$"
                    r"|^(?P<c>use|stop using) (?:the )?" + _NAME + r"(?: mode| model)?$", re.I)
SET_KEY = re.compile(r"^(?:set up|use|add|save|take) (?:the |my )?(?:key|token|api key)(?: (?:that )?(?:i|i've|i have) (?:just )?copied)?(?: (?:for|as) (?:the )?" + _NAME + r"(?: mode| model)?)$"
                     r"|^(?:use|add|save) (?:the |my )?(?:copied |clipboard )?(?:" + _NAME + r"|cloudflare) (?:key|token)$"
                     r"|^(?:set up|turn on|start) (?:the )?" + _NAME + r"(?: mode)? (?:with|from|using) (?:the )?(?:key i copied|clipboard|copied key|token i copied)$", re.I)
SET_ACCOUNT = re.compile(r"^(?:use|set|save|add) (?:the |my )?(?:copied )?(?:cloudflare )?account(?: id)?(?: (?:that )?i (?:just )?copied)?(?: for (?:cloudflare|clef|" + _NAME + r"))?$", re.I)
STATUS = re.compile(r"^(?:is|are) (?:the )?" + _NAME + r"(?: mode| model)? (?:on|working|set up|connected)$|^how fast is " + _NAME + r"(?: mode)?$", re.I)
