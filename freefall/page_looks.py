"""The ready-made looks for a clock, timer, counter or stopwatch: they work with no AI and no internet.

Each one is an ordinary page, written the way Bubbl asks an AI to write them (see build_window in brain.py), so any of them
opens in the editor and can be changed. A look draws whatever Bubbl.read() says; it never keeps time itself. A new one is a page
here, a name in LOOKS and the words for it in page_words.LOOK_WORDS."""

# A canvas that always fits the window, sharp on any screen. draw(c, w, h, r, dt) is called every frame.
_CANVAS = r"""<canvas id="c"></canvas><style>canvas{position:fixed;inset:0;width:100%;height:100%;display:block}</style>
<script>
const cv = document.getElementById("c"), c = cv.getContext("2d"); let was = performance.now();
const css = k => getComputedStyle(document.documentElement).getPropertyValue("--" + k).trim();
const rgb = (hex, a = 1) => { const n = parseInt((hex || "#7dd3fc").slice(1), 16); return `rgba(${n >> 16},${n >> 8 & 255},${n & 255},${a})`; };
Bubbl.onTick(r => {
  const d = Math.min(3, devicePixelRatio || 1), w = innerWidth, h = innerHeight, now = performance.now(), dt = Math.min(0.1, (now - was) / 1000); if (dt < 0.03) return; was = now;      // 30 pictures a second is plenty
  if (cv.width !== Math.round(w * d) || cv.height !== Math.round(h * d)) { cv.width = Math.round(w * d); cv.height = Math.round(h * d); }
  c.setTransform(d, 0, 0, d, 0, 0); c.clearRect(0, 0, w, h); c.save(); draw(c, w, h, r, dt, now / 1000); c.restore();
});
"""

PLAIN = r"""<!DOCTYPE html>
<html><head><title>Plain</title><style>
body{display:grid;place-content:center;justify-items:center;overflow:hidden;font-family:"Segoe UI",-apple-system,"Helvetica Neue",Arial,sans-serif}
#t{font-weight:600;font-variant-numeric:tabular-nums;letter-spacing:-.02em;line-height:1;white-space:nowrap}
#n{color:var(--accent);font-weight:600;min-height:1.3em}
#b{height:max(4px,1.6vmin);border-radius:9px;background:color-mix(in srgb,var(--ink) 14%,transparent);margin-top:5vmin;overflow:hidden}
#b i{display:block;height:100%;border-radius:9px;background:var(--accent);transform-origin:left}
.paused #t{opacity:.55}.ringing #t{color:#ffa44c;animation:p 1s ease-in-out infinite}@keyframes p{50%{opacity:.55}}
</style></head><body><div id="n"></div><div id="t">0:00</div><div id="b"><i></i></div>
<script>
const $ = id => document.getElementById(id); let was = 0;
Bubbl.onTick(r => {
  if (performance.now() - was < 100) return; was = performance.now();
  const text = r.text + (r.ampm ? " " + r.ampm : ""), k = Number(Bubbl.vars.scale || 1);
  if ($("t").textContent !== text) $("t").textContent = text;
  const size = Math.min(innerWidth * .88 / (Math.max(4, text.length) * .56), innerHeight * .52) * k;
  $("t").style.fontSize = size + "px"; $("n").style.fontSize = Math.max(11, size * .17) + "px"; $("b").style.width = Math.min(innerWidth * .84, size * text.length * .56) + "px";
  $("n").textContent = r.ringing ? "Time's up" : r.paused ? "Paused" : r.label;
  $("b").style.visibility = r.mode === "counter" || r.mode === "clock" ? "hidden" : ""; $("b").firstChild.style.transform = `scaleX(${r.frac})`;
  document.body.className = r.ringing ? "ringing" : r.paused ? "paused" : "";
});
document.body.onclick = () => { if (Bubbl.mode === "counter") Bubbl.add(1); };
</script></body></html>"""

SAND = r"""<!DOCTYPE html>
<html><head><title>Sand timer</title></head><body>""" + _CANVAS + r"""
// The glass: two bulbs that meet at a neck. Sand in the top falls as the time goes; turning the glass over starts it again.
let turn = 0, angle = 0, last = null, grains = [];
const half = y => { const t = Math.min(1, Math.abs(y)); return .035 + .43 * Math.pow(Math.sin(Math.min(1, t * 1.18) * Math.PI / 2), 1.55) * (t > .9 ? 1 - Math.pow((t - .9) / .1, 2) * .2 : 1); };   // half its width, neck to end
const glass = (from, to, inset) => { const p = []; for (let i = 0; i <= 40; i++) { const y = from + (to - from) * i / 40; p.push([Math.max(.012, half(y) - inset), y]); } return p; };
const area = (() => { const a = [0]; for (let i = 1; i <= 200; i++) { const x = half(i / 200) - .03; a.push(a[i - 1] + x * x); } return a.map(v => v / a[200]); })();       // how much a bulb holds, by height
const level = f => { let i = 0; while (i < 200 && area[i] < f) i++; return i / 200; };
function shape(pts) { c.beginPath(); pts.forEach(([x, y], i) => i ? c.lineTo(x, y) : c.moveTo(x, y)); for (let i = pts.length - 1; i >= 0; i--) c.lineTo(-pts[i][0], pts[i][1]); c.closePath(); }
function draw(c, w, h, r, dt, now) {
  const col = css("accent"), k = Number(Bubbl.vars.scale || 1), H = Math.min(h * .4, w * .62) * Math.min(1.2, k), words = Math.max(12, Math.min(w * .16, h * .085)), f = Math.max(0, Math.min(1, r.frac));
  if (last !== null && f - last > .2 && r.mode === "timer") { turn = 1; angle = Math.PI; }        // started, or started again: the glass is turned over
  last = f; if (turn > 0) { turn = Math.max(0, turn - dt / .9); const e = turn * turn * (3 - 2 * turn); angle = Math.PI * e; } else angle = 0;
  c.translate(w / 2, h * .46); c.rotate(angle); c.scale(H, H);
  const g = c.createLinearGradient(-.5, 0, .5, 0); g.addColorStop(0, "#5b3a1c"); g.addColorStop(.3, "#c98f4e"); g.addColorStop(.55, "#8a5a2b"); g.addColorStop(1, "#43290f");
  c.fillStyle = g; for (const x of [-.49, .43]) { c.beginPath(); c.roundRect(x, -1, .06, 2, .02); c.fill(); }
  c.save(); shape(glass(-.95, .95, 0)); c.fillStyle = "rgba(190,225,255,.07)"; c.fill(); c.clip();
  const sand = c.createLinearGradient(-.4, 0, .4, 0); sand.addColorStop(0, rgb(col, .72)); sand.addColorStop(.45, rgb(col, 1)); sand.addColorStop(1, rgb(col, .62)); c.fillStyle = sand;
  const upside = turn > 0, top = upside ? 1 - f : f, bot = 1 - top;
  if (top > .002) { const y = -level(top) * .93, dip = Math.min(.12, -y * .5) * (r.running && !r.paused && !upside ? 1 : .35); const p = glass(-.012, y, .03);          // the top, dipping where it runs out
    c.beginPath(); c.moveTo(-.008, 0); for (const [x, yy] of p) c.lineTo(-x, yy); c.quadraticCurveTo(0, y + dip * 2, p[40][0], y); for (let i = 40; i >= 0; i--) c.lineTo(p[i][0], p[i][1]); c.closePath(); c.fill(); }
  if (bot > .002) { const fill = level(1 - Math.min(1, bot)) * .93, y = Math.max(.1, fill), wide = half(y) - .03, peak = Math.min(.2, (.93 - y) * .9 + .02);                          // the heap below
    c.beginPath(); const p = glass(y, .94, .03); for (const [x, yy] of p) c.lineTo(-x, yy); for (let i = 40; i >= 0; i--) c.lineTo(p[i][0], p[i][1]); c.quadraticCurveTo(wide * .3, y - peak * .75, 0, y - peak); c.quadraticCurveTo(-wide * .3, y - peak * .75, -wide, y); c.closePath(); c.fill();
    if (r.running && !r.paused && !upside && f > 0) { const end = y - peak; c.fillRect(-.007, -.01, .014, end + .01);
      if (grains.length < 26) grains.push({x: 0, y: end, vx: (Math.random() - .5) * .5, vy: -Math.random() * .35});
      for (const s of grains) { s.vy += 2.4 * dt; s.x += s.vx * dt; s.y += s.vy * dt; c.beginPath(); c.arc(s.x, s.y, .0075, 0, 7); c.fill(); } grains = grains.filter(s => s.y < end + peak * Math.min(1, Math.abs(s.x) / Math.max(.05, wide)) + .015); } }
  c.fillStyle = "rgba(255,255,255,.10)"; for (let i = 0; i < 150; i++) { const a = Math.sin(i * 91.7) * 43758.5, b = Math.sin(i * 47.3) * 24634.6, x = (a - Math.floor(a) - .5) * .8, y = (b - Math.floor(b) - .5) * 1.86; const inTop = y < 0 && -y < level(top) * .9, inBot = y > 0 && y > level(1 - bot) * .93 + .04; if (inTop || inBot) c.fillRect(x, y, .008, .008); }
  c.restore();
  shape(glass(-.95, .95, 0)); c.strokeStyle = "rgba(215,238,255,.55)"; c.lineWidth = .014; c.stroke();
  c.beginPath(); glass(-.86, -.2, .06).forEach(([x, y], i) => i ? c.lineTo(-x, y) : c.moveTo(-x, y)); glass(.2, .86, .06).forEach(([x, y], i) => i ? c.lineTo(-x, y) : c.moveTo(-x, y)); c.strokeStyle = "rgba(255,255,255,.28)"; c.lineWidth = .022; c.lineCap = "round"; c.stroke();
  c.fillStyle = g; for (const y of [-1.06, .95]) { c.beginPath(); c.roundRect(-.56, y, 1.12, .11, .035); c.fill(); c.fillStyle = "rgba(255,255,255,.13)"; c.fillRect(-.54, y + .012, 1.08, .016); c.fillStyle = g; }
  c.setTransform(1, 0, 0, 1, 0, 0); const d = Math.min(3, devicePixelRatio || 1); c.scale(d, d);
  c.textAlign = "center"; c.textBaseline = "middle"; c.fillStyle = r.ringing ? "#ffa44c" : css("ink"); c.globalAlpha = r.paused ? .6 : 1; c.font = `600 ${words}px "Segoe UI",-apple-system,"Helvetica Neue",Arial,sans-serif`;
  c.fillText(r.ringing ? "Time's up" : r.text + (r.ampm ? " " + r.ampm : ""), w / 2, Math.min(h - words * .8, h * .46 + H * 1.06 + words * 1.05));
}
</script></body></html>"""

TUBES = r"""<!DOCTYPE html>
<html><head><title>Number tubes</title><style>:root{--accent:#ff9f43}</style></head><body>""" + _CANVAS + r"""
// Glowing wire numbers in glass tubes. Each number is one bent wire, drawn in a box 60 wide and 100 tall.
const WIRE = {"0": "M30 4C10 4 7 26 7 50S10 96 30 96 53 74 53 50 50 4 30 4Z", "1": "M20 18L33 4V96", "2": "M9 26C9 10 20 4 31 4 44 4 52 13 52 26 52 48 20 66 8 96H53", "3": "M10 6H50L27 40C45 38 53 52 53 67 53 86 42 96 29 96 18 96 10 90 7 80",
  "4": "M42 96V4L7 70H54", "5": "M49 4H15L11 44C17 38 24 36 31 36 45 36 53 48 53 65 53 84 43 96 28 96 18 96 11 91 7 82", "6": "M44 4C26 22 8 44 8 68 8 86 17 96 31 96 44 96 53 86 53 70 53 54 44 45 31 45 20 45 11 52 9 62",
  "7": "M8 4H53C36 34 28 62 25 96", "8": "M30 46C18 46 11 37 11 25S18 4 30 4 49 13 49 25 42 46 30 46C15 46 7 57 7 71S15 96 30 96 53 85 53 71 45 46 30 46Z", "9": "M51 38C49 48 40 55 29 55 16 55 7 46 7 30S16 4 29 4C43 4 52 14 52 32 52 56 34 78 16 96", "-": "M12 50H48"};
const P = Object.fromEntries(Object.entries(WIRE).map(([k, v]) => [k, new Path2D(v)])), glow = {};
// Glass, mesh and glow are drawn once for each size and color, then kept as pictures: the tubes cost little however long they run.
const kept = {}, pic = (key, w, h, f) => { if (!kept[key]) { if (Object.keys(kept).length > 60) for (const k in kept) delete kept[k]; const d = Math.min(3, devicePixelRatio || 1), v = document.createElement("canvas"); v.width = Math.ceil(w * d); v.height = Math.ceil(h * d); const g = v.getContext("2d"); g.scale(d, d); f(g); kept[key] = v; } return kept[key]; };
const bulb = (w, h) => { const b = new Path2D(), rad = w * .46; b.moveTo(0, h * .93); b.lineTo(0, rad); b.quadraticCurveTo(0, 0, w * .43, 0); b.quadraticCurveTo(w * .5, -h * .055, w * .57, 0); b.quadraticCurveTo(w, 0, w, rad); b.lineTo(w, h * .93); b.closePath(); return b; };
const place = (g, w, h) => { const z = Math.min(w * .7 / 60, h * .6 / 100); g.translate((w - 60 * z) / 2, h * .16); g.scale(z, z); g.lineCap = g.lineJoin = "round"; return z; };
function back(c, w, h, col) {
  c.fillStyle = "#17120e"; c.beginPath(); c.roundRect(-w * .06, h * .9, w * 1.12, h * .15, w * .1); c.fill(); c.fillStyle = "rgba(255,200,140,.14)"; c.fillRect(0, h * .905, w, h * .012);          // the socket
  const body = bulb(w, h), inside = c.createRadialGradient(w / 2, h * .5, w * .05, w / 2, h * .5, h * .62); inside.addColorStop(0, rgb(col, .30)); inside.addColorStop(.55, rgb(col, .08)); inside.addColorStop(1, "rgba(120,150,180,.05)"); c.fillStyle = inside; c.fill(body);
  c.save(); c.clip(body); c.strokeStyle = "rgba(190,170,150,.10)"; c.lineWidth = Math.max(.5, w * .008); const s = w * .1; for (let a = 0; a < 12; a++) for (let b = 0; b < 20; b++) { const px = a * s * .87, py = h * .13 + b * s * .75; if (py > h * .82) continue; c.beginPath(); for (let q = 0; q < 6; q++) c.lineTo(px + (b % 2 ? s * .43 : 0) + s * .48 * Math.sin(q * Math.PI / 3), py + s * .48 * Math.cos(q * Math.PI / 3)); c.closePath(); c.stroke(); }  // the mesh
  c.fillStyle = "rgba(160,140,120,.30)"; c.fillRect(w * .12, h * .83, w * .76, h * .02); for (const q of [.25, .42, .58, .75]) c.fillRect(w * q, h * .84, w * .02, h * .1); c.restore();
  c.save(); place(c, w, h); c.strokeStyle = "rgba(200,180,160,.075)"; c.lineWidth = 2; for (const q of "8305") c.stroke(P[q]); c.restore();                      // the numbers that are not lit
}
function lit(c, w, h, q, col) { const z = place(c, w, h); c.shadowColor = rgb(col, 1); c.strokeStyle = rgb(col, .30); c.lineWidth = 13; c.shadowBlur = 34 * z; c.stroke(P[q]); c.strokeStyle = rgb(col, .95); c.lineWidth = 5.5; c.shadowBlur = 16 * z; c.stroke(P[q]); c.shadowBlur = 0; c.strokeStyle = "rgba(255,244,224,.92)"; c.lineWidth = 2; c.stroke(P[q]); }
function front(c, w, h) {
  const body = bulb(w, h); c.strokeStyle = "rgba(210,230,255,.28)"; c.lineWidth = Math.max(1, w * .015); c.stroke(body); c.clip(body); const sh = c.createLinearGradient(0, 0, w, 0); sh.addColorStop(.04, "rgba(255,255,255,0)"); sh.addColorStop(.13, "rgba(255,255,255,.20)"); sh.addColorStop(.22, "rgba(255,255,255,.02)"); sh.addColorStop(.9, "rgba(255,255,255,0)"); sh.addColorStop(.96, "rgba(255,255,255,.10)"); c.fillStyle = sh; c.fillRect(0, h * .06, w, h * .83);
}
function tube(x, y, w, h, ch, col, on, now, i) {
  let g = glow[i]; if (!g || g.ch !== ch) g = glow[i] = {ch, old: g ? g.ch : null, t: 1}; g.t = Math.max(0, g.t - .13);
  const m = w * .14, W = w + 2 * m, H = h * 1.14 + m, size = [W, H].map(v => v.toFixed(1)).join(), put = (k, a, f) => { if (a <= 0) return; c.globalAlpha = a; c.drawImage(pic(k + size + col, W, H, g => { g.translate(m, m + h * .03); f(g); }), x - m, y - m - h * .03, W, H); c.globalAlpha = 1; };
  const flick = (.94 + .06 * Math.sin(now * 23 + i * 7) * Math.sin(now * 7.3 + i)) * on;
  put("back", 1, g => back(g, w, h, col)); if (g.old && P[g.old]) put("n" + g.old, g.t * flick, q => lit(q, w, h, g.old, col)); if (P[ch]) put("n" + ch, (1 - g.t) * flick, q => lit(q, w, h, ch, col)); put("front", 1, g => front(g, w, h));
}
function draw(c, w, h, r, dt, now) {
  const col = r.ringing ? "#ff5a36" : css("accent"), text = r.text.replace(/^(\d):(\d\d)$/, "0$1:$2"), k = Number(Bubbl.vars.scale || 1), units = [...text].reduce((a, q) => a + (q === ":" ? .42 : 1.12), 0);
  const tw = Math.min(w * .92 / units, h * .74 / 2.05) * Math.min(1.15, k), th = tw * 2.05; let x = (w - units * tw) / 2 + tw * .06; const y = (h - th * 1.05) / 2, on = r.ringing ? .55 + .45 * Math.sin(now * 7) : r.paused ? .5 : 1;
  const floor = c.createRadialGradient(w / 2, y + th, 0, w / 2, y + th, w * .6); floor.addColorStop(0, rgb(col, .13 * on)); floor.addColorStop(1, rgb(col, 0)); c.fillStyle = floor; c.fillRect(0, 0, w, h);
  [...text].forEach((q, i) => { if (q === ":") { for (const yy of [.4, .62]) { c.beginPath(); c.arc(x + tw * .18, y + th * yy, tw * .055, 0, 7); c.fillStyle = rgb(col, on); c.shadowColor = rgb(col); c.shadowBlur = tw * .25; c.fill(); c.shadowBlur = 0; } x += tw * .42; } else { tube(x, y, tw, th, q, col, on, now, i); x += tw * 1.12; } });
  const under = [r.ringing ? "Time's up" : r.paused ? "Paused" : r.label, r.ampm].filter(Boolean).join("  "); if (under && h - y - th > 22) { const s = Math.max(11, Math.min(20, tw * .22)); c.font = `600 ${s}px "Segoe UI",-apple-system,Arial,sans-serif`; c.textAlign = "center"; c.fillStyle = rgb(col, .8); c.fillText(under, w / 2, Math.min(h - 8, y + th * 1.05 + s * 1.6)); }
}
document.body.onclick = () => { if (Bubbl.mode === "counter") Bubbl.add(1); };
</script></body></html>"""

FUTURE = r"""<!DOCTYPE html>
<html><head><title>Futuristic</title></head><body>""" + _CANVAS + r"""
// Rings that turn at their own speeds round numbers made of cut bars. The bright outer arc is the time left.
const SEG = {0: "abcdef", 1: "bc", 2: "abged", 3: "abgcd", 4: "fgbc", 5: "afgcd", 6: "afgedc", 7: "abc", 8: "abcdefg", 9: "abcdfg", "-": "g"};
const BAR = {a: [0, 0, 1, 0], b: [1, 0, 1, 1], c: [1, 1, 1, 2], d: [0, 2, 1, 2], e: [0, 1, 0, 2], f: [0, 0, 0, 1], g: [0, 1, 1, 1]};
function digit(x, y, s, ch, col, a) {
  for (const k in BAR) { const on = (SEG[ch] || "").includes(k), [x1, y1, x2, y2] = BAR[k], t = s * .085, gap = t * 1.05, ax = x + x1 * s, ay = y + y1 * s, bx = x + x2 * s, by = y + y2 * s, across = y1 === y2, u = across ? 1 : 0, v = across ? 0 : 1;
    c.beginPath(); c.moveTo(ax + u * gap, ay + v * gap); c.lineTo(ax + u * (gap + t) - v * t, ay + v * (gap + t) - u * t); c.lineTo(bx - u * (gap + t) - v * t, by - v * (gap + t) - u * t); c.lineTo(bx - u * gap, by - v * gap); c.lineTo(bx - u * (gap + t) + v * t, by - v * (gap + t) + u * t); c.lineTo(ax + u * (gap + t) + v * t, ay + v * (gap + t) + u * t); c.closePath();
    if (on) { c.shadowColor = rgb(col); c.shadowBlur = s * .3; c.fillStyle = rgb(col, a); } else { c.shadowBlur = 0; c.fillStyle = rgb(col, .07); } c.fill(); } c.shadowBlur = 0;
}
const arc = (r, a, b, w, s) => { c.beginPath(); c.arc(0, 0, r, a, b); c.lineWidth = w; c.strokeStyle = s; c.stroke(); };
function draw(c, w, h, r, dt, now) {
  const ring = r.ringing, col = ring ? "#ff6b4a" : css("accent"), two = "#c4b5fd", T = Math.PI * 2, R = Math.min(w, h) * .43 * Math.min(1.15, Number(Bubbl.vars.scale || 1)), a = r.paused ? .5 : ring ? .6 + .4 * Math.sin(now * 8) : 1, go = r.paused ? 0 : now;
  c.strokeStyle = rgb(col, .05); c.lineWidth = 1; const g = Math.max(18, R / 7); for (let x = w / 2 % g; x < w; x += g) { c.beginPath(); c.moveTo(x, 0); c.lineTo(x, h); c.stroke(); } for (let y = h / 2 % g; y < h; y += g) { c.beginPath(); c.moveTo(0, y); c.lineTo(w, y); c.stroke(); }
  c.translate(w / 2, h / 2); const mid = c.createRadialGradient(0, 0, 0, 0, 0, R * 1.2); mid.addColorStop(0, rgb(col, .14)); mid.addColorStop(1, rgb(col, 0)); c.fillStyle = mid; c.beginPath(); c.arc(0, 0, R * 1.2, 0, 7); c.fill();
  const f = r.mode === "counter" ? (Math.abs(r.seconds) % 10) / 10 : Math.max(0, Math.min(1, r.frac)), s0 = -T / 4;
  for (let i = 0; i < 120; i++) { const q = i / 120, on = q <= f, big = i % 10 === 0, t = s0 + q * T, r1 = R * (big ? .9 : .925); c.beginPath(); c.moveTo(Math.cos(t) * r1, Math.sin(t) * r1); c.lineTo(Math.cos(t) * R * .965, Math.sin(t) * R * .965); c.lineWidth = Math.max(1, R * .009); c.strokeStyle = rgb(col, on ? .85 * a : .14); c.stroke(); }
  c.shadowColor = rgb(col); c.shadowBlur = R * .1; if (f > .001) arc(R, s0, s0 + f * T, Math.max(2, R * .022), rgb(col, a)); const e = s0 + f * T; c.beginPath(); c.arc(Math.cos(e) * R, Math.sin(e) * R, Math.max(2.5, R * .03), 0, 7); c.fillStyle = "#fff"; c.fill(); c.shadowBlur = 0;
  for (const [q, v, n, l, k] of [[.84, .22, 3, .62, col], [.79, -.35, 2, 1.1, two], [.74, .6, 5, .3, col]]) for (let i = 0; i < n; i++) { const t = go * v + i * T / n; arc(R * q, t, t + l, Math.max(1, R * .012), rgb(k, .55)); }
  const sweep = go * 1.1 % T; for (let i = 0; i < 26; i++) arc(R * .87, sweep - i * .022, sweep - i * .022 + .024, R * .05, rgb(col, .16 * (1 - i / 26)));
  const text = r.text, units = [...text].reduce((q, ch) => q + (ch === ":" ? .5 : 1.42), -.42), s = Math.min(R * 1.3 / units, R * .30); let x = -units * s / 2; const y = -s;
  for (const ch of text) { if (ch === ":") { c.fillStyle = rgb(col, a * (r.running && !r.paused && now % 1 > .5 ? .35 : 1)); for (const yy of [.6, 1.4]) c.fillRect(x - s * .02, y + s * yy - s * .07, s * .14, s * .14); x += s * .5; } else { digit(x, y, s, ch, col, a); x += s * 1.42; } }
  const note = (ring ? "TIME'S UP" : r.paused ? "PAUSED" : (r.label || r.ampm || {timer: "REMAINING", clock: "LOCAL TIME", counter: "COUNT", stopwatch: "ELAPSED"}[r.mode] || "")).toUpperCase(), fs = Math.max(9, R * .068);
  c.font = `600 ${fs}px Bahnschrift,"DIN Alternate","Segoe UI","Helvetica Neue",Arial,sans-serif`; c.textAlign = "center"; c.fillStyle = rgb(col, .8); let nx = 0; const gap = fs * .28, wide = [...note].reduce((q, ch) => q + c.measureText(ch).width + gap, -gap); nx = -wide / 2; c.textAlign = "left"; for (const ch of note) { c.fillText(ch, nx, s + fs * 2.1); nx += c.measureText(ch).width + gap; }
}
document.body.onclick = () => { if (Bubbl.mode === "counter") Bubbl.add(1); };
</script></body></html>"""

FACE = r"""<!DOCTYPE html>
<html><head><title>Clock face</title></head><body>""" + _CANVAS + r"""
// A round face with hands. For a timer, the colored slice is the time left.
function hand(t, len, wide, col, back = .12) { c.save(); c.rotate(t); c.beginPath(); c.roundRect(-wide / 2, -len, wide, len * (1 + back), wide / 2); c.fillStyle = col; c.shadowColor = "rgba(0,0,0,.45)"; c.shadowBlur = wide * 1.5; c.shadowOffsetY = wide * .5; c.fill(); c.restore(); }
function draw(c, w, h, r, dt, now) {
  const col = r.ringing ? "#ff8a3d" : css("accent"), ink = css("ink"), T = Math.PI * 2, R = Math.min(w, h) * .45 * Math.min(1.08, Number(Bubbl.vars.scale || 1)), timer = r.mode === "timer" || r.mode === "stopwatch" || r.mode === "counter";
  c.translate(w / 2, h / 2); const rim = c.createLinearGradient(-R, -R, R, R); rim.addColorStop(0, "#5d6b7d"); rim.addColorStop(.5, "#1b2430"); rim.addColorStop(1, "#47546a"); c.fillStyle = rim; c.beginPath(); c.arc(0, 0, R, 0, 7); c.fill();
  c.fillStyle = css("bg"); c.beginPath(); c.arc(0, 0, R * .955, 0, 7); c.fill(); const sh = c.createRadialGradient(-R * .3, -R * .4, 0, 0, 0, R); sh.addColorStop(0, "rgba(255,255,255,.09)"); sh.addColorStop(1, "rgba(255,255,255,0)"); c.fillStyle = sh; c.fill();
  if (timer) { const f = Math.max(0, Math.min(1, r.mode === "counter" ? r.seconds % 100 / 100 : r.frac)); c.beginPath(); c.moveTo(0, 0); c.arc(0, 0, R * .74, -T / 4, -T / 4 + f * T); c.closePath(); c.globalAlpha = r.paused ? .45 : r.ringing ? .6 + .4 * Math.sin(now * 7) : .92; c.fillStyle = col; if (r.ringing) c.arc(0, 0, R * .74, 0, 7); c.fill(); c.globalAlpha = 1; }
  for (let i = 0; i < 60; i++) { const big = i % 5 === 0, t = i / 60 * T; c.save(); c.rotate(t); c.fillStyle = ink; c.globalAlpha = big ? .95 : .4; c.fillRect(-R * (big ? .011 : .005), -R * .92, R * (big ? .022 : .01), R * (big ? .085 : .04)); c.restore(); }
  c.textAlign = "center"; c.textBaseline = "middle"; c.fillStyle = ink; const font = (s, b = 600) => { c.font = `${b} ${s}px "Segoe UI",-apple-system,"Helvetica Neue",Arial,sans-serif`; };
  if (!timer) { font(R * .15); for (let i = 1; i <= 12; i++) c.fillText(i, Math.sin(i / 12 * T) * R * .74, -Math.cos(i / 12 * T) * R * .74 + R * .01);
    const s = r.seconds; hand(s / 43200 * T, R * .48, R * .05, ink); hand(s % 3600 / 3600 * T, R * .7, R * .034, ink); hand(Math.floor(s % 60) / 60 * T, R * .78, R * .014, col, .2); c.fillStyle = col; c.beginPath(); c.arc(0, 0, R * .035, 0, 7); c.fill(); }
  else { c.fillStyle = css("bg"); c.beginPath(); c.arc(0, 0, R * .42, 0, 7); c.fill(); c.fillStyle = ink; font(Math.min(R * .26, R * 1.25 / Math.max(4, r.text.length))); c.fillText(r.text, 0, r.label || r.paused || r.ringing ? -R * .04 : 0); font(R * .075); c.fillStyle = col; c.fillText(r.ringing ? "Time's up" : r.paused ? "Paused" : r.label.slice(0, 18), 0, R * .17); }
}
document.body.onclick = () => { if (Bubbl.mode === "counter") Bubbl.add(1); };
</script></body></html>"""

# id -> (the name people see, the page, its own colours, the window it opens in)
LOOKS = {
    "plain": ("Plain", PLAIN, {}, (460, 270)),
    "sand": ("Sand timer", SAND, {"accent": "#f2c063"}, (340, 500)),
    "tubes": ("Number tubes", TUBES, {"accent": "#ff9f43"}, (620, 360)),
    "future": ("Futuristic", FUTURE, {}, (480, 520)),
    "face": ("Clock face", FACE, {}, (420, 460)),
}
BASE = {"bg": "#06080c", "ink": "#eef3f9", "accent": "#7dd3fc", "scale": 1}


def page(look):
    """(name, html, vars, size) of a ready-made look."""
    name, html, own, size = LOOKS[look]
    return name, html, dict(BASE, **own), size
