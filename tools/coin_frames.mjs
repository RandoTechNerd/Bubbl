// Render the desktop bubble's coin-flip frames from the user's own design
// (BubblSite/design/coin-flip-reference.html), so the bubble shows exactly that coin.
//
//   node tools/coin_frames.mjs [path\to\coin-flip-reference.html] [outdir]
//
// A local driver page holds only the coin (its styles and markup, copied from the design at run time; no network),
// on a transparent background. Headless Chrome (a throwaway profile in a temp folder, started and closed here) sets
// each frame's pose with the design's own toss maths, with the outcome forced and the wobble seeded, and takes a
// transparent PNG of the coin. The up-and-down motion and the ground shadow are added by the bubble itself, so the
// frames only hold the turning coin. Then: python tools/coin_pack.py <outdir> packs them into sheets.
import fs from "node:fs";
import path from "node:path";
import os from "node:os";
import { spawn } from "node:child_process";

const REF = process.argv[2] || "C:/Users/Rando/Claude Play/BubblSite/design/coin-flip-reference.html";
const OUT = process.argv[3] || path.join(os.tmpdir(), "bubbl_coin_frames");
const FINISHES = ["silver", "gold", "copper"];
const OUTCOMES = ["heads", "tails"];
// silver is the default, so it gets the most variety; gold and copper one toss per face (keeps the assets near 10 MB)
const VARIATIONS = process.env.COIN_VARIATIONS ? Object.fromEntries(FINISHES.map(f => [f, Number(process.env.COIN_VARIATIONS)])) : { silver: 2, gold: 1, copper: 1 };
const FPS = Number(process.env.COIN_FPS || 60);
const SCALE = Number(process.env.COIN_SCALE || 2);          // device pixels per CSS pixel: 196 CSS px coin -> 392 px
const FLIGHT = 1150, BOUNCE = 280;

const src = fs.readFileSync(REF, "utf8");
const style = src.slice(src.indexOf("<style>") + 7, src.indexOf("</style>"));
const coinStart = src.indexOf('<div class="coin" id="coin">');
const coinEnd = src.indexOf('<div class="mt-2 flex flex-col');
let coin = src.slice(coinStart, coinEnd);
coin = coin.replace(/<\/div>\s*<\/div>\s*<\/div>\s*$/, "</div>");          // the coin only (not the positioner and stage)
const funcs = src.slice(src.indexOf("function buildCoinThickness()"), src.indexOf("function initAudio()"))
             + src.slice(src.indexOf("function updateGlint("), src.indexOf("function flipCoin()"));

const page = `<!DOCTYPE html><html><head><meta charset="utf-8"><style>${style}
  html, body { background: transparent !important; margin: 0; overflow: hidden; }
  body { font-family: 'Segoe UI', sans-serif; }
  .stage { perspective: 1200px; width: 300px; height: 300px; display: flex; align-items: center; justify-content: center; }
  .coin-positioner { width: 196px; height: 196px; }
</style></head><body>
<div class="stage" id="stage"><div class="coin-positioner" id="coinPositioner">${coin}</div></div>
<script>
  const coinEl = document.getElementById('coin');
  const glintHeads = document.getElementById('glintHeads'), glintTails = document.getElementById('glintTails');
  ${funcs}
  buildCoinThickness();
  // The design's toss, at a given time, for a given outcome and seeded wobble (flipCoin's animate(), without the timer).
  window.pose = function (outcome, spins, wy, wz, ms) {
    const startRotX = 0, targetMod = outcome === 'heads' ? 0 : 180;
    const total = spins * 360 + ((targetMod - startRotX + 360) % 360);
    let rx, ry, rz;
    if (ms <= ${FLIGHT}) {
      const t = ms / ${FLIGHT}, env = Math.sin(t * Math.PI);
      rx = startRotX + total * (1 - Math.pow(1 - t, 2.2)); ry = Math.sin(t * Math.PI * 2.5) * wy * env; rz = Math.sin(t * Math.PI * 1.5) * wz * env;
    } else if (ms <= ${FLIGHT + BOUNCE}) {
      const bt = (ms - ${FLIGHT}) / ${BOUNCE};
      rx = startRotX + total + Math.sin(bt * Math.PI * 2) * 8 * (1 - bt); ry = Math.sin(bt * Math.PI) * 4 * (1 - bt); rz = 0;
    } else { rx = targetMod; ry = 0; rz = 0; }
    coinEl.style.transform = 'rotateX(' + rx.toFixed(2) + 'deg) rotateY(' + ry.toFixed(2) + 'deg) rotateZ(' + rz.toFixed(2) + 'deg)';
    updateGlint(rx, ry);
    return [rx, ry, rz];
  };
  window.finish = function (f) { document.documentElement.setAttribute('data-material', f); document.body.setAttribute('data-material', f); };
</script></body></html>`;
fs.mkdirSync(OUT, { recursive: true });
const driver = path.join(OUT, "driver.html");
fs.writeFileSync(driver, page);

// a seeded random, so the same variations come out every time
let seed = 20261220;
const rnd = () => { seed = (seed * 1664525 + 1013904223) >>> 0; return seed / 4294967296; };

const CHROME = ["C:/Program Files/Google/Chrome/Application/chrome.exe", "C:/Program Files (x86)/Google/Chrome/Application/chrome.exe",
  path.join(process.env.LOCALAPPDATA || "", "Google/Chrome/Application/chrome.exe"), "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"].find(p => fs.existsSync(p));
const profile = fs.mkdtempSync(path.join(os.tmpdir(), "bubbl-coin-chrome-"));
const chrome = spawn(CHROME, ["--headless=new", "--remote-debugging-port=0", `--user-data-dir=${profile}`, "--no-first-run", "--no-default-browser-check",
  "--disable-extensions", "--hide-scrollbars", "--window-size=300,300", "about:blank"], { stdio: "ignore" });
const sleep = ms => new Promise(r => setTimeout(r, ms));
let port = null;
for (let i = 0; i < 100 && !port; i++) {
  await sleep(100);
  try { port = fs.readFileSync(path.join(profile, "DevToolsActivePort"), "utf8").split("\n")[0].trim(); } catch {}
}
const targets = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
const ws = new WebSocket(targets.find(t => t.type === "page").webSocketDebuggerUrl);
await new Promise(r => ws.addEventListener("open", r, { once: true }));
let nextId = 0; const waiting = new Map();
ws.addEventListener("message", ev => { const m = JSON.parse(ev.data); if (m.id && waiting.has(m.id)) { waiting.get(m.id)(m); waiting.delete(m.id); } });
const send = (method, params = {}) => new Promise(r => { const id = ++nextId; waiting.set(id, r); ws.send(JSON.stringify({ id, method, params })); });
const run = async expr => (await send("Runtime.evaluate", { expression: expr, returnByValue: true })).result?.result?.value;

try {
  await send("Page.enable");
  await send("Emulation.setDeviceMetricsOverride", { width: 300, height: 300, deviceScaleFactor: SCALE, mobile: false });
  await send("Emulation.setDefaultBackgroundColorOverride", { color: { r: 0, g: 0, b: 0, a: 0 } });
  await send("Page.navigate", { url: "file:///" + driver.replace(/\\/g, "/") });
  await sleep(1200);
  const clip = { x: 25, y: 25, width: 250, height: 250, scale: 1 };            // the coin with room for its wobble and edge
  const meta = { fps: FPS, flight_ms: FLIGHT, bounce_ms: BOUNCE, scale: SCALE, size_css: 250, coin_css: 196, tosses: [] };
  for (const f of FINISHES) {
    await run(`finish(${JSON.stringify(f)})`); await sleep(150);
    for (const outcome of OUTCOMES) {
      for (let v = 0; v < VARIATIONS[f]; v++) {
        const spins = 5 + Math.floor(rnd() * 3), wy = (rnd() > 0.5 ? 1 : -1) * (12 + rnd() * 14), wz = (rnd() > 0.5 ? 1 : -1) * (6 + rnd() * 10);
        const name = `${f}_${outcome}_${v}`; const dir = path.join(OUT, name); fs.mkdirSync(dir, { recursive: true });
        const n = Math.round((FLIGHT + BOUNCE) / 1000 * FPS);
        for (let i = 0; i <= n; i++) {
          await run(`pose(${JSON.stringify(outcome)}, ${spins}, ${wy}, ${wz}, ${(i * 1000 / FPS).toFixed(3)})`);
          const shot = await send("Page.captureScreenshot", { format: "png", clip, captureBeyondViewport: false });
          fs.writeFileSync(path.join(dir, String(i).padStart(3, "0") + ".png"), Buffer.from(shot.result.data, "base64"));
        }
        meta.tosses.push({ name, finish: f, outcome, spins, wobble_y: wy, wobble_z: wz, frames: n + 1 });
        process.stdout.write(`${name}: ${n + 1} frames\n`);
      }
      await run(`pose(${JSON.stringify(outcome)}, 0, 0, 0, 99999)`);
      const rest = await send("Page.captureScreenshot", { format: "png", clip });
      fs.writeFileSync(path.join(OUT, `${f}_${outcome}_rest.png`), Buffer.from(rest.result.data, "base64"));
    }
  }
  fs.writeFileSync(path.join(OUT, "meta.json"), JSON.stringify(meta, null, 1));
} finally {
  ws.close(); chrome.kill();
  await sleep(500);
  try { fs.rmSync(profile, { recursive: true, force: true }); } catch {}
}
