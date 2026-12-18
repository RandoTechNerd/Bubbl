"""Which AI Bubbl talks to and whether it answers: a plugged-in server, the Claude key, the check and how it is said."""
import json
import os
import re
import threading
import time
import brain
import zoomer
import freefall as ff


def host_exists(host, wait=1.2):
    """Does this web address exist (has a DNS entry)? True when it cannot be told in time, so nothing is held up."""
    import socket
    out = []
    def look():
        try: out.append(bool(socket.getaddrinfo(host, 443)))
        except OSError: out.append(False)
    t = threading.Thread(target=look, daemon=True); t.start(); t.join(wait)
    return out[0] if out else True


def known_hosts():
    """Sites this person goes to: the ones Bubbl knows by name, the ones in settings (my_sites), and every address it has opened that worked."""
    cfg = ff.load_settings()
    hosts = [re.sub(r"^https?://(?:www\.)?", "", u).split("/")[0] for u in ff.SITES.values()]
    return list(dict.fromkeys([h.lower() for h in cfg.get("my_sites", []) + cfg.get("sites_opened", []) + hosts if h]))


def fix_host(address):
    """"randotechner.com/x" -> "randotechnerd.com/x" when the heard address does not exist and a site this person uses is a near
    match. The recogniser drops or swaps a letter in names it has never seen; this puts it right without asking a model."""
    import difflib
    host, sep, rest = address.partition("/")
    bare = re.sub(r"^www\.", "", host)
    if bare in known_hosts() or host_exists(host):
        return address
    best, top = None, 0.0
    for h in known_hosts():
        score = difflib.SequenceMatcher(None, bare, h).ratio()
        if score > top:
            best, top = h, score
    if best and top >= 0.84:
        print(f"   ({host} does not exist: taking it as {best})")
        return best + sep + rest
    return address


def remember_site(url):
    """Note an address that opened, so a misheard version of it next time is put right (fix_host)."""
    host = re.sub(r"^https?://(?:www\.)?", "", url).split("/")[0].lower()
    if not host or "." not in host:
        return
    seen = ff.load_settings().get("sites_opened", [])
    if host not in seen and host_exists(host, wait=0.8):
        ff.save_settings({"sites_opened": (seen + [host])[-200:]})


def other_brain(cfg=None, args=None):
    """(address, model name, key) of a non-Claude model plugged in as the brain, or None. The key is whatever was pasted
    into the menu (any provider's), else the environment variable older set-ups named."""
    cfg = cfg or ff.load_settings()
    url = (args and args.brain_url) or cfg.get("brain_url")
    if not url:
        return None
    key = (ff.unprotect(cfg["brain_key"]) if cfg.get("brain_key") else "") or os.environ.get((args and args.brain_key_env) or cfg.get("brain_key_env", "OPENAI_API_KEY"), "")
    return url, (args and args.brain_model) or cfg.get("brain_model", ""), key


def check_brain():
    """Is a model really reachable? Returns (yes or no, a few words). Free: it only asks the service to look the model up.
    The answer is saved, which is what puts the small "model on board" bead on the bubble."""
    cfg = ff.load_settings()
    if cfg.get("brain_url"):
        # Any other provider, or a model on this PC: ask its server which models it has, with the key if there is one.
        url, model, key = other_brain(cfg)
        import urllib.error
        import urllib.request
        try:
            req = urllib.request.Request(url.rstrip("/") + "/models", headers={"Authorization": f"Bearer {key}"} if key else {})
            with urllib.request.urlopen(req, timeout=8) as r:
                listed = json.loads(r.read().decode("utf-8"))
            ids = [str(m.get("id", "")).split("/", 1)[-1] if str(m.get("id", "")).startswith("models/") else str(m.get("id", "")) for m in (listed.get("data") or listed.get("models") or []) if isinstance(m, dict)]
            if not model:
                ok, note = False, "it answered. Now type a model name in my settings" + (f", for example {', '.join(ids[:3])}" if ids else "")
            elif ids and model not in ids:
                ok, note = False, f"it has no model called {model}" + (f". It has {', '.join(ids[:3])}" if ids else "")
            else:
                ok, note = True, model
        except urllib.error.HTTPError as e:
            ok, note = False, "the key was not accepted" if e.code in (401, 403) else f"its server answered with error {e.code}"
        except (urllib.error.URLError, OSError, ValueError):
            ok, note = False, "nothing answered at that address"
        ff.save_settings({"key_ok": ok, "key_note": note})
        return ok, note
    key = (ff.unprotect(cfg["claude_key"]) if cfg.get("claude_key") else "") or os.environ.get("ANTHROPIC_API_KEY", "")
    if not key:
        return False, "no key"
    try:
        import anthropic
        model = anthropic.Anthropic(api_key=key, timeout=8.0, max_retries=1).models.retrieve(cfg.get("model", brain.DEFAULT_MODEL))
        ok, note = True, str(getattr(model, "display_name", "") or model.id)
    except Exception as e:
        ok, note = False, {"AuthenticationError": "the key was not accepted", "PermissionDeniedError": "the key may not use that model",
                           "NotFoundError": "that model was not found"}.get(type(e).__name__, "could not reach Claude")
    ff.save_settings({"key_ok": ok, "key_note": note if ok else ""})
    return ok, note


# The colour of whichever brain is in use. The bubble flashes it on connecting and wears it while thinking.
BRAIN_TINT = {"basic": (150, 158, 176), "claude": (255, 140, 50), "openai": (70, 140, 255), "local": (112, 132, 66), "other": (168, 124, 255)}


def brain_kind(cfg=None):
    """Which brain is in use: "basic" (none), "claude", "openai", "local" (a model on this PC or network) or "other"."""
    cfg = cfg or ff.load_settings()
    if not cfg.get("ai", True):
        return "basic"
    url = (cfg.get("brain_url") or "").lower()
    if url:
        host = url.split("//")[-1].split("/")[0].split(":")[0]
        if host in ("localhost", "127.0.0.1", "::1", "[") or host.startswith(("192.168.", "10.", "172.")) or host.endswith(".local"):
            return "local"
        return "openai" if "openai" in host else "other"
    return "claude" if (cfg.get("claude_key") or os.environ.get("ANTHROPIC_API_KEY")) else "basic"


def _flash_back():
    """After the brain's colour has shown for a moment, back to plain listening: in the background, so a request that
    changed the brain is answered at once, and only if nothing else has been shown since (a reply is never wiped)."""
    shown = zoomer.last_at
    def back():
        time.sleep(1.3)
        if zoomer.last_at == shown:
            zoomer.bubble("", "listening", ttl=20)
    threading.Thread(target=back, daemon=True).start()


def announce_brain():
    kind = brain_kind(); zoomer.tint = BRAIN_TINT[kind]
    if kind == "basic":
        print("   basic mode: no AI in use")
        zoomer.bubble("", "linked", ttl=20)            # grey for a moment: on its own, no AI
        _flash_back()
        return False, "basic mode"
    ok, note = check_brain()
    if ok:
        print(f"   model connected: {note} ({kind})")
        zoomer.bubble("", "linked", ttl=20)            # no words: the bubble turns the brain's colour for a moment
        _flash_back()
    elif note != "no key":
        print(f"   model NOT connected: {note}")
        zoomer.bubble(f"Not connected: {note}.", "sad", ttl=20)
    return ok, note


def presence():
    """How visible Bubbl should be while it works, 0 (out of sight) to 4 (front and centre). 2 unless the person chose."""
    try:
        return max(0, min(4, int(ff.load_settings().get("presence", 2))))
    except (TypeError, ValueError):
        return 2
