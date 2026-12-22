"""Which AI Bubbl talks to and whether it answers: a plugged-in server, the Claude key, the check and how it is said."""
import json
import os
import re
import threading
import time
import aimodels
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
                raw = aimodels.within(12.0, r.read)
            if raw is None:
                raise OSError("too slow")
            ids, prices = aimodels.read_list(raw)              # a list that makes no sense counts as no list: the name is taken as typed
            if not model:
                ok, note = False, "it answered. Now type a model name in my settings" + (f", for example {', '.join(ids[:3])}" if ids else "")
            elif ids and not aimodels.in_list(model, ids):
                # Gone from the list. On this computer, or where the price list says it costs no more, another takes over; otherwise
                # the person picks, from the nearest names.
                use, near = aimodels.other_choice(model, ids, {**aimodels.service_prices(url), **prices}, aimodels.is_local(url))
                aimodels.service_gone(url, model, use)
                ok, note = (True, f"{use} ({model} isn't there any more)") if use else (False, f"it has no model called {model}" + (f". It has {', '.join(near)}. Say use the model, and its name" if near else ""))
            else:
                ok, note = True, model
                aimodels.service_back(url, model); aimodels.note_prices(url, prices, model)
        except urllib.error.HTTPError as e:
            ok, note = False, "the key was not accepted" if e.code in (401, 403) else f"its server answered with error {e.code}"
        except (urllib.error.URLError, OSError, ValueError):
            ok, note = False, "nothing answered at that address"
        ff.save_settings({"key_ok": ok, "key_note": note})
        return ok, note
    key = (ff.unprotect(cfg["claude_key"]) if cfg.get("claude_key") else "") or os.environ.get("ANTHROPIC_API_KEY", "")
    if not key:
        return False, "no key"
    chosen = cfg.get("model") or brain.DEFAULT_MODEL
    try:
        import anthropic
        client = anthropic.Anthropic(api_key=key, timeout=8.0, max_retries=1)
        got = aimodels.within(20.0, lambda: _look_up(client, chosen))
    except ImportError:
        got = None
    if isinstance(got, Exception):
        kind = type(got).__name__; code = aimodels.status_of(got)
        if code == 404 or kind == "NotFoundError" or (code == 403 and aimodels.refresh(client)):
            # Retired, renamed or not open to this key. The key itself is fine: another model stands in, one that costs no more.
            aimodels.refresh(client)
            aimodels._keep("trouble", chosen, {"why": "isn't available with this key", "at": time.time()})
            use = aimodels.usable(chosen)
            ok, note = (True, f"Claude {aimodels.name(use)} ({aimodels.name(chosen)} isn't available with this key)") if use != chosen \
                else (False, "that model was not found. Pick another in my settings, or say what AI models can you use")
        else:
            ok, note = False, {"AuthenticationError": "the key was not accepted", "PermissionDeniedError": "the key may not use that model"}.get(kind, UNREACHED)
    elif got is None:
        ok, note = False, UNREACHED
    else:
        ok, note = True, str(getattr(got, "display_name", "") or got.id)
        if aimodels.trouble(chosen) == "isn't available with this key":
            aimodels._keep("trouble", chosen, None)                                  # it is there again
        threading.Thread(target=aimodels.refresh, args=(client,), name="models", daemon=True).start()      # which other models there are: nobody waits for it
    retry_at[0] = time.monotonic() + 60.0 if note == UNREACHED else 0.0
    ff.save_settings({"key_ok": ok, "key_note": note})
    return ok, note


UNREACHED = "could not reach Claude"
retry_at = [0.0]         # when to look again after there was no answer (the internet was down as Bubbl started, say)


def _look_up(client, model):
    """What the service says about a model, or the error it gave."""
    try:
        return client.models.retrieve(model)
    except Exception as e:
        return e


def offer_newer():
    """A newer model of the kind in use has come out: said once in the bubble, when nothing else is going on. Changes nothing."""
    text = aimodels.offer(ff.load_settings())
    if text:
        print(f"   ({text})"); zoomer.bubble(text, "heard", ttl=20)


def look_again():
    """Called every couple of seconds while Bubbl runs. No answer last time: ask again each minute until there is one. A day since the
    list of Claude's models was read: read it again. Basic mode asks nobody anything."""
    cfg = ff.load_settings()
    if not cfg.get("ai", True) or cfg.get("brain_url"):
        return
    if retry_at[0] and time.monotonic() >= retry_at[0]:
        retry_at[0] = 0.0; ok, note = check_brain()
        if ok:
            zoomer.tint = BRAIN_TINT[brain_kind()]; print(f"   model connected: {note}"); zoomer.bubble("", "linked", ttl=20); _flash_back()
    elif cfg.get("key_ok") is True and aimodels.due():
        def go():
            try:
                key = (ff.unprotect(cfg["claude_key"]) if cfg.get("claude_key") else "") or os.environ.get("ANTHROPIC_API_KEY", "")
                import anthropic
                if key and aimodels.refresh(anthropic.Anthropic(api_key=key, timeout=8.0, max_retries=1)):
                    offer_newer()
            except Exception:
                pass
        aimodels._keep("claude", "asked", time.time()); threading.Thread(target=go, name="models", daemon=True).start()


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
