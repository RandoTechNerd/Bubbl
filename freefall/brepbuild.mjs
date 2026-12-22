// Bubbl's way into BREPcode without opening it: builds a model headlessly with BREPcode's own kernel and writes an STL
// that Bubbl turns in a bubble. Needs a BREPcode source folder (the BrepScript repository) and Node.
//
//   node brepbuild.mjs <brepcode folder> catalog                      the catalogue as JSON: [{id, category, title, names, examples}]
//   node brepbuild.mjs <brepcode folder> family <id> <out.stl> [k=v]  a catalogue design, at its default sizes unless given
//   node brepbuild.mjs <brepcode folder> code <file.js> <out.stl>     any BREPcode editor code (a short link's code, an AI-written model)
//
// Prints one JSON line: {"ok": true, "ms", "triangles", "size": [x, y, z], "params": [...], "title"} or {"ok": false, "error"}.
import { readFileSync, writeFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
import path from "node:path";

const [root, what, ...rest] = process.argv.slice(2);
// The line is written, then the process ends once it has gone out. (Exiting straight after the write cut long answers short
// on a Mac, where writes to a pipe finish later: the catalogue arrived half-written.) `await say(...)` stops right there.
const say = (o) => { process.stdout.write(JSON.stringify(o) + "\n", () => process.exit(0)); return new Promise(() => {}); };
const from = (p) => import(pathToFileURL(path.join(root, p)).href);

try {
  if (what === "catalog") {
    const { FAMILIES } = await from("src/catalog/index.js");
    await say({ ok: true, families: FAMILIES.map((f) => ({ id: f.id, category: f.category, title: f.title, names: (f.names || []).slice(0, 6), examples: (f.examples || []).slice(0, 2), summary: f.summary || "" })) });
  }
  const { build, toSTL } = await from("index.js");
  let shape, title = "", params = [], dials = [];
  const t0 = performance.now();
  if (what === "family") {
    const [id, out, ...kv] = rest;
    const { FAMILIES } = await from("src/catalog/index.js");
    const { resolveParams, familyCode } = await from("src/catalog/schema.js");
    const { runEditorCode } = await from("src/runcode.js");
    const f = FAMILIES.find((x) => x.id === id);
    if (!f) await say({ ok: false, error: `no catalogue design called ${id}` });
    const over = Object.fromEntries(kv.map((s) => s.split("=")).map(([k, v]) => [k, isNaN(+v) ? v : +v]));
    const resolved = resolveParams(f, over);
    const code = familyCode(f, resolved.values);
    ({ shape } = runEditorCode(code));
    title = f.title; params = Object.entries(resolved.values || {}).slice(0, 16);
    // what each size is called and the words people use for it, so "make it taller" finds the right one with no AI
    dials = Object.entries(f.params || {}).map(([name, d]) => ({ name, label: d.label || "", say: d.say || [], more: d.more || [], less: d.less || [] }));
    rest.splice(0, rest.length, out, code);
  } else if (what === "code") {
    const [file, out] = rest;
    const { runEditorCode } = await from("src/runcode.js");
    ({ shape } = runEditorCode(readFileSync(file, "utf8")));
    rest.splice(0, rest.length, out, null);
  } else {
    await say({ ok: false, error: "say catalog, family or code" });
  }
  if (!shape) await say({ ok: false, error: "the code returned nothing (it needs return <shape>)" });
  const res = await build(shape, { engine: "auto" });
  const stl = toSTL(res, "model");
  writeFileSync(rest[0], stl);
  if (rest[1]) writeFileSync(rest[0].replace(/\.stl$/i, ".js"), rest[1]);
  const lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity]; let nv = 0;
  for (const m of stl.matchAll(/vertex\s+(\S+)\s+(\S+)\s+(\S+)/g)) {      // a loop, not Math.min(...all): big models overflow the stack
    nv++; for (let k = 0; k < 3; k++) { const x = +m[k + 1]; if (x < lo[k]) lo[k] = x; if (x > hi[k]) hi[k] = x; }
  }
  await say({ ok: true, ms: Math.round(performance.now() - t0), triangles: nv / 3, size: hi.map((h, k) => +(h - lo[k]).toFixed(1)), params, dials, title });
} catch (e) {
  await say({ ok: false, error: String(e?.message || e).slice(0, 500) });
}
