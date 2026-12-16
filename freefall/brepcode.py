"""BREPcode's own door for assistants. When the BREPcode desktop app is open it listens on this PC only (127.0.0.1:5757),
and takes a small fixed set of requests: read the code, replace or edit it, turn a parameter, point the camera, frame the
model, ask its catalogue. FreeFall uses that instead of clicking around the editor, so a change is one clean step that
the person can undo with Ctrl+Z. Nothing here leaves the PC."""
import json, os, re, urllib.request

PORT = int(os.environ.get("BREPCODE_AGENT_PORT", "5757"))
VIEWS = ("home", "top", "front", "right", "left", "up", "down", "opposite")
ACTIONS = ("get_state", "set_code", "edit_code", "set_param", "set_view", "fit", "build", "catalog_find")


def call(action, timeout=60, **args):
    """One request to the app. Returns its answer as a dict; {"error": ...} when it cannot be reached or refuses."""
    try:
        if action == "ping":
            req = urllib.request.Request(f"http://127.0.0.1:{PORT}/ping")
        else:
            req = urllib.request.Request(f"http://127.0.0.1:{PORT}/command", data=json.dumps({"action": action, **args}).encode("utf-8"),
                                         headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8") or "{}")
    except Exception as e:
        return {"error": f"BREPcode is not reachable ({type(e).__name__}). Is the BREPcode app open?"}


def alive():
    return "error" not in call("ping", timeout=0.6)


def params(state=None):
    """The model's named parameters: [(name, value)]."""
    state = state or call("get_state", timeout=8)
    out = []
    for p in state.get("params") or []:
        if isinstance(p, dict) and p.get("name") is not None:
            out.append((str(p["name"]), p.get("value")))
    return out


def _words(s):
    return re.findall(r"[a-z0-9]+", re.sub(r"([a-z])([A-Z])", r"\1 \2", str(s)).lower())


def find_param(spoken, state=None):
    """The parameter a spoken name means: "width" -> W or width, "back height" -> backH. Looks at names and their notes."""
    state = state or call("get_state", timeout=8); best = (0.0, None); code = str(state.get("code") or "")
    want = [w for w in _words(spoken) if w not in ("the", "my", "a", "of", "its", "value", "size", "dimension", "parameter")]
    for p in state.get("params") or []:
        if not isinstance(p, dict):
            continue
        name = str(p.get("name", "")); own = _words(name)
        # The note the author wrote beside it in the code says what a short name means: "const W = 30;  // width across the wall"
        note = re.search(r"^\s*(?:const|let|var)?\s*" + re.escape(name) + r"\s*=[^\n/]*//\s*(?:\[[^\]]*\])?\s*([^\n]*)", code, re.M)
        have = own + _words(p.get("label", "")) + _words(p.get("comment", "")) + _words(p.get("description", "")) + (_words(note.group(1)) if note else [])
        if not want or not have:
            continue
        hit = sum(1.0 if w in have else 0.6 if any(h.startswith(w) or w.startswith(h) for h in have if len(h) > 2 and len(w) > 2) else 0.0 for w in want) / len(want)
        if any(w in own for w in want): hit = max(hit, 0.9)                # its own name was said
        if name.lower() == "".join(want): hit += 1.0
        if hit > best[0]:
            best = (hit, name)
    return best[1] if best[0] >= 0.5 else None


def brief(state, code_chars=6000):
    """What a model needs to know about the window: status, size, parameters and the code itself."""
    if "error" in state:
        return state["error"]
    st = state.get("status") or {}; lines = [f"BREPcode model: {state.get('name') or 'untitled'}", f"Build: {st.get('kind', '?')} {str(st.get('text', ''))[:200]}".strip()]
    if state.get("size"): lines.append(f"Size (mm): {state['size']}")
    ps = params(state)
    if ps: lines.append("Parameters: " + ", ".join(f"{n} = {v}" for n, v in ps[:30]))
    code = str(state.get("code") or "")
    lines.append("Code:\n" + (code if len(code) <= code_chars else code[:code_chars] + f"\n... ({len(code) - code_chars} more characters)"))
    return "\n".join(lines)
