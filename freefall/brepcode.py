"""BREPcode's own door for assistants. When the BREPcode desktop app is open it listens on this PC only (127.0.0.1:5757),
and takes a small fixed set of requests: read the code, replace or edit it, turn a parameter, point the camera, frame the
model, ask its catalogue. Bubbl uses that instead of clicking around the editor, so a change is one clean step that
the person can undo with Ctrl+Z. Nothing here leaves the PC."""
import json, os, re, sys, urllib.request

PORT = int(os.environ.get("BREPCODE_AGENT_PORT", "5757"))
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


def mac_app():
    """The BREPcode app on a Mac: the copy that is running, else the newest in the Applications folders, else None."""
    try:
        from AppKit import NSWorkspace
        for a in NSWorkspace.sharedWorkspace().runningApplications():
            if re.match(r"brepcode", str(a.localizedName() or ""), re.I) and a.bundleURL() is not None and "Helper" not in str(a.localizedName()):
                return str(a.bundleURL().path())
    except Exception:
        pass
    found = []
    for root in ("/Applications", os.path.expanduser("~/Applications")):
        try:
            found += [os.path.join(root, f) for f in os.listdir(root) if re.match(r"brepcode.*\.app$", f, re.I)]
        except OSError:
            pass
    return max(found, key=os.path.getmtime) if found else None


def start(wait=25.0, show=False):
    """Open the BREPcode app with its door for assistants on, if it is installed here and not already answering. True when it answers.
    show: the person asked to see it, so on a Mac a copy that is already answering is brought to the front too."""
    import subprocess, time
    if alive() and not (show and sys.platform == "darwin"):
        return True
    if sys.platform == "darwin":
        app = mac_app()
        if not app:
            return False
        # -a brings a running copy forward, and gives it a window again when its last one was closed; --agent opens the
        # door when it was not running yet
        subprocess.run(["/usr/bin/open", "-a", app, "--args", "--agent"], timeout=15, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        end = time.time() + wait
        while time.time() < end:
            time.sleep(0.4)
            if alive():
                return True
        return False
    for exe in (os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "brepscript", "BREPcode.exe"), os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "BREPcode", "BREPcode.exe"),
                os.path.join(os.environ.get("ProgramFiles", ""), "BREPcode", "BREPcode.exe")):
        if os.path.exists(exe):
            subprocess.Popen([exe, "--agent"]); end = time.time() + wait
            while time.time() < end:
                time.sleep(0.6)
                if alive():
                    return True
            return False
    return False


# Simple solids, written straight into the editor: no AI and no catalogue needed for a box.
SHAPES = r"octahedron|tetrahedron|pyramid|box|cube|block|brick|plate|slab|cylinder|rod|post|disc|disk|puck|cone|sphere|ball|tube|pipe|ring|washer"
_NUM = r"(\d+(?:\.\d+)?)"


def simple_shape(words):
    """A plain solid from a spoken description: "a box 30 by 20 by 10", "a cylinder radius 10 height 30", "a ball".
    Returns {"kind", "dims", "label", "code"} or None when it is not one of the simple solids."""
    t = " " + words.lower().replace("millimetres", "").replace("millimeters", "").replace(" mm", "").replace(" x ", " by ") + " "
    m = re.search(r"\b(" + SHAPES + r")\b", t)
    if not m or re.search(r"\b(?:for|holder|stand|with a|hook|clip|organi[sz]er|mount|case|bracket)\b", t):
        return None                                           # "a box for my Raspberry Pi" is a design, not a plain solid
    if re.search(r"\b(?:in|into|inside|on|onto|from|under|beside|next to) (?:the |my |that |this )(?:[\w-]+ ){0,3}?(?:" + SHAPES + r")\b"
                 r"|\b(?:name|text|search|check|message|comment|address|email|input|dialog|subject|reply|chat|drop ?down|combo|list|password|first|last|blog|instagram|facebook) (?:box|block|post)\b", t):
        return None                                           # "put my name in the name box", "the search box", "my last post": something on screen
    word = m.group(1); nums = [float(v) for v in re.findall(_NUM, t)]
    if word in ("octahedron", "pyramid", "tetrahedron"):
        s = nums[0] if nums else 30.0                         # shown as a turning solid; building one is left to the catalogue or a model
        return {"kind": word, "dims": {"s": s}, "label": f"{word.title()}: {s:g} mm across", "code": None}
    named = lambda *names: next((float(v) for n in names for v in re.findall(r"\b" + n + r"(?: of| is|:)? " + _NUM, t) + re.findall(_NUM + r" (?:in |of )?" + n + r"\b", t)), None)
    r = named("radius"); d = named("diameter", "across", "wide"); h = named("height", "tall", "high", "long", "length", "thick")
    if r is None and d is not None: r = d / 2
    if word in ("box", "cube", "block", "brick", "plate", "slab"):
        if word == "cube": x = y = z = (nums[0] if nums else 20.0)
        else: x, y, z = (nums + [None, None, None])[:3]; x = x or 30.0; y = y or (x if len(nums) == 1 else 20.0); z = z or (3.0 if word in ("plate", "slab") else 10.0 if len(nums) != 1 else x)
        return {"kind": "box", "dims": {"x": x, "y": y, "z": z}, "label": f"Box: {x:g} x {y:g} x {z:g} mm",
                "code": f"// A plain box. Every size is a slider.\nconst width = {x:g};   // [1:1:300] across, mm\nconst depth = {y:g};   // [1:1:300] front to back, mm\nconst height = {z:g};   // [1:1:300] tall, mm\nreturn cube([width, depth, height]);"}
    if word in ("sphere", "ball"):
        r = r or (nums[0] / (2 if d is not None else 1) if nums else 15.0)
        return {"kind": "sphere", "dims": {"r": r}, "label": f"Sphere: radius {r:g} mm", "code": f"// A plain sphere.\nconst radius = {r:g};   // [1:1:150] mm\nreturn sphere({{ r: radius }});"}
    rest = [v for v in nums if v not in (r, d, h, (d or 0) / 2)]
    if word == "cone":
        r = r or (rest.pop(0) if rest else 12.0); h = h or (rest.pop(0) if rest else 25.0); top = rest.pop(0) if rest else 0.5
        return {"kind": "cone", "dims": {"r": r, "r2": top, "h": h}, "label": f"Cone: radius {r:g}, height {h:g} mm",
                "code": f"// A plain cone.\nconst bottom = {r:g};   // [1:1:150] bottom radius, mm\nconst top = {top:g};   // [0.5:0.5:150] top radius, mm\nconst height = {h:g};   // [1:1:300] mm\nreturn cylinder({{ r1: bottom, r2: top, h: height }});"}
    if word in ("tube", "pipe", "ring", "washer"):
        r = r or (rest.pop(0) if rest else 12.0); h = h or (rest.pop(0) if rest else (3.0 if word in ("ring", "washer") else 30.0)); wall = named("wall") or (r * 0.35 if word in ("ring", "washer") else 2.0)
        return {"kind": "tube", "dims": {"r": r, "inner": max(0.5, r - wall), "h": h}, "label": f"{word.title()}: {2 * r:g} across, {wall:g} mm wall, {h:g} tall",
                "code": f"// A plain {word}.\nconst outer = {r:g};   // [2:1:150] outer radius, mm\nconst wall = {wall:g};   // [0.5:0.5:50] wall thickness, mm\nconst height = {h:g};   // [1:1:300] mm\n"
                        "return difference(cylinder({ r: outer, h: height }), translate([0, 0, -1], cylinder({ r: outer - wall, h: height + 2 })));"}
    r = r or (rest.pop(0) if rest else 10.0); h = h or (rest.pop(0) if rest else (3.0 if word in ("disc", "disk", "puck") else 30.0))
    return {"kind": "cylinder", "dims": {"r": r, "h": h}, "label": f"Cylinder: radius {r:g}, height {h:g} mm",
            "code": f"// A plain cylinder.\nconst radius = {r:g};   // [1:1:150] mm\nconst height = {h:g};   // [1:1:300] mm\nreturn cylinder({{ r: radius, h: height }});"}


def families(category=None):
    """What the app's catalogue of tested designs covers: [(title, example)]."""
    out = call("catalog_list", timeout=15, **({"category": category} if category else {})); res = []
    for f in (out.get("families") or []):
        if isinstance(f, dict): res.append((str(f.get("title") or f.get("id") or ""), str((f.get("examples") or [""])[0] if isinstance(f.get("examples"), list) else "")))
    return res, (out.get("categories") or {})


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
