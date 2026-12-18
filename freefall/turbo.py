"""Turbo: a second, very fast chat model that works beside the main one.

Paste a key from a fast service (Groq, Cerebras, Gemini, OpenRouter, xAI, OpenAI or Anthropic) and Bubbl knows which
service it is from the way the key starts, finds that service's address, and picks a quick model it offers. From then on
the two share the work: short, plain requests, quick look-ups and "fix that" go to the turbo model, which answers in a
fraction of the time; long, many-step jobs stay with the main model you chose. If the turbo model fails or cannot use
tools, the request quietly goes to the main model instead, so turning turbo on never makes anything stop working.

Settings (settings.json): turbo (on/off), turbo_key (stored protected, like the other keys), turbo_url, turbo_model.
Environment variables work too: GROQ_API_KEY, CEREBRAS_API_KEY, GEMINI_API_KEY, XAI_API_KEY, OPENROUTER_API_KEY.
"""
import json
import os
import re
import time

import brain

# How a key starts -> (service, address, words a quick model's name contains, best first)
PROVIDERS = [
    ("gsk_",    "Groq",       "https://api.groq.com/openai/v1",                          ["llama-3.3-70b", "gpt-oss-120b", "llama-4", "qwen", "llama"]),
    ("csk-",    "Cerebras",   "https://api.cerebras.ai/v1",                              ["gpt-oss-120b", "llama-3.3-70b", "qwen-3", "llama"]),
    ("AIza",    "Gemini",     "https://generativelanguage.googleapis.com/v1beta/openai", ["flash-lite", "flash"]),
    ("AQ.",     "Gemini",     "https://generativelanguage.googleapis.com/v1beta/openai", ["flash-lite", "flash"]),
    ("sk-or-",  "OpenRouter", "https://openrouter.ai/api/v1",                            ["google/gemini-2.5-flash", "gemini-2.5-flash", "flash"]),
    ("xai-",    "xAI",        "https://api.x.ai/v1",                                     ["fast", "mini", "grok"]),
    ("sk-ant-", "Anthropic",  "claude",                                                  ["claude-haiku-5-5"]),
    ("sk-",     "OpenAI",     "https://api.openai.com/v1",                               ["mini", "nano"]),
]
ENV_KEYS = ("GROQ_API_KEY", "CEREBRAS_API_KEY", "GEMINI_API_KEY", "XAI_API_KEY", "OPENROUTER_API_KEY")
NOT_CHAT = re.compile(r"embed|whisper|tts|speech|audio|guard|moderation|image|vision-only|transcribe|rerank|dall|realtime", re.I)


def provider_of(key):
    """(service, address, preferences) for a key, or None if its shape is not one we know."""
    key = (key or "").strip()
    for prefix, name, url, prefs in PROVIDERS:
        if key.startswith(prefix):
            return name, url, prefs
    return None


def pick_model(ids, prefs):
    """The first listed model whose name holds one of the preferred words, else the first chat model, else ''."""
    chat = [i for i in ids if i and not NOT_CHAT.search(i)]
    for want in prefs:
        hit = [i for i in chat if want.lower() in i.lower()]
        if hit:
            return sorted(hit, key=len)[0]          # the plain name over long dated variants
    return chat[0] if chat else ""


def _unprotect(v):
    try:
        import freefall
        return freefall.unprotect(v)
    except Exception:
        return ""


def settings():
    path = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "Bubbl", "settings.json")
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def key_in_use(cfg=None):
    cfg = cfg if cfg is not None else settings()
    k = _unprotect(cfg["turbo_key"]) if cfg.get("turbo_key") else ""
    if not k:
        k = next((os.environ[e] for e in ENV_KEYS if os.environ.get(e)), "")
    return k.strip()


def setup(key, save):
    """Work out the service and a quick model for a key, and save them. Returns (ok, words for the person)."""
    found = provider_of(key)
    if not found:
        return False, "I don't recognise that key. Turbo works with Groq, Cerebras, Gemini, OpenRouter, xAI, OpenAI and Anthropic keys."
    name, url, prefs = found
    if url == "claude":
        save({"turbo_url": "claude", "turbo_model": prefs[0], "turbo": True})
        return True, f"Turbo is on with Anthropic's {prefs[0]}."
    try:
        status, out = brain.http("GET", url.rstrip("/") + "/models", headers={"Authorization": f"Bearer {key}"}, timeout=10.0)
    except OSError:
        return False, f"I couldn't reach {name}."
    if status in (401, 403):
        return False, f"{name} did not accept that key."
    if status >= 400:
        return False, f"{name} answered with error {status}."
    try:
        listed = json.loads(out.decode("utf-8"))
        ids = [str(m.get("id", "")).split("models/", 1)[-1] for m in (listed.get("data") or listed.get("models") or []) if isinstance(m, dict)]
    except ValueError:
        ids = []
    model = pick_model(ids, prefs) or (prefs[0] if "/" in prefs[0] else "")
    if not model:
        return False, f"{name} answered, but I couldn't find a chat model there."
    save({"turbo_url": url, "turbo_model": model, "turbo": True})
    return True, f"Turbo is on: {name}, {model}."


def lane(cfg=None):
    """(address, model, key, service) of the turbo model when it is on and set up, else None."""
    cfg = cfg if cfg is not None else settings()
    if not cfg.get("turbo", True) or not cfg.get("ai", True):
        return None
    key = key_in_use(cfg)
    if not key:
        return None
    url, model = cfg.get("turbo_url") or "", cfg.get("turbo_model") or ""
    found = provider_of(key)
    if not url and found:
        url = found[1]
    if not model and found:
        model = found[2][0] if (found[1] == "claude" or "/" in found[2][0]) else ""
    if not url or not model:
        return None
    return url, model, key, (found[0] if found else "turbo")


def ask(prompt, max_tokens=400, cfg=None, timeout=20):
    """One quick question to the turbo model. Returns the text, or None."""
    t = lane(cfg)
    if not t:
        return None
    url, model, key, _ = t
    if url == "claude":
        try:
            import anthropic
            resp = anthropic.Anthropic(api_key=key, timeout=float(timeout), max_retries=1).messages.create(
                model=model, max_tokens=max_tokens, messages=[{"role": "user", "content": prompt}])
            return next((b.text for b in resp.content if b.type == "text"), "") or None
        except Exception:
            return None
    t0 = time.perf_counter()
    out = brain.ask_openai(prompt, url, model, key, max_tokens=max_tokens, timeout=timeout)
    print(f"   (turbo {model}: {(time.perf_counter() - t0) * 1000:.0f} ms)")
    return out


def warm(cfg=None):
    t = lane(cfg)
    if t and t[0] != "claude":
        brain.warm(t[0], t[2])


# What a short, plain request looks like: few words, one step. Long or many-part jobs stay with the main model.
MANY = re.compile(r"\b(?:and then|after that|then|draft|write|reply|summar|diagram|explain|every|each|all of|compare|plan|organi[sz]e|research)\b", re.I)


def suits(command):
    return len(command.split()) <= 16 and not MANY.search(command)


def suits_screen(command):
    """Steering the screen: the fast model only for one plain action ("click Videos", "scroll down", "open the first
    result"). Copying, pasting, comments, text, typing, finding and anything in several steps go to the main model: the
    fast one typed search words into a comment box and pressed Shift+Right ninety times (2026-12-17)."""
    c = re.sub(r"^(?:(?:ok|okay|great|alright|so|now|actually|please|can you|could you|will you)[,.!]?\s+)+", "", command.strip(), flags=re.I)
    return (len(c.split()) <= 9 and bool(re.match(r"^(?:click|tap|press|open|scroll|go back|go forward|go to|play|pause|close|select|choose|switch to|show me)\b", c, re.I))
            and not re.search(r"\b(?:copy|paste|cut|comment|comments|text|paragraph|sentence|words|find|search|type|write|then|and then|after that|highlight|reply|email|message)\b", c, re.I)
            and not MANY.search(c))


def protect(text):
    """Store a secret the way the bubble menu does: Windows DPAPI, readable only by this Windows account. Hex, or ''."""
    import ctypes
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]
    raw = text.encode("utf-8")
    src = BLOB(len(raw), ctypes.cast(ctypes.create_string_buffer(raw, len(raw)), ctypes.POINTER(ctypes.c_char))); out = BLOB()
    if not ctypes.windll.crypt32.CryptProtectData(ctypes.byref(src), None, None, None, None, 0, ctypes.byref(out)):
        return ""
    data = ctypes.string_at(out.pbData, out.cbData); ctypes.windll.kernel32.LocalFree(out.pbData)
    return data.hex()


# "JEV mode" is a different thing (a decision model, jev.py); turbo is a fast chat model.
_NAME = r"(?:turbo (?:ai|key|model|brain)|fast (?:ai|model|brain)|turbo lane)"
SWITCH = re.compile(r"^(?:turn |switch )?(?P<a>on |off )?(?:the )?" + _NAME + r"(?: mode)?(?: (?P<b>on|off))?$"
                    r"|^(?P<c>use|stop using) (?:the )?" + _NAME + r"(?: mode)?$", re.I)
SET = re.compile(r"^(?:set up|use|add|save|take) (?:the |my )?(?:key (?:that )?(?:i|i've|i have) (?:just )?copied|copied key|key on the clipboard|clipboard key|"
                 r"(?:groq|grok|cerebras|gemini|openrouter|open router|xai|x ai|openai|open ai|anthropic|turbo) key)(?: (?:for|as) (?:the )?" + _NAME.replace("(?:", "(?:turbo|", 1) + r"(?: mode)?)?$"
                 r"|^(?:set up|turn on|start) (?:the )?turbo(?: mode)? (?:with|from|using) (?:the )?(?:key i copied|clipboard|copied key)$", re.I)
STATUS = re.compile(r"^(?:is|are) (?:the )?turbo(?: mode| model| ai)? (?:on|working|set up|connected)$|^which turbo(?: model)?(?: are you using)?$", re.I)
