"""Turn MANUAL_TEST_SCRIPT.md into MANUAL_TEST_SCRIPT.html: real checkboxes that remember their ticks.

Run it again after editing the .md:  python tests\\make_hand_test_page.py
"""
import html, json, os, re

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "MANUAL_TEST_SCRIPT.md")
OUT = os.path.join(HERE, "MANUAL_TEST_SCRIPT.html")


def inline(text):
    t = html.escape(text, quote=False)
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", t)


def parse(md):
    title, intro, sections = "Hand test", [], []
    for line in md.splitlines():
        if line.startswith("# "):
            title = line[2:].strip()
        elif line.startswith("## "):
            sections.append({"name": line[3:].strip(), "steps": []})
        else:
            m = re.match(r"\s*(\d+)\.\s*\[ \]\s*(.+)", line)
            if m and sections:
                sections[-1]["steps"].append((int(m.group(1)), m.group(2).strip()))
            elif line.strip() and not sections:
                intro.append(line.strip())
    return title, " ".join(intro), sections


def build():
    title, intro, sections = parse(open(SRC, encoding="utf-8").read())
    total = sum(len(s["steps"]) for s in sections)
    parts = []
    for s in sections:
        parts.append(f'<section><h2>{inline(s["name"])}</h2>')
        for n, text in s["steps"]:
            parts.append(
                f'<div class="step" data-n="{n}">'
                f'<label><input type="checkbox" data-n="{n}"><span class="num">{n}</span>'
                f'<span class="txt">{inline(text)}</span></label>'
                f'<div class="row"><button class="fail" data-n="{n}">Failed</button>'
                f'<input class="note" data-n="{n}" placeholder="What you saw, if it went wrong"></div></div>')
        parts.append("</section>")
    page = PAGE.replace("{{TITLE}}", inline(title)).replace("{{INTRO}}", inline(intro)) \
               .replace("{{TOTAL}}", str(total)).replace("{{BODY}}", "\n".join(parts)) \
               .replace("{{KEY}}", json.dumps("bubbl-hand-test:" + title))
    open(OUT, "w", encoding="utf-8").write(page)
    print(f"Wrote {OUT} ({total} steps)")


PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{{TITLE}}</title>
<style>
:root { --bg:#f6f7f9; --card:#fff; --ink:#1d2129; --muted:#5f6672; --line:#e2e5ea; --ok:#1f8a4c; --bad:#c23b32; --badbg:#fdeeed; --okbg:#eaf6ef; }
@media (prefers-color-scheme: dark) { :root { --bg:#14161a; --card:#1d2026; --ink:#e9ebef; --muted:#9aa1ad; --line:#2c3038; --okbg:#16301f; --badbg:#3a1a18; } }
* { box-sizing:border-box; }
body { margin:0; background:var(--bg); color:var(--ink); font:16px/1.55 "Segoe UI", system-ui, sans-serif; }
header { position:sticky; top:0; background:var(--bg); border-bottom:1px solid var(--line); padding:14px 20px; z-index:2; }
.wrap { max-width:820px; margin:0 auto; }
h1 { font-size:22px; font-weight:600; margin:0 0 4px; }
.intro { color:var(--muted); font-size:14px; margin:0 0 10px; }
.bar { display:flex; align-items:center; gap:12px; flex-wrap:wrap; }
.track { flex:1; min-width:160px; height:8px; background:var(--line); border-radius:4px; overflow:hidden; }
.fill { height:100%; width:0; background:var(--ok); transition:width .2s; }
.count { font-size:14px; color:var(--muted); white-space:nowrap; }
button { font:inherit; font-size:13px; padding:5px 12px; border:1px solid var(--line); background:var(--card); color:var(--ink); border-radius:6px; cursor:pointer; }
button:hover { border-color:var(--muted); }
main { padding:8px 20px 40px; }
h2 { font-size:17px; font-weight:600; margin:26px 0 8px; }
.step { background:var(--card); border:1px solid var(--line); border-radius:10px; padding:10px 14px; margin:8px 0; }
.step label { display:flex; gap:12px; align-items:flex-start; cursor:pointer; }
.step input[type=checkbox] { width:22px; height:22px; margin-top:2px; flex:none; accent-color:var(--ok); cursor:pointer; }
.num { font-weight:600; color:var(--muted); min-width:22px; }
.row { display:flex; gap:8px; margin:8px 0 0 34px; }
.note { flex:1; font:inherit; font-size:14px; padding:5px 8px; border:1px solid var(--line); border-radius:6px; background:var(--bg); color:var(--ink); }
.step.done { background:var(--okbg); }
.step.done .txt { color:var(--muted); }
.step.failed { background:var(--badbg); border-color:var(--bad); }
.step.failed .fail { background:var(--bad); color:#fff; border-color:var(--bad); }
code { font-family:Consolas, monospace; font-size:14px; background:var(--line); padding:1px 5px; border-radius:4px; }
.copied { color:var(--ok); font-size:13px; }
</style></head>
<body>
<header><div class="wrap">
  <h1>{{TITLE}}</h1>
  <p class="intro">{{INTRO}}</p>
  <div class="bar">
    <div class="track"><div class="fill" id="fill"></div></div>
    <span class="count" id="count">0 of {{TOTAL}} done</span>
    <button id="copy">Copy results</button>
    <button id="reset">Start over</button>
    <span class="copied" id="copied"></span>
  </div>
</div></header>
<main><div class="wrap">
{{BODY}}
</div></main>
<script>
const KEY = {{KEY}}, TOTAL = {{TOTAL}};
let state = {};
try { state = JSON.parse(localStorage.getItem(KEY)) || {}; } catch (e) { state = {}; }
const save = () => { try { localStorage.setItem(KEY, JSON.stringify(state)); } catch (e) { } };
const box = n => document.querySelector('.step[data-n="' + n + '"]');
function paint() {
  let done = 0, failed = 0;
  document.querySelectorAll('.step').forEach(el => {
    const s = state[el.dataset.n] || {};
    el.querySelector('input[type=checkbox]').checked = !!s.done;
    el.querySelector('.note').value = s.note || '';
    el.classList.toggle('done', !!s.done);
    el.classList.toggle('failed', !!s.failed);
    if (s.done) done++;
    if (s.failed) failed++;
  });
  document.getElementById('count').textContent = done + ' of ' + TOTAL + ' done' + (failed ? ', ' + failed + ' failed' : '');
  document.getElementById('fill').style.width = (100 * done / TOTAL) + '%';
}
document.addEventListener('change', e => {
  if (e.target.type !== 'checkbox') return;
  const n = e.target.dataset.n, s = state[n] = state[n] || {};
  s.done = e.target.checked; if (s.done) s.failed = false;
  save(); paint();
});
document.addEventListener('input', e => {
  if (!e.target.classList.contains('note')) return;
  const n = e.target.dataset.n; (state[n] = state[n] || {}).note = e.target.value; save();
});
document.addEventListener('click', e => {
  if (!e.target.classList.contains('fail')) return;
  const n = e.target.dataset.n, s = state[n] = state[n] || {};
  s.failed = !s.failed; if (s.failed) s.done = false;
  save(); paint();
  if (s.failed) box(n).querySelector('.note').focus();
});
document.getElementById('reset').onclick = () => {
  if (!confirm('Clear every tick and note?')) return;
  state = {}; save(); paint();
};
document.getElementById('copy').onclick = async () => {
  const lines = [];
  document.querySelectorAll('.step').forEach(el => {
    const n = el.dataset.n, s = state[n] || {};
    const mark = s.done ? 'PASS' : s.failed ? 'FAIL' : 'not done';
    lines.push(n + '. ' + mark + (s.note ? ' : ' + s.note : ''));
  });
  const text = document.title + '\\n' + document.getElementById('count').textContent + '\\n' + lines.join('\\n');
  try { await navigator.clipboard.writeText(text); document.getElementById('copied').textContent = 'Copied'; }
  catch (err) { prompt('Copy these results:', text); }
  setTimeout(() => document.getElementById('copied').textContent = '', 2000);
};
paint();
</script>
</body></html>
"""

if __name__ == "__main__":
    build()
