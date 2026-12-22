// BREPcode models as coloured parts, for the picture-to-Blender match (picmatch.py). One process stays up and builds the
// same model again and again with other slider values, which is how the shape is fitted to a picture without asking an AI.
//
//   node brepparts.mjs <brepcode folder>          then one JSON request a line on stdin, one JSON answer a line on stdout
//     {"id": 1, "code": "...", "params": {"height": 80}, "out": "mesh.bin", "rough": false}      no out: only the sliders are wanted
//     {"id": 1, "ok": true, "parts": [{name, color, finish, opacity, glow, start, count}], "params": [{name, value, min, step, max, note}], "size", "ms"}
//
// mesh.bin is the parts one after another: little-endian float32, nine numbers a triangle (mm, z up). start and count are triangles.
import { writeFileSync } from "node:fs";
import { createInterface } from "node:readline";
import { pathToFileURL } from "node:url";
import path from "node:path";

const root = process.argv[2];
const from = (p) => import(pathToFileURL(path.join(root, p)).href);
const say = (o) => process.stdout.write("@@" + JSON.stringify(o) + "\n");          // marked, so a model's own console.log is never read as an answer
console.log = console.warn = (...a) => process.stderr.write(a.join(" ") + "\n");

const NUM = String.raw`-?\d+(?:\.\d+)?(?:e-?\d+)?`;
const SLIDER = new RegExp(String.raw`^([ \t]*(?:const|let|var)[ \t]+([A-Za-z_$][\w$]*)[ \t]*=[ \t]*)(${NUM})([ \t]*;?[ \t]*\/\/[ \t]*\[(${NUM}):(?:(${NUM}):)?(${NUM})\][ \t]*([^\n]*))$`, "gm");
const sliders = (code) => [...code.matchAll(SLIDER)].map((m) => ({ name: m[2], value: +m[3], min: +m[5], step: m[6] ? +m[6] : 0, max: +m[7], note: m[8].trim() }));
const withValues = (code, v) => code.replace(SLIDER, (all, head, name, num, tail) => (v && v[name] != null && Number.isFinite(+v[name]) ? head + (+(+v[name]).toFixed(4)) + tail : all));

const tagged = (n) => !!n && (n.color != null || n.finish != null || n.clearOpacity != null || n.emissive != null);
const below = (n) => !!n && typeof n === "object" && ((n.children || []).concat(n.child || []).some((c) => tagged(c) || below(c)));
const TAGS = ["color", "finish", "clearOpacity", "emissive", "emissiveInt"];
const inherit = (n, up) => { const o = { ...n }; for (const k of TAGS) if (o[k] == null && up[k] != null) o[k] = up[k]; return o; };

// The coloured pieces of a model, each a shape of its own. Only joins and moves are taken apart; a cut stays whole, in the
// colour of what was cut (or, when what was cut is itself several colours, the cut is made in each of them).
function pieces(n, up = {}) {
  const me = inherit(n, up);
  const tags = Object.fromEntries(TAGS.map((k) => [k, me[k]]));
  if (below(n)) {
    if (n.kind === "xform" && n.child) return pieces(n.child, tags).map((p) => ({ ...p, shape: { ...n, child: p.shape } }));
    if (n.kind === "group" || (n.kind === "op" && n.operation === "UNION")) return n.children.flatMap((c) => pieces(c, tags));
    if (n.kind === "op" && n.operation === "SUBTRACT") return pieces(n.children[0], tags).map((p) => ({ ...p, shape: { ...n, children: [p.shape, ...n.children.slice(1)] } }));
    let c = null; const look = (x) => { for (const k of (x.children || []).concat(x.child || [])) { if (!c && tagged(k)) c = k; if (!c) look(k); } }; look(n);
    return [{ tags: { ...c, ...Object.fromEntries(Object.entries(tags).filter(([, v]) => v != null)) }, shape: n }];
  }
  return [{ tags, shape: n }];
}
const hex = (c) => (c == null ? null : typeof c === "string" ? c : "#" + c.map((v) => Math.round((Math.max(...c) > 1 ? v / 255 : v) * 255).toString(16).padStart(2, "0")).join(""));

const { build, toSTL } = await from("index.js");

// While sizes are being fitted, round faces in fewer triangles: the same kernel, five times as fast. Anything it can't do that way
// is built the ordinary way.
let quick = null; const built = new Map();
try {
  const [{ compile }, { runEngine }, { loadRustKernel, loadManifoldNode }, { PartHistory }] = await Promise.all([from("src/dsl.js"), from("src/engine.js"), from("src/engine-node.js"), from("node_modules/brep-io-kernel/dist-kernel/brep-kernel.js")]);
  quick = async (shape) => {
    const rust = await loadRustKernel(), ph = new PartHistory();
    const ask = async (json, edges = false) => (await runEngine(json, { rust, manifold: loadManifoldNode, edges })).solids.map((s) => ({ name: s.name, faces: s.faces.map((f) => f.name), edges: s.edges ?? null }));
    await compile(shape, ph, null, { faceNames: (j) => ask(j), edgeNames: (j) => ask(j, true) });
    const doc = await ph.toJSON(), key = typeof doc === "string" ? doc : JSON.stringify(doc), tri = [];
    if (built.has(key)) return built.get(key);                    // a slider moves one or two parts; the others are already built
    if (built.size > 80) built.delete(built.keys().next().value);
    for (const s of (await runEngine(doc, { rust, manifold: loadManifoldNode, tolerance: 0.35 })).solids) {
      for (const f of s.faces) { const P = f.positions, n = f.index ? f.index.length : P.length / 3; for (let i = 0; i < n; i++) { const v = f.index ? f.index[i] : i; tri.push(P[3 * v], P[3 * v + 1], P[3 * v + 2]); } }
    }
    built.set(key, tri);
    return tri;
  };
} catch { /* another BREPcode version, laid out differently: the ordinary way for everything */ }
const corners = async (shape, rough) => {
  if (rough && quick) { try { const t = await quick(shape); if (t.length) return t; } catch { /* the ordinary way, below */ } }
  const out = [];
  for (const m of toSTL(await build(shape, { engine: "auto" }), "part").matchAll(/vertex\s+(\S+)\s+(\S+)\s+(\S+)/g)) out.push(+m[1], +m[2], +m[3]);
  return out;
};
const { runEditorCode } = await from("src/runcode.js");
say({ ready: true });

async function one(q) {
  const t0 = performance.now(), code = withValues(String(q.code || ""), q.params), params = sliders(code);
  if (!q.out) return { ok: true, params, code };
  const { shape } = runEditorCode(code);
  if (!shape) return { ok: false, error: "the code returned nothing (it needs return <shape>)" };
  const byLook = new Map();
  for (const p of pieces(shape)) {
    const key = JSON.stringify([hex(p.tags.color), p.tags.finish ?? null, p.tags.clearOpacity ?? null, hex(p.tags.emissive)]);
    if (!byLook.has(key)) byLook.set(key, { tags: p.tags, shapes: [] });
    byLook.get(key).shapes.push(p.shape);
  }
  const parts = [], all = []; let at = 0;
  const lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity];
  for (const { tags, shapes } of byLook.values()) {
    let count = 0;
    for (const s of shapes) {
      const tri = await corners(s, q.rough);
      for (let i = 0; i < tri.length; i++) { const v = tri[i], k = i % 3; all.push(v); if (v < lo[k]) lo[k] = v; if (v > hi[k]) hi[k] = v; }
      count += tri.length / 9;
    }
    if (!count) continue;
    parts.push({ name: `part ${parts.length + 1}`, color: hex(tags.color), finish: tags.finish ?? null, opacity: tags.clearOpacity ?? null, glow: hex(tags.emissive), start: at, count });
    at += count;
  }
  if (!at) return { ok: false, error: "the model came out empty" };
  writeFileSync(q.out, Buffer.from(new Float32Array(all).buffer));
  return { ok: true, parts, params, code, size: hi.map((h, k) => +(h - lo[k]).toFixed(2)), low: lo.map((v) => +v.toFixed(3)), triangles: at, ms: Math.round(performance.now() - t0) };
}

for await (const line of createInterface({ input: process.stdin })) {
  if (!line.trim()) continue;
  let q = {};
  try { q = JSON.parse(line); say({ id: q.id, ...(await one(q)) }); } catch (e) { say({ id: q.id, ok: false, error: String(e?.message || e).slice(0, 500) }); }
}
process.exit(0);
