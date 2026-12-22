"""The inside of a window that Bubbl builds: Bubbl's own frame (title bar buttons, the editor) and, in a sealed box in the
middle, the HTML that was asked for. page_view.py puts this on screen; freefall/pages.py decides what goes in it.

THE SEALED BOX. The HTML may have been written by an AI, so it is treated as a stranger's:
  - it runs in an iframe with sandbox="allow-scripts" and nothing else: no pop-ups, no dialogs, no forms, no downloads, no way
    to steer the window, and an origin of its own, so it cannot read or touch the frame round it;
  - RULES (a content security policy, which the box inherits) lets nothing load from anywhere: no internet, no files, no other
    pages. Pictures and sounds only from inside the page itself (data:);
  - camera, microphone, location, clipboard and the rest are switched off by name (NO_DEVICES);
  - all it is told is PREAMBLE's `Bubbl` object: the time, a count, its colours, and a small note of its own (64 KB).
What it can send back is listed in the shell's onmessage: a note to keep, a click on a counter, an error. Anything else is ignored.
"""
import json

RULES = ("default-src 'none'; script-src 'unsafe-inline' 'unsafe-eval'; style-src 'unsafe-inline'; img-src data: blob:; font-src data:; "
         "media-src data: blob:; connect-src 'none'; frame-src 'none'; worker-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'")
NO_DEVICES = "; ".join(f"{d} 'none'" for d in ("camera", "microphone", "geolocation", "display-capture", "clipboard-read", "clipboard-write", "midi", "usb",
                                               "serial", "hid", "payment", "fullscreen", "gamepad", "screen-wake-lock", "publickey-credentials-get"))

# What every page finds waiting for it. Kept in step with the build_window tool in freefall/brain.py, which tells the AI about it.
PREAMBLE = r"""
(() => {
  const up = parent, post = up.postMessage.bind(up), subs = [];
  let st = {mode: ""}, at = performance.now(), saved = null, errs = 0;
  for (const k of ["RTCPeerConnection", "webkitRTCPeerConnection", "RTCDataChannel", "WebTransport"]) { try { Object.defineProperty(window, k, {value: undefined}); } catch (e) {} }
  const since = () => (performance.now() - at) / 1000;
  const two = n => String(n).padStart(2, "0");
  const hms = (s, long) => { s = Math.max(0, Math.round(s)); const h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60; return (h || long ? h + ":" : "") + two(m) + ":" + two(s % 60); };
  const B = {
    get mode() { return st.mode || ""; }, get running() { return !!st.on; }, get label() { return st.label || ""; },
    get total() { return st.total || 0; }, get paused() { return !!st.paused; }, get ringing() { return !!st.ringing; },
    get left() { return !st.on ? 0 : st.paused ? st.left : Math.max(0, st.left - since()); },
    get elapsed() { return st.mode === "stopwatch" ? (st.on ? st.elapsed + (st.paused ? 0 : since()) : 0) : Math.max(0, B.total - B.left); },
    get count() { return st.count || 0; }, get saved() { return saved; }, get vars() { return Object.assign({}, vars); },
    text(s, long) { return hms(s, long); },
    onTick(f) { if (typeof f === "function") subs.push(f); },
    add(n) { post({t: "count", d: Number(n) || 0}, "*"); },
    save(v) { saved = v; let s = ""; try { s = JSON.stringify(v) || "null"; } catch (e) { return false; } if (s.length > 65536) return false; post({t: "save", v: s}, "*"); return true; },
    read() {                                   // one answer for whatever this window is for: a timer, a clock, a stopwatch or a count
      const r = {mode: B.mode, label: B.label, paused: B.paused, ringing: B.ringing, running: B.running, text: "", frac: 1, seconds: 0};
      if (r.mode === "timer") { const l = B.left; r.seconds = l; r.text = hms(Math.ceil(l - 0.001), B.total >= 3600); r.frac = B.total ? l / B.total : (r.running ? 0 : 1); }
      else if (r.mode === "stopwatch") { r.seconds = B.elapsed; r.text = hms(Math.floor(r.seconds)); r.frac = 1 - (r.seconds % 60) / 60; }
      else if (r.mode === "counter") { r.seconds = B.count; r.text = String(B.count); r.frac = 1; }
      else { const d = new Date(), h = d.getHours(); r.mode = "clock"; r.seconds = h * 3600 + d.getMinutes() * 60 + d.getSeconds() + d.getMilliseconds() / 1000;
             r.text = (st.h24 ? two(h) : String(h % 12 || 12)) + ":" + two(d.getMinutes()) + ":" + two(d.getSeconds()); r.ampm = st.h24 ? "" : h < 12 ? "AM" : "PM"; r.frac = 1 - (r.seconds % 3600) / 3600; }
      return r;
    }
  };
  const vars = {};
  const setVars = v => { for (const k in v) { vars[k] = v[k]; document.documentElement.style.setProperty("--" + k, v[k]); } };
  Object.defineProperty(window, "Bubbl", {value: Object.freeze(B)});
  // Pages expect localStorage; the sealed box has none. This one lasts as long as the window's note does.
  const shelf = {}; const keep = () => B.save({__ls: Object.assign({}, shelf)});
  const LS = {getItem: k => (k in shelf ? shelf[k] : null), setItem: (k, v) => { shelf[k] = String(v); keep(); }, removeItem: k => { delete shelf[k]; keep(); },
              clear: () => { for (const k in shelf) delete shelf[k]; keep(); }, key: i => Object.keys(shelf)[i] ?? null, get length() { return Object.keys(shelf).length; }};
  for (const k of ["localStorage", "sessionStorage"]) { try { Object.defineProperty(window, k, {value: LS}); } catch (e) {} }
  const oops = (m, l) => { if (errs++ < 5) post({t: "err", m: String(m).slice(0, 300), l: l || 0}, "*"); };
  addEventListener("error", e => {
    let m = e.message || "something did not load";
    if (/^script error/i.test(m) && !e.lineno) {                         // WebKit gives a sealed box no details: find what can be found
      m = "a script stopped with an error (this web view gives no details): look for a name that is not defined, or an element used before it is there";
      for (const s of document.scripts) if (!s.type || /javascript/.test(s.type)) { try { new Function(s.textContent); } catch (x) { m = String(x); } }
    }
    oops(m, e.lineno);
  });
  addEventListener("unhandledrejection", e => oops(e.reason && e.reason.message || e.reason));
  addEventListener("securitypolicyviolation", e => oops("blocked: this window cannot reach " + (e.blockedURI || "that") + " (" + e.effectiveDirective + "). Put everything inside the page."));
  addEventListener("message", e => {
    if (e.source !== up) return; const m = e.data || {};
    if (m.t === "state") { st = m.s || {}; at = performance.now(); }
    else if (m.t === "vars") setVars(m.v || {});
    else if (m.t === "ping") post({t: "pong", n: m.n}, "*");
  });
  const first = __FIRST__; st = first.state || st; setVars(first.vars || {}); saved = first.saved ?? null;
  if (saved && saved.__ls) Object.assign(shelf, saved.__ls);
  let frame = 0; const run = () => { frame = 0; if (subs.length) { const r = B.read(); for (const f of subs) { try { f(r); } catch (e) { oops(e.message, 0); subs.splice(subs.indexOf(f), 1); } } } next(); };
  const next = () => { if (!frame) frame = requestAnimationFrame(run); };
  addEventListener("DOMContentLoaded", () => { post({t: "up"}, "*"); next(); });
  setInterval(() => { if (document.hidden) { cancelAnimationFrame(frame); run(); } }, 1000);     // behind other windows it still keeps up, once a second
})();
"""

SHELL = r"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="__RULES__"><title>Bubbl</title><style>
:root{color-scheme:dark;--ink:#06080c;--line:rgba(125,211,252,.22);--txt:#eef3f9;--dim:#9fb0c6;--sky:#7dd3fc}
*{box-sizing:border-box}html,body{margin:0;height:100%;background:var(--ink);color:var(--txt);font:13px/1.35 "Segoe UI",-apple-system,"Helvetica Neue",Arial,sans-serif;overflow:hidden}
body{display:grid;grid-template:minmax(0,1fr) auto/minmax(0,1fr) auto}
#stage{position:relative;grid-area:1/1;min-width:0}
iframe{position:absolute;inset:0;width:100%;height:100%;border:0;background:#06080c;display:block}
#bar{grid-area:2/1;display:flex;align-items:center;gap:6px;padding:4px 8px;border-top:1px solid var(--line);min-width:0;background:linear-gradient(90deg,rgba(125,211,252,.07),rgba(196,181,253,.07),rgba(251,207,232,.05))}
#name{flex:1;min-width:0;overflow:hidden;white-space:nowrap;text-overflow:ellipsis;color:var(--dim)}
button{font:inherit;color:var(--txt);background:rgba(255,255,255,.07);border:1px solid rgba(255,255,255,.1);border-radius:8px;padding:3px 9px;cursor:pointer;white-space:nowrap}
button:hover{background:rgba(125,211,252,.18)}button:focus-visible,input:focus-visible,textarea:focus-visible,select:focus-visible{outline:2px solid var(--sky);outline-offset:1px}
button:disabled{opacity:.4;cursor:default}button.on{border-color:var(--sky);background:rgba(125,211,252,.2)}
#over{position:absolute;inset:0;border:0;border-radius:0;background:transparent;display:none;align-items:flex-start;justify-content:center;padding:3% 0 0;cursor:pointer}
#over span{background:#ffb870;color:#1a0f02;font-weight:700;border-radius:99px;padding:6px 16px;box-shadow:0 4px 24px rgba(0,0,0,.5)}
#stuck{position:absolute;inset:0;display:none;flex-direction:column;gap:10px;align-items:center;justify-content:center;text-align:center;padding:16px;background:var(--ink)}
#side{grid-area:1/2/3/3;width:290px;border-left:1px solid var(--line);display:none;flex-direction:column;gap:8px;padding:10px 12px;overflow:auto;background:#0b1017}
.edit #side{display:flex}#side h2{font-size:12px;margin:0 0 5px;color:var(--dim);font-weight:600}
.row{display:flex;gap:6px;flex-wrap:wrap;align-items:center}.sw{width:24px;height:24px;border-radius:50%;padding:0;border:2px solid rgba(255,255,255,.25)}.sw.on{border-color:#fff;box-shadow:0 0 0 2px var(--sky)}
input[type=color]{width:34px;height:26px;padding:0;border:1px solid rgba(255,255,255,.2);border-radius:6px;background:none}input[type=range]{flex:1;min-width:90px;accent-color:var(--sky)}
input[type=text]{flex:1;min-width:0;font:inherit;color:var(--txt);background:#06080c;border:1px solid rgba(255,255,255,.16);border-radius:8px;padding:5px 8px}
textarea{flex:1;min-height:90px;width:100%;resize:none;font:12px/1.45 Consolas,Menlo,"DejaVu Sans Mono",monospace;color:#dce7f3;background:#06080c;border:1px solid rgba(255,255,255,.16);border-radius:8px;padding:8px;tab-size:2;white-space:pre;overflow:auto}
#code{display:flex;flex-direction:column;flex:1;min-height:135px}#msg{color:#ffb870;min-height:1.3em;overflow-wrap:anywhere}
@media(max-width:330px){.wide{display:none}#bar,#tools{gap:4px}#bar{padding:3px 5px}}@media(max-width:235px){.mid,#name{display:none}#bar{justify-content:space-between}button{padding:2px 6px}}@media(max-height:150px){#bar{padding:1px 6px;font-size:11px}button{padding:1px 7px}}
</style></head><body>
<div id="stage"><button id="over" aria-label="Stop the timer"><span>Click to stop</span></button>
<div id="stuck"><div id="why">This page stopped responding, so Bubbl closed it.</div><div class="row"><button id="again">Try again</button><button id="safe">Go back to the last one that worked</button></div></div></div>
<div id="bar"><span id="name"></span><span id="tools" class="row" style="flex-wrap:nowrap"></span><button id="edit" title="Change how it looks">Edit</button></div>
<aside id="side" aria-label="Editor">
<div id="stylebox"><h2>Style</h2><div class="row" id="looks"></div></div>
<div><h2>Color</h2><div class="row" id="colors"></div></div>
<div><h2>Background</h2><div class="row" id="grounds"></div></div>
<div><h2><label for="scale">Size of what's inside</label></h2><div class="row"><input type="range" id="scale" min="0.5" max="1.6" step="0.05"></div></div>
<div id="code"><h2><label for="html">The HTML. Changes show as you type</label></h2><textarea id="html" spellcheck="false" autocomplete="off" wrap="off"></textarea><div id="msg" role="status"></div></div>
<div class="row"><button id="undo">Undo</button><button id="orig">Original</button></div>
<div class="row"><input type="text" id="as" maxlength="40" placeholder="Name this look" aria-label="Name this look"><button id="save">Save</button></div>
</aside>
<script>
const $ = id => document.getElementById(id), out = [], NODEV = "__NODEV__", PRE = __PRE__, RULES = "__RULES__";
const COLORS = ["#7dd3fc", "#ff9f43", "#4ade80", "#f87171", "#c4b5fd", "#fbcfe8", "#facc15", "#ffffff"], GROUNDS = ["#06080c", "#13233a", "#2a1410", "#12261a", "#241a38", "#f4f1ea"];
let page = {}, lines = 0, frame = null, gen = 0, up = false, sent = 0, heard = 0, waits = 0, budget = 0, spill = 0, editing = false, typing = 0, varing = 0, dirty = false;
const say = (what, more) => out.push(Object.assign({t: "act", what}, more || {}));
function build(html) {                       // the page, with Bubbl's part put first so that it is there before anything else runs
  const first = JSON.stringify({state: page.state, vars: page.vars, saved: page.saved ?? null}).replace(/</g, "\\u003c");
  const head = '<meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="' + RULES + '"><style>:root{--bg:#06080c;--ink:#eef3f9;--accent:#7dd3fc;--scale:1}html,body{margin:0;height:100%;background:var(--bg);color:var(--ink)}</style><scr' + 'ipt>' + PRE.replace("__FIRST__", () => first) + '</scr' + 'ipt>';
  const doc = html.replace(/^\s*<!doctype[^>]*>/i, ""); lines = head.split("\n").length - 1;      // so an error can name the line as the person sees it
  return "<!DOCTYPE html>" + (/<head[^>]*>/i.test(doc) ? doc.replace(/<head[^>]*>/i, m => m + head) : /<html[^>]*>/i.test(doc) ? doc.replace(/<html[^>]*>/i, m => m + "<head>" + head + "</head>") : "<html><head>" + head + "</head><body>" + doc + "</body></html>");
}
function load() {
  if (frame) frame.remove();
  gen++; up = false; heard = sent = waits = 0; $("msg").textContent = ""; $("stuck").style.display = "none";
  frame = document.createElement("iframe"); frame.setAttribute("sandbox", "allow-scripts"); frame.setAttribute("allow", NODEV); frame.title = page.title || "Page"; frame.referrerPolicy = "no-referrer";
  frame.srcdoc = build(page.html || ""); $("stage").insertBefore(frame, $("over"));
}
const tell = m => { if (frame && frame.contentWindow) frame.contentWindow.postMessage(m, "*"); };
addEventListener("message", e => {
  if (!frame || e.source !== frame.contentWindow) return;
  if (++budget > 400) { spill++; return; }                            // a page that never stops talking is not listened to
  const m = e.data; if (!m || typeof m !== "object") return;
  if (m.t === "up") { if (!up) { up = true; out.push({t: "alive", gen}); if (!editing && !(page.state && page.state.mode)) frame.focus(); } }
  else if (m.t === "pong") heard = Math.max(heard, Number(m.n) || 0);
  else if (m.t === "err") { const s = String(m.m).slice(0, 300) + (Number(m.l) > lines ? " (line " + (Number(m.l) - lines) + ")" : ""); $("msg").textContent = s; out.push({t: "err", m: s, gen}); }
  else if (m.t === "count" && page.state && page.state.mode === "counter") { const d = Math.trunc(Number(m.d)); if (d && Math.abs(d) <= 1000) say("count", {d}); }
  else if (m.t === "save" && typeof m.v === "string" && m.v.length <= 65536) { try { page.saved = JSON.parse(m.v); } catch (x) { return; } page.note = m.v; }
});
setInterval(() => {                                                    // is the page still answering?
  if (page.note !== undefined) { out.push({t: "note", v: page.note}); delete page.note; }
  budget = 0;
  if (!frame) return;
  if (sent > heard) waits++; else waits = 0;
  if (waits >= __PATIENCE__) { frame.remove(); frame = null; $("stuck").style.display = "flex"; $("over").style.display = "none"; out.push({t: "stuck", gen}); return; }
  sent++; tell({t: "ping", n: sent});
}, 1000);
function tools() {
  const s = page.state || {}, T = $("tools"), want = [];
  if (s.mode === "timer" && s.ringing) want.push(["\u21bb", "again", "Start it over"], ["Stop", "stop", "Stop the timer"]);
  else if (s.mode === "timer" && s.on) want.push(s.paused ? ["Go", "resume", "Carry on"] : ["Pause", "pause", "Pause the timer"], ["+1 min", "add", "Add a minute", "wide"], ["\u21bb", "again", "Start it over", "mid"], ["Stop", "stop", "Stop the timer"]);
  else if (s.mode === "timer") for (const n of [1, 5, 10, 25]) want.push([n + " min", "start", "Start " + n + " minutes", n > 5 ? "wide" : "", {n}]);
  else if (s.mode === "counter") want.push(["\u2212", "count", "Take one off", "", {d: -1}], ["+", "count", "Add one", "", {d: 1}], ["0", "zero", "Back to nothing"]);
  else if (s.mode === "stopwatch") want.push(s.on && !s.paused ? ["Stop", "watch", "Stop the stopwatch"] : ["Start", "watch", "Start the stopwatch"]);
  const key = JSON.stringify(want); if (T.dataset.key === key) return; T.dataset.key = key; T.textContent = "";
  for (const [txt, what, tip, cls, more] of want) { const b = document.createElement("button"); b.textContent = txt; b.title = tip; b.setAttribute("aria-label", tip); if (cls) b.className = cls; b.onclick = () => say(what, more); T.append(b); }
  $("over").style.display = s.ringing ? "flex" : "none";
}
function paint() {
  $("name").textContent = (page.title || "") + (page.state && page.state.label && page.state.label !== page.title ? ": " + page.state.label : ""); tools();
  if ($("over").style.display !== (page.state && page.state.ringing ? "flex" : "none")) $("over").style.display = page.state && page.state.ringing ? "flex" : "none";
  document.body.classList.toggle("edit", editing); $("edit").classList.toggle("on", editing); $("edit").textContent = editing ? "Done" : "Edit";
  if (!editing) return;
  if (document.activeElement !== $("html") && $("html").value !== page.html) $("html").value = page.html || "";
  $("scale").value = (page.vars || {}).scale || 1; $("undo").disabled = !page.undos; $("orig").disabled = !page.undos;
  const chips = (id, list, key) => { const R = $(id), now = String((page.vars || {})[key] || "").toLowerCase(); if (!R.childElementCount) { for (const c of list) { const b = document.createElement("button"); b.className = "sw"; b.style.background = c; b.dataset.c = c; b.setAttribute("aria-label", key + " " + c); b.onclick = () => setVar(key, c); R.append(b); } const i = document.createElement("input"); i.type = "color"; i.value = /^#[0-9a-f]{6}$/.test(now) ? now : "#7dd3fc"; i.setAttribute("aria-label", "Any " + key); i.oninput = () => setVar(key, i.value); R.append(i); } for (const b of R.querySelectorAll(".sw")) b.classList.toggle("on", b.dataset.c === now); };
  chips("colors", COLORS, "accent"); chips("grounds", GROUNDS, "bg");
  const L = $("looks"), k = JSON.stringify([page.looks, page.look]); $("stylebox").style.display = (page.looks || []).length ? "" : "none";
  if (L.dataset.k !== k) { L.dataset.k = k; L.textContent = ""; for (const [id, name] of page.looks || []) { const b = document.createElement("button"); b.textContent = name; if (id === page.look) b.className = "on"; b.onclick = () => { typing = 0; dirty = false; document.activeElement.blur(); say("look", {id}); }; L.append(b); } }
}
const light = c => { const n = parseInt(c.slice(1), 16); return (n >> 16) * .3 + (n >> 8 & 255) * .59 + (n & 255) * .11 > 140; };
function setVar(k, v) {
  page.vars = Object.assign({}, page.vars, {[k]: v}); if (k === "bg") page.vars.ink = light(v) ? "#14181f" : "#eef3f9";
  tell({t: "vars", v: page.vars}); paint(); clearTimeout(varing); varing = setTimeout(() => say("vars", {v: page.vars}), 500);
}
$("scale").oninput = e => setVar("scale", e.target.value);
$("html").oninput = () => { dirty = true; clearTimeout(typing); typing = setTimeout(() => { page.html = $("html").value; load(); setTimeout(() => { if (dirty) { dirty = false; say("html", {v: page.html}); } }, 900); }, 450); };
$("html").onkeydown = e => { if (e.key === "Tab" && !e.shiftKey) { e.preventDefault(); e.target.setRangeText("  ", e.target.selectionStart, e.target.selectionEnd, "end"); e.target.oninput(); } if (e.key === "Escape") $("edit").focus(); };
$("edit").onclick = () => { editing = !editing; say("editing", {on: editing}); paint(); };
$("undo").onclick = () => { dirty = false; say("undo"); }; $("orig").onclick = () => { dirty = false; say("original"); };
$("save").onclick = () => { const n = $("as").value.trim(); if (n) { say("save", {name: n}); $("as").value = ""; } else $("as").focus(); };
$("as").onkeydown = e => { if (e.key === "Enter") $("save").click(); };
$("over").onclick = () => say("hush"); $("again").onclick = load; $("safe").onclick = () => say("undo");
window.Shell = {
  poll() { const o = out.splice(0); return JSON.stringify({ev: o, w: innerWidth, h: innerHeight, f: document.hasFocus()}); },
  recv(list) { for (const m of list) {
    if (m.t === "page") { const same = m.html === undefined || m.html === page.html; Object.assign(page, m); if ("title" in m) document.title = m.title; if ("editing" in m) editing = m.editing; if (!same || !frame) load(); else tell({t: "vars", v: page.vars}); if (document.activeElement !== $("html") || !same) $("html").value = page.html; }
    if (m.t === "state") { page.state = m.state; tell({t: "state", s: m.state}); }
    if (m.t === "msg") $("msg").textContent = m.text;
  } paint(); return "ok"; }
};
</script></body></html>"""


def shell(patience=8):
    """The whole window, ready to show. patience: seconds a page may go without answering before it is taken away."""
    js = lambda s: json.dumps(s).replace("</", "<\\/").replace("<!--", "<\\!--")
    return SHELL.replace("__PRE__", js(PREAMBLE)).replace("__RULES__", RULES).replace("__NODEV__", NO_DEVICES).replace("__PATIENCE__", str(int(patience)))
