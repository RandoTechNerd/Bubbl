"""The AI setups Bubbl can improve itself with: a small directory of what they are, how to spot each one on this
computer, how to tell whether it is signed in, and how to hand it work.

Used by selfedit.py (which runs the work and checks it) and steer/improve.py (which asks the person). Nothing here ever
reads a password, a key or another tool's sign-in file: the tools are asked with their own "am I signed in" commands.

  claude, codex, opencode, gemini   coding tools with a command that takes one request, works and stops
  t3                                T3 Code. It drives the coding tools above with their own sign-ins, so Bubbl goes to
                                    one of those directly. Its own `t3 thread` command can neither set what the agent may
                                    do (new threads start in the project's own mode, "Full access" unless changed) nor
                                    stop a run, so it is not used for this. (Read in T3 Code's docs and source, 2026-12-21.)
  local                             a model on this computer (Ollama, LM Studio, or a local address in settings);
                                    Bubbl does the coding agent's part itself (selfagent.py)
  api                               the AI key Bubbl already has; the same built-in agent
  hand                              any other tool: Bubbl prepares a folder and the request, the person runs their tool on
                                    it, and Bubbl checks what comes back
  custom                            "self_edit_cmd" in settings: a command written by hand

settings.json: "improve_with" is the one the person picked (missing: work it out, ask when there is a real choice).
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time

HOME = os.path.expanduser("~")
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# id -> name said out loud, the words people use for it (speech recognition included), what it costs, where to get it, how to sign in
SETUPS = {
    "claude":   {"name": "Claude Code", "said": r"(?:the )?(?:claude|clawed|cloud|clod) ?code(?: cli)?|the claude (?:command|cli|terminal)", "exe": "claude",
                 "page": "https://claude.com/claude-code", "signin": "open a terminal, type claude, and sign in"},
    "codex":    {"name": "Codex", "said": r"(?:open ?ai(?:'s)? )?(?:codex|codecs|code x)(?: cli)?", "exe": "codex",
                 "page": "https://developers.openai.com/codex/cli", "signin": "open a terminal and type: codex login"},
    "opencode": {"name": "OpenCode", "said": r"open ?code(?: cli)?", "exe": "opencode",
                 "page": "https://opencode.ai", "signin": "open a terminal and type: opencode auth login"},
    "gemini":   {"name": "Gemini CLI", "said": r"(?:google(?:'s)? )?gemini (?:cli|c l i|command(?: line)?|code)", "exe": "gemini",
                 "page": "https://geminicli.com", "signin": "open a terminal, type gemini, and sign in"},
    "t3":       {"name": "T3 Code", "said": r"(?:the )?(?:t ?3|tee three|t three|t-3)(?: ?code| chat code)?", "exe": "t3",
                 "page": "https://t3.codes", "signin": "sign in to Claude Code or Codex, which T3 Code runs for you"},
    "local":    {"name": "a local model", "said": r"(?:my |the |a |an )?(?:local|offline|on[- ]device)(?: ai)?(?: models?| llms?| one)?|(?:o ?llama|olama)|(?:l ?m|lm|elm) studio",
                 "exe": "", "page": "https://ollama.com", "signin": "start Ollama or LM Studio and load a model"},
    "api":      {"name": "your AI key", "said": r"(?:my |the |your |an? )?(?:own )?(?:(?:ai|claude|anthropic|open ?ai|gemini|open ?router) )?(?:api(?: key)?|a p i(?: key)?|key)|the ai (?:you|that you) (?:already )?(?:have|use)|your own ai",
                 "exe": "", "page": "", "signin": "paste a key in my settings, under AI and API keys"},
    "hand":     {"name": "another tool, by hand", "said": r"(?:another|a different|some other|my own) (?:tool|app|agent|harness|one|editor)|(?:something|anything) else|by hand|cursor|windsurf|copilot|cline|zed|aider|antigravity|the claude (?:desktop )?app",
                 "exe": "", "page": "", "signin": ""},
    "custom":   {"name": "your own command", "said": r"my (?:own )?(?:custom )?command|the command in (?:my )?settings", "exe": "", "page": "", "signin": ""},
}
TOOLS = ("claude", "codex", "opencode", "gemini")                    # each takes one request on its own, works, and stops
T3_RUNS = ("claude", "codex", "opencode")                            # the ones of those T3 Code drives
SERVERS = (("Ollama", "http://127.0.0.1:11434"), ("LM Studio", "http://127.0.0.1:1234"))
KEYISH = re.compile(r"(?:_API_KEY|_AUTH_TOKEN|_ACCESS_TOKEN|_SECRET|_PASSWORD|_TOKEN)$", re.I)


# ------------------------------------------------------------------ finding them
def search_path():
    """Where commands live, beyond what this process was given: an app started from the desktop gets a short PATH, and a tool
    installed a minute ago is not on the PATH of a Bubbl that was already running."""
    env = os.environ
    more = [os.path.join(HOME, *p) for p in ((".local", "bin"), (".claude", "local"), (".npm-global", "bin"), (".bun", "bin"), (".opencode", "bin"),
                                             (".volta", "bin"), (".t3", "bin"), ("Library", "pnpm"), (".local", "share", "pnpm"))]
    more += sorted(glob.glob(os.path.join(HOME, ".nvm", "versions", "node", "*", "bin")), reverse=True)[:1]
    if sys.platform == "win32":
        more += [os.path.join(env[k], *p) for k, p in (("APPDATA", ("npm",)), ("LOCALAPPDATA", ("pnpm",)), ("USERPROFILE", ("scoop", "shims")),
                                                       ("LOCALAPPDATA", ("Microsoft", "WinGet", "Links")), ("ProgramFiles", ("nodejs",))) if env.get(k)]
    else:
        more += ["/opt/homebrew/bin", "/usr/local/bin"]
    have = [p for p in env.get("PATH", "").split(os.pathsep) if p]
    return os.pathsep.join(have + [p for p in more if p not in have and os.path.isdir(p)])


def exe(which):
    """The path of a coding tool's command, or None."""
    name = SETUPS[which]["exe"]
    return shutil.which(name, path=search_path()) if name else None


def has_t3():
    """T3 Code is here: its command, its app, or the folder it keeps its things in."""
    if exe("t3") or os.path.isdir(os.path.join(HOME, ".t3")):
        return True
    places = ["/Applications/T3 Code*.app", os.path.join(HOME, "Applications", "T3 Code*.app")]
    if os.environ.get("LOCALAPPDATA"):
        places.append(os.path.join(os.environ["LOCALAPPDATA"], "Programs", "*t3*code*"))
    return any(glob.glob(p) for p in places)


def is_local(url):
    host = (url or "").lower().split("//")[-1].split("/")[0]
    host = host[1:].split("]")[0] if host.startswith("[") else host.split(":")[0]
    return bool(host) and (host in ("localhost", "::1") or host.endswith(".local") or bool(re.match(r"^(?:127\.|10\.|192\.168\.|172\.(?:1[6-9]|2\d|3[01])\.)", host)))


def has_key(cfg):
    """Bubbl's own AI can be used from here: a Claude key, or another service with an address and a model name."""
    if cfg.get("brain_url"):
        return not is_local(cfg["brain_url"]) and bool(cfg.get("brain_model"))
    return bool(cfg.get("claude_key") or os.environ.get("ANTHROPIC_API_KEY"))


def _get(url, timeout=1.0):
    import urllib.request
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))           # this computer's own servers: never through a proxy
    with opener.open(url, timeout=timeout) as r:
        return json.loads(r.read(4_000_000).decode("utf-8"))


NOT_FOR_CODE = re.compile(r"embed|whisper|tts|speech|rerank|guard|moderation|bge-|minilm|ocr|vision-only", re.I)
GOOD_AT_CODE = ("coder", "devstral", "codestral", "gpt-oss", "deepseek", "qwen", "glm", "gemma", "mistral", "llama")


def local_model(cfg, timeout=1.0):
    """(address, model, server name) of a model on this computer or network that can be used now, or None. The one in settings
    first ("improve_local", then a local main AI), then Ollama, then LM Studio, and the model there most suited to code."""
    picked = cfg.get("improve_local") or {}
    if is_local(cfg.get("brain_url")):
        places = [("your local model", re.sub(r"/v1/?$", "", cfg["brain_url"].rstrip("/")), cfg.get("brain_model", ""))]
    else:
        places = []
    if picked.get("url"):
        places.insert(0, ("your local model", re.sub(r"/v1/?$", "", str(picked["url"]).rstrip("/")), str(picked.get("model") or "")))
    places += [(n, u, "") for n, u in SERVERS if u not in [p[1] for p in places]]
    found = [None] * len(places)

    def look(i, name, url, model):
        try:
            ids = [str(m.get("id", "")) for m in _get(url + "/v1/models", timeout).get("data") or [] if isinstance(m, dict)]
        except Exception:
            return
        ids = [i_ for i_ in ids if i_ and not NOT_FOR_CODE.search(i_)]
        if model and (model in ids or model + ":latest" in ids):
            found[i] = (url, model, name)
        elif not model and ids:
            found[i] = (url, min(ids, key=lambda x: next((n for n, w in enumerate(GOOD_AT_CODE) if w in x.lower()), 99)), name)
    ts = [threading.Thread(target=look, args=(i, *p), daemon=True) for i, p in enumerate(places)]
    for t in ts: t.start()
    end = time.monotonic() + timeout + 0.5
    for t in ts: t.join(max(0.0, end - time.monotonic()))
    return next((f for f in list(found) if f), None)


# ------------------------------------------------------------------ running their commands
OWN_KEYS = {"claude": ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"), "gemini": ("GEMINI_API_KEY", "GOOGLE_API_KEY")}      # a key that can be a tool's whole sign-in


def child_env(cfg=None, own_key=(), extra=None):
    """The environment a coding tool is started with. Bubbl puts the person's saved Claude key in its own environment, and a
    tool started from here would pick it up and spend it instead of using the plan it is signed in to. So keys are left out,
    except the names in own_key: a tool that has no other sign-in, or (True) a command the person wrote themselves."""
    env = {k: v for k, v in os.environ.items() if own_key is True or k in (own_key or ()) or k == "CLAUDE_CODE_OAUTH_TOKEN" or not KEYISH.search(k)}      # (that one is a plan's sign-in)
    if cfg and cfg.get("claude_key") and env.get("ANTHROPIC_API_KEY"):
        try:
            import freefall as ff
            mine = ff.unprotect(cfg["claude_key"])
        except Exception:
            mine = env["ANTHROPIC_API_KEY"]
        if env["ANTHROPIC_API_KEY"] == mine:
            env.pop("ANTHROPIC_API_KEY")                              # that one is Bubbl's, not the tool's
    env["PATH"] = search_path()
    env.pop("PYTHONPATH", None)
    env.update(extra or {})
    return env


def _run(args, timeout=10.0, env=None):
    """A short question to a tool ("are you signed in"). Returns (exit code or None, what it printed). Never waits past the limit."""
    out = []
    try:
        p = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=env, cwd=HOME, text=True,
                             encoding="utf-8", errors="replace", creationflags=NO_WINDOW, start_new_session=sys.platform != "win32")
    except OSError as e:
        return None, str(e)
    t = threading.Thread(target=lambda: out.append(p.stdout.read(200_000)), daemon=True); t.start()
    try:
        p.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        stop_tree(p)
        return None, "no answer"
    t.join(1.0)
    return p.returncode, "".join(out)


def stop_tree(proc):
    """Stop a tool and everything it started. (On Windows the command is often a small script that starts the real program:
    ending only the script would leave the program editing files.)"""
    try:
        if sys.platform == "win32":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, timeout=10, creationflags=NO_WINDOW)
        else:
            import signal
            for sig in (signal.SIGTERM, signal.SIGKILL):
                try:
                    os.killpg(proc.pid, sig)
                except (ProcessLookupError, PermissionError):
                    break
                try:
                    proc.wait(timeout=2.0)
                except subprocess.TimeoutExpired:
                    pass
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        proc.kill()
    except OSError:
        pass
    try:
        proc.wait(timeout=3.0)
    except (OSError, subprocess.SubprocessError):
        pass


# ------------------------------------------------------------------ are they ready
def look(which, cfg):
    """{"state": "ready" | "signed out" | "missing" | "unsure", "pays": "plan" | "key" | "free" | "own", "note": ...} for one setup.
    Costs nothing: it runs the tool's own status command, or asks a local server for its list of models."""
    def ans(state, pays="own", note="", **more): return {"id": which, "state": state, "pays": pays, "note": note, **more}
    if which == "custom":
        return ans("ready" if cfg.get("self_edit_cmd") else "missing")
    if which == "hand":
        return ans("ready", "own")
    if which == "api":
        if not has_key(cfg):
            return ans("missing", "key")
        if not cfg.get("ai", True):
            return ans("missing", "key", "I'm in basic mode, so I don't use your key. Say AI mode first")
        if cfg.get("key_ok") is False:
            return ans("signed out", "key", str(cfg.get("key_note") or "the key was not accepted"))
        return ans("ready", "key", cfg.get("brain_model") if cfg.get("brain_url") else (cfg.get("model") or "Claude"))
    if which == "local":
        m = local_model(cfg)
        return ans("ready", "free", m[1], model=m) if m else ans("missing", "free", "no local model is running")
    if which == "t3":
        return ans("ready", "plan") if has_t3() else ans("missing")
    path = exe(which)
    if not path:
        return ans("missing")
    if which == "claude":
        for own in ((), OWN_KEYS["claude"]):                                    # its own sign-in first; a key in its environment only when that is all it has
            code, out = _run([path, "auth", "status"], env=child_env(cfg, own_key=own))
            try:
                got = json.loads(out[out.index("{"): out.rindex("}") + 1])
            except ValueError:
                return ans("unsure", "own", "no answer" if code is None else "")       # an older version without that command: found out when it runs
            if got.get("loggedIn"):
                return ans("ready", "key" if "key" in str(got.get("authMethod", "")).lower() else "plan", own_key=list(own))
        return ans("signed out")
    if which == "codex":
        code, out = _run([path, "login", "status"], env=child_env(cfg))
        if code == 0:
            return ans("ready", "key" if re.search(r"api key", out, re.I) else "plan")
        try:                                                          # a model service of their own in its settings needs no sign-in
            with open(os.path.join(os.environ.get("CODEX_HOME") or os.path.join(HOME, ".codex"), "config.toml"), encoding="utf-8") as f:
                if re.search(r"^\s*(?:model_provider|oss_provider)\s*=", f.read(200_000), re.M): return ans("unsure")
        except OSError:
            pass
        return ans("signed out") if code is not None and re.search(r"not logged in", out, re.I) else ans("unsure", "own", "no answer" if code is None else "")
    if which == "opencode":
        code, out = _run([path, "auth", "list"], env=child_env(cfg))
        n = re.search(r"(\d+) credentials?", out)
        if code == 0 and n and int(n.group(1)) > 0:
            return ans("ready", "own")
        return ans("unsure", "own", "no answer" if code is None else "it may use a local or a free model")       # it can work with no sign-in at all
    if which == "gemini":
        own = bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"))
        if own:
            return ans("ready", "key", own_key=list(OWN_KEYS["gemini"]))
        return ans("unsure" if os.path.exists(os.path.join(HOME, ".gemini", "settings.json")) else "signed out", "key")
    return ans("missing")


def look_all(cfg, which=TOOLS + ("t3", "local", "api")):
    """look() at several at once, side by side. {id: answer}. One that never answers counts as "unsure"."""
    out = {}
    def one(w):
        try:
            out[w] = look(w, cfg)
        except Exception as e:
            out[w] = {"id": w, "state": "unsure", "pays": "own", "note": type(e).__name__}
    ts = {w: threading.Thread(target=one, args=(w,), daemon=True) for w in which}
    for t in ts.values(): t.start()
    end = time.monotonic() + 24.0
    for t in ts.values(): t.join(max(0.0, end - time.monotonic()))
    return {w: out.get(w) or {"id": w, "state": "unsure", "pays": "own", "note": "no answer"} for w in which}


def quick(cfg):
    """The setup that would be used, from what can be seen at once (no commands run, nothing asked): an id, or None."""
    if cfg.get("improve_with") in SETUPS:
        return cfg["improve_with"]
    if cfg.get("self_edit_cmd"):
        return "custom"
    for w in TOOLS:
        if exe(w):
            return w
    if is_local(cfg.get("brain_url")):
        return "local"
    return "api" if has_key(cfg) and cfg.get("ai", True) else None


def choices(cfg, seen):
    """The setups worth offering, best first: coding tools that are ready, then a local model, then the key. When a coding
    tool is ready the rest are only offered if asked for, so nobody is asked a question with an obvious answer."""
    tools = [w for w in TOOLS if seen.get(w, {}).get("state") == "ready"] or [w for w in TOOLS if seen.get(w, {}).get("state") == "unsure"]
    if tools:
        return tools
    rest = [w for w in ("local", "api") if seen.get(w, {}).get("state") == "ready"]
    if "local" in rest and is_local(cfg.get("brain_url")):
        return ["local"]                                              # a local model already is this person's main AI
    return rest


def name(which, seen=None):
    """What to call a setup out loud. The key and the local model say which one."""
    got = (seen or {}).get(which) or {}
    if which == "api" and got.get("note"):
        return f"your AI key ({got['note']})"
    if which == "local" and got.get("model"):
        return f"{got['model'][1]} on {got['model'][2]}" if got["model"][2] != "your local model" else f"your local model, {got['model'][1]}"
    return SETUPS[which]["name"] if which in SETUPS else str(which)


# ------------------------------------------------------------------ how people say it
_SAID = [(w, re.compile(rf"^(?:{s['said']})$", re.I)) for w, s in SETUPS.items()]
_ANY = "|".join(f"(?:{s['said']})" for s in SETUPS.values())
_SELF = r"(?:improv(?:e|ing) (?:yourself|bubbl|bubble)|self[- ]improve(?:ment)?|(?:your )?(?:self )?improvements?|(?:chang|updat|upgrad)(?:e|ing) yourself|coding(?: agent| tool)?)"
USE = re.compile(rf"^(?:please )?(?:use|switch to|change to|go with|set) (?P<w>{_ANY}) (?:to|for|when(?:ever)?(?: you(?:'re| are)?)?|as your|with) (?:your )?{_SELF}(?: from now on)?$"
                 rf"|^(?:please )?(?:improve|update|change|upgrade) yourself (?:with|using|through|via|by using) (?P<x>{_ANY})(?: from now on)?$"
                 rf"|^(?:please )?(?:use|switch to|change to) (?P<v>{_ANY}) as (?:your|the) coding (?:agent|tool)$", re.I)
USE_AND = re.compile(rf"^(?:please )?(?:improve|update|change|teach|upgrade|fix|modify) yourself (?:with|using|through|via) (?P<w>{_ANY})[\s,:]+(?:so (?:that )?|to |and )(?P<rest>.+)$", re.I)
WHICH = re.compile(rf"^(?:what|which)(?: (?:ai|one|tool|agent|coding agent|coding tool|harness|setup))? (?:do|are|would|will) you (?:use|using|going to use) (?:to|for|when you) (?:your )?{_SELF}$"
                   r"|^(?:what(?:'s| is)|which is) your coding (?:agent|tool)$|^(?:what|which) coding (?:agent|tool) (?:do|are) you us(?:e|ing)$"
                   rf"|^how do you (?:improve|change|update) yourself$", re.I)
CHANGE = re.compile(rf"^(?:change|switch|pick|choose|set(?: up)?) (?:what|which(?: ai| tool| one)?|the (?:ai|tool|agent)|how) you (?:use to |use for |)(?:your )?{_SELF}(?: with)?$"
                    r"|^(?:change|switch|pick|choose|set up) (?:your|the|my|a)(?: different| new)? coding (?:agent|tool)$", re.I)


def named(text):
    """The setup a few words name ("claude code", "the api key", "ollama"), or None."""
    t = re.sub(r"^(?:(?:um|uh|oh|okay|ok|just|please|let'?s|i(?:'d| would)? (?:want|like|prefer|use|have)(?: to)?|use|go with|with|try|probably|maybe|the one (?:called|named))[\s,]+)+", "", (text or "").strip(" .!?,"), flags=re.I)
    t = re.sub(r"[\s,]+(?:please|thanks|for now|i think|i guess|is fine|then)$", "", t, flags=re.I).strip(" .!?,")
    hit = next((w for w, rx in _SAID if rx.match(t)), None)
    if hit is None and re.match(r"^claude$", t, re.I):
        return "claude"
    return hit


def wanted(plain):
    """What a sentence asks about the setups: ("use", id, rest of the request or ""), ("which", None, ""), ("change", None, "") or None."""
    p = (plain or "").strip(" .!?")
    m = USE_AND.match(p)
    if m and named(m.group("w")):
        return "use", named(m.group("w")), m.group("rest").strip()
    m = USE.match(p)
    if m:
        w = named(m.group("w") or m.group("x") or m.group("v"))
        return ("use", w, "") if w else None
    if WHICH.match(p):
        return "which", None, ""
    return ("change", None, "") if CHANGE.match(p) else None


# A change that waits: made in a tool the person ran by hand, or finished while nobody was there to say yes.
CHECK = re.compile(r"^(?:check|try|test|look at|show me|finish) (?:my|the|your|that|this) (?:changes?|improvements?|edits?)(?: now)?$|^(?:the|my) (?:changes?|improvements?) (?:is|are) (?:done|ready|finished)$", re.I)
KEEP = re.compile(r"^(?:keep|yes,? keep) (?:the|that|your|my|this) (?:changes?|improvements?|edits?)$", re.I)
DROP = re.compile(r"^(?:drop|forget|cancel|discard|throw away) (?:the|that|your|my|this) (?:changes?|improvements?|edits?)$", re.I)


# ------------------------------------------------------------------ handing them the work
def command(which, path, folder, rules_file, last_file):
    """(arguments, extra environment, what follows the request on standard input) for a coding tool. The request itself always
    goes in on standard input: on Windows these commands are small scripts, and a sentence with quotes or line breaks in it
    does not survive being passed to one as an argument.

    Each is held to the same thing: read and edit files in this one folder, nothing else."""
    if which == "claude":
        # acceptEdits says yes to edits inside the folder it runs in, and only there. Anything else that would ask is refused.
        return ([path, "-p", "--output-format", "json", "--permission-mode", "acceptEdits", "--tools", "Read,Edit,Write,Glob,Grep",
                 "--strict-mcp-config", "--no-session-persistence", "--append-system-prompt-file", rules_file], {}, "")
    if which == "codex":
        # Codex edits by running commands, so it gets its own sandbox: writing in this folder only, and no network.
        return ([path, "exec", "--sandbox", "workspace-write", "--skip-git-repo-check", "--ephemeral", "--color", "never",
                 "-c", "sandbox_workspace_write.network_access=false", "-c", "sandbox_workspace_write.exclude_slash_tmp=true",
                 "-c", "sandbox_workspace_write.exclude_tmpdir_env_var=true", "-c", 'web_search="disabled"', "-o", last_file, "-"], {}, "rules")
    if which == "opencode":
        may = {"*": "deny", "read": "allow", "edit": "allow", "glob": "allow", "grep": "allow", "list": "allow", "external_directory": "deny"}
        return [path, "run"], {"OPENCODE_PERMISSION": json.dumps(may), "OPENCODE_DISABLE_AUTOUPDATE": "1"}, "rules"
    if which == "gemini":
        return [path, "--approval-mode", "auto_edit", "--skip-trust", "--policy", os.path.join(os.path.dirname(rules_file), "policy.toml"), "-o", "json"], {}, "rules"
    raise ValueError(which)


def answer(which, out, last_file=""):
    """(did it work or None when it does not say, its last words) from what a tool printed."""
    if which in ("claude", "gemini"):
        try:
            got = json.loads(out[out.index("{"): out.rindex("}") + 1])
        except ValueError:
            return None, out.strip()
        if which == "claude":
            return not got.get("is_error"), str(got.get("result") or "")
        err = got.get("error")
        return not err, str((err or {}).get("message") if isinstance(err, dict) else err or got.get("response") or "")
    if which == "codex" and last_file and os.path.exists(last_file):
        try:
            with open(last_file, encoding="utf-8", errors="replace") as f:
                return None, f.read().strip()
        except OSError:
            pass
    return None, re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", out).strip()


SIGNED_OUT = re.compile(r"not logged in|not signed in|please run /login|log ?in (?:again|required)|sign(?:ed)? in (?:again|required)|unauthori[sz]ed|\b401\b|no credential|"
                        r"authentication(?:_error| failed| required)|invalid (?:x-)?api[- ]key|incorrect api key|session (?:has )?expired|set an auth method|token (?:has )?expired", re.I)
LIMIT = re.compile(r"usage limit|session limit|weekly limit|rate.?limit|quota|\b429\b|credit balance|insufficient (?:funds|credit|quota)|billing", re.I)
