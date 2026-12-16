"""FreeFall test run. Part 1 needs nothing but Python. Part 2 drives the real thing against the
test pad: it starts OK Zoomer and a small test window, moves the mouse and types for about a minute.

    python tests/run_tests.py            everything
    python tests/run_tests.py --unit     part 1 only (safe to run anywhere)
"""
import http.server
import json
import os
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import brain  # noqa: E402
import hands  # noqa: E402
import voice  # noqa: E402

results = []


def check(name, ok, detail=""):
    results.append(ok)
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f"   [{detail}]" if detail and not ok else ""))


# ------------------------------------------------------------------ part 1: logic
def fake_ai(reply_steps):
    """A stand-in for any OpenAI-compatible server. Returns (base_url, list of prompts it received)."""
    seen = []

    class H(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append(body)
            out = json.dumps({"choices": [{"message": {"content": "Here you go:\n" + json.dumps(reply_steps)}}]}).encode()
            self.send_response(200); self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(out))); self.end_headers(); self.wfile.write(out)

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{srv.server_address[1]}/v1", seen


def make_pdf(path, pages):
    """A small real PDF, one string per page, written by hand so the tests need no PDF-writing library."""
    objs = ["<< /Type /Catalog /Pages 2 0 R >>", None, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    kids = []
    for text in pages:
        stream = "BT /F1 12 Tf 72 720 Td " + "".join(f"({l}) Tj 0 -16 Td " for l in text.split("\n")) + "ET"
        objs.append(f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream")
        objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {len(objs)} 0 R /Resources << /Font << /F1 3 0 R >> >> >>")
        kids.append(f"{len(objs)} 0 R")
    objs[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>"
    out, offs = b"%PDF-1.4\n", []
    for n, o in enumerate(objs, 1):
        offs.append(len(out)); out += f"{n} 0 obj\n{o}\nendobj\n".encode("latin-1")
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode() + b"".join(f"{o:010d} 00000 n \n".encode() for o in offs)
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    with open(path, "wb") as f:
        f.write(out)


def unit_source():
    """Reading the file or page behind a window, without the window."""
    import zipfile
    import source
    d = tempfile.mkdtemp(prefix="freefall_src_")
    pdf = os.path.join(d, "manual.pdf")
    make_pdf(pdf, [f"Page {n} of the manual.\nThe word on page {n} is walrus{n}." for n in range(1, 31)])
    text = source.read_file(pdf)
    check("direct: PDF, every page", "walrus1." in text and "walrus30" in text and "[page 30]" in text, text[:80])
    docx = os.path.join(d, "letter.docx")
    with zipfile.ZipFile(docx, "w") as z:
        z.writestr("word/document.xml", "<w:document><w:body><w:p><w:r><w:t>Dear Sam,</w:t></w:r></w:p><w:p><w:r><w:t>Fish &amp; chips at 7.</w:t></w:r></w:p></w:body></w:document>")
    check("direct: Word document", source.read_file(docx) == "Dear Sam,\nFish & chips at 7.", source.read_file(docx))
    note = os.path.join(d, "list.txt")
    with open(note, "w", encoding="utf-8") as f:
        f.write("eggs\nmilk\n")
    check("direct: text file", source.read_file(note) == "eggs\nmilk")
    check("direct: unknown or missing file reads as nothing", source.read_file(os.path.join(d, "x.exe")) == "" and source.read_file(os.path.join(d, "gone.pdf")) == "")
    check("direct: address loses its query string", source.public_address("https://example.com/a/b?token=SECRET#frag") == "https://example.com/a/b")
    found = {"kind": "pdf", "where": pdf, "text": "A" * 100 + "B" * 100}
    first = source.excerpt(found, 0, 100); rest = source.excerpt(found, 100, 500)
    check("direct: long text is handed over in parts", "A" * 100 in first and "B" not in first.split("]\n", 1)[1].split("\n[")[0] and "start=100" in first and "B" * 100 in rest and "more characters" not in rest)
    check("direct: nothing behind the window says so", "Nothing readable" in source.excerpt(None))
    check("direct: a model can ask for the page", brain._tool_to_action("read_page", {"start": 40}) == {"do": "read", "start": 40}
          and brain._parse_plan('[{"do":"read","start":0}]', []) == [{"do": "read", "start": 0}])


def unit():
    print("Part 1: logic")
    w = voice.strip_wake
    check("wake: Hey FreeFall", w("Hey FreeFall, click Save.") == ("click Save.", True))
    check("wake: OK free fall", w("OK free fall scroll down") == ("scroll down", True))
    check("wake: bare phrase", w("Okay, Freefall.") == ("", True))
    check("wake: mishearing 'three fall'", w("hey three fall open settings")[1])
    check("wake: ignores ordinary talk", not w("free fall is a great song")[1])
    check("wake: old phrase no longer triggers", not w("OK Zoomer click save")[1])
    check("stop word", bool(voice.STOP.match("Stop.")) and not voice.STOP.match("click stop sign"))
    els = [{"id": i, "role": "button", "name": n, "rect": (i * 100, 0, i * 100 + 80, 30), "value": ""}
           for i, n in enumerate(["Save", "Save As", "Cancel", "Delete", "Settings"])]
    q = brain.quick
    check("match: click save as", q("click save as", els) == [{"do": "click", "id": 1, "risky": False}])
    check("match: polite phrasing", q("Please press the Cancel button.", els) == [{"do": "click", "id": 2, "risky": False}])
    check("match: delete is flagged risky", q("click delete", els) == [{"do": "click", "id": 3, "risky": True}])
    check("match: unknown name goes to the AI", q("click the purple elephant", els) is None)
    check("match: type", q("type hello world", els) == [{"do": "type", "text": "hello world"}])
    check("match: key combo", q("press control s", els) == [{"do": "key", "combo": "control s", "risky": False}])
    check("match: scroll", q("scroll down", els) == [{"do": "scroll", "notches": -3}])
    check("match: press a key several times", q("press down three times", els) == [{"do": "key", "combo": "down", "risky": False, "times": 3}])
    check("match: double click", q("double click settings", els) == [{"do": "click", "id": 4, "risky": False, "how": "double"}])
    check("match: right click", q("right-click the save as button", els) == [{"do": "click", "id": 1, "risky": False, "how": "right"}])
    check("match: drag one thing to another", q("drag save to cancel", els) == [{"do": "drag", "from": 0, "to": 2}])
    check("keys: ctrl+s", hands.parse_combo("ctrl+s") == [0x11, ord("S")])
    check("keys: nonsense rejected", hands.parse_combo("flibber") is None)
    plan = brain._parse_plan('ok [{"do":"click","id":1,"risky":false},{"do":"click","id":99},{"do":"type","text":"x"}]', els)
    check("plan: stops at a control that isn't on screen", plan == [{"do": "click", "id": 1, "risky": False}])
    check("plan: garbage reply is rejected", brain._parse_plan("I cannot help", els) is None)
    url, seen = fake_ai([{"do": "click", "id": 0, "risky": False}, {"do": "say", "text": "Saved."}])
    got = brain.plan_openai("save it", els, url, "any-model", "k")
    check("plug-in AI: plan comes back", got == [{"do": "click", "id": 0, "risky": False}, {"do": "say", "text": "Saved."}])
    check("plug-in AI: it was sent the control list", bool(seen) and '"Save As"' in seen[0]["messages"][0]["content"])
    check("plug-in AI: dead server fails quietly", brain.plan_openai("x", els, "http://127.0.0.1:9/v1", "m") is None)
    unit_source()


# ------------------------------------------------------------------ part 2: the real thing
def ff(*args, timeout=90):
    return subprocess.run([sys.executable, os.path.join(ROOT, "freefall.py"), "--quiet", *args], capture_output=True,
                          text=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, timeout=timeout).stdout


def live_source(screen):
    """A long page and a PDF in a real browser window: the words at the very bottom, without scrolling."""
    import shutil
    import source
    browser = next((p for p in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
                                r"C:\Program Files\Google\Chrome\Application\chrome.exe") if os.path.exists(p)), None)
    if not browser:
        print("  SKIP  direct reading in a browser (no Edge or Chrome found)")
        return
    d = tempfile.mkdtemp(prefix="freefall_src_")
    page = os.path.join(d, "long.html")
    with open(page, "w", encoding="utf-8") as f:
        f.write("<title>FreeFall Long Page</title><h1>Top of the page</h1>" + "".join(f"<p>Paragraph {n} of filler.</p>" for n in range(400))
                + "<p>The bottom line says pineapple.</p>")
    pdf = os.path.join(d, "FreeFall Manual.pdf")
    make_pdf(pdf, [f"Page {n}.\nThe word on page {n} is walrus{n}." for n in range(1, 31)])

    def show(path, title):
        proc = subprocess.Popen([browser, f"--user-data-dir={os.path.join(d, 'profile')}", "--no-first-run", "--no-default-browser-check",
                                 "--app=file:///" + path.replace(os.sep, "/").replace(" ", "%20")])
        for _ in range(100):
            hwnd = screen.find_window(title)
            if hwnd:
                break
            time.sleep(0.2)
        time.sleep(1.5)
        return proc, hwnd

    def shut(proc, hwnd):
        for pid in filter(None, (proc.pid, hwnd and screen._pid(hwnd))):
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True)
        time.sleep(0.8)

    proc, hwnd = show(page, "FreeFall Long Page")
    try:
        found = None
        for _ in range(5):
            found = source.behind(hwnd)
            if found and "pineapple" in found["text"]:
                break
            time.sleep(0.5)
        t0 = time.perf_counter(); source.behind(hwnd); ms = (time.perf_counter() - t0) * 1000    # the first look at a window waits for the browser; this is every look after
        check("direct: whole web page, bottom line included", bool(found) and "pineapple" in found["text"] and "Top of the page" in found["text"])
        check("direct: fast (under 300 ms)", ms < 300, f"{ms:.0f} ms")
        check("direct: the screen alone does not show the bottom line", not any("pineapple" in e["name"] for e in screen.read(hwnd, rich=True)))
        out = ff("--once", "read this page", "--window", "FreeFall Long Page", "--no-llm")
        check("direct: 'read this page' uses it", "read directly" in out, out.strip()[-120:])
        url, seen = fake_ai([{"do": "say", "text": "It says pineapple."}])
        ff("--once", "what does the bottom line say", "--window", "FreeFall Long Page", "--brain-url", url, "--brain-model", "test")
        sent = seen[0]["messages"][0]["content"] if seen else ""
        check("direct: a question sends the model the page's own text", "pineapple" in sent and "read directly" in sent, sent[-160:])
    finally:
        shut(proc, hwnd)
    proc, hwnd = show(pdf, "FreeFall Manual")
    try:
        found = None
        for _ in range(5):
            found = source.behind(hwnd)
            if found and found["kind"] == "pdf":
                break
            time.sleep(0.5)
        check("direct: PDF open in a browser is read from the file", bool(found) and found["kind"] == "pdf" and "walrus30" in found["text"], str(found)[:120])
    finally:
        shut(proc, hwnd)
    shutil.rmtree(d, ignore_errors=True)


def live():
    import freefall
    import screen
    import zoomer
    print("Part 2: live (hands off the mouse for a minute)")
    log = os.path.join(tempfile.mkdtemp(prefix="freefall_test_"), "pad.log")
    zlog = os.path.join(os.path.dirname(ROOT), "OK_ZOOMER_LOG.txt")
    log_start = len(open(zlog, encoding="utf-8", errors="replace").read().splitlines()) if os.path.exists(zlog) else 0
    pad = subprocess.Popen([sys.executable, os.path.join(HERE, "test_pad.py"), log])
    try:
        check("OK Zoomer starts and answers", bool(zoomer.ensure_running()))
        for _ in range(40):
            if screen.find_window("FreeFall Test Pad"):
                break
            time.sleep(0.1)
        read = lambda: open(log, encoding="utf-8").read() if os.path.exists(log) else ""
        hwnd = screen.find_window("FreeFall Test Pad")
        t0 = time.perf_counter(); els = screen.read(hwnd); ms = (time.perf_counter() - t0) * 1000
        check("screen: reads the test window", {"Save As", "Delete", "Notes"} <= {e["name"] for e in els}, str(len(els)))
        check("screen: fast (under 300 ms)", ms < 300, f"{ms:.0f} ms")
        pad_args = ("--window", "FreeFall Test Pad", "--no-llm")
        ff("--once", "click save as", *pad_args); check("click: Save As", "CLICK Save As" in read())
        ff("--once", "press the export button", *pad_args); check("click: polite phrasing", "CLICK Export" in read())
        ff("--once", "click dark mode", *pad_args); check("click: checkbox", "CHECK Dark mode True" in read())
        ff("--once", "click notes", *pad_args); ff("--once", "type hello from freefall", *pad_args)
        check("type: text lands in the field", "TEXT hello from freefall" in read())
        ff("--once", "double click sketch", *pad_args); check("mouse: double click", "DOUBLE Sketch" in read())
        ff("--once", "right click sketch", *pad_args); hands.press("escape"); check("mouse: right click", "RIGHT Sketch" in read())
        ff("--once", "drag sketch to settings", *pad_args); check("mouse: drag", "DRAG Sketch" in read())
        ff("--once", "click notes and press a three times", *pad_args); check("keys: repeated press", any(" TEXT " in l and l.rstrip().endswith("aaa") for l in read().splitlines()), read()[-120:])
        ff("--once", "click delete", *pad_args); check("safety: risky click waits for a yes", "CLICK Delete" not in read())
        out = ff("--once", "click the purple elephant", *pad_args); check("unknown target: says so, clicks nothing", "couldn't match" in out)
        # grab the mouse mid-action
        p = subprocess.Popen([sys.executable, os.path.join(ROOT, "freefall.py"), "--quiet", "--once", "click cancel", *pad_args],
                             stdout=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL)
        time.sleep(1.0); x, y = hands.cursor(); hands.glide_to(x + 140, y + 100, 0.12)
        out = p.communicate(timeout=60)[0]
        check("takeover: moving the mouse cancels the click", "CLICK Cancel" not in read())
        check("takeover: it says something friendly", any(line in out for line in freefall.YIELD_LINES), out.strip()[-80:])
        # plug-in AI, end to end
        seen_by_model = screen.read(hwnd, rich=True)     # a model is shown the fuller list, so its ids come from that
        url, _ = fake_ai([{"do": "click", "id": next(e["id"] for e in seen_by_model if e["name"] == "Save" and e["role"] == "button"), "risky": False},
                          {"do": "click", "id": next(e["id"] for e in seen_by_model if e["name"] == "Settings" and e["role"] == "button"), "risky": False}])
        before = read().count("CLICK")
        ff("--once", "save my work and then open the settings", "--window", "FreeFall Test Pad", "--brain-url", url, "--brain-model", "test")
        tail = read().splitlines()[-2:]
        check("plug-in AI: two-step command carried out", read().count("CLICK") == before + 2 and "Save" in tail[0] and "Settings" in tail[1], str(tail))
        live_source(screen)
        # bubble, menu, splash
        check("bubble: shows", bool(zoomer.bubble("", "listening", ttl=20))); time.sleep(0.8)
        check("bubble: window is up", screen.find_window("FreeFall Bubble") is not None)
        for mood in ("heard", "working", "happy", "sad", "yield"):
            zoomer.bubble("", mood, ttl=20); time.sleep(0.25)
        check("bubble: every mood accepted", bool(zoomer.bubble("", "listening", ttl=20)))
        ff("--once", "FreeFall settings"); time.sleep(0.6); check("menu: opens on 'FreeFall settings'", screen.find_window("FreeFall Menu") is not None)
        ff("--once", "freefall faq"); time.sleep(0.4); names = " ".join(e["name"] for e in screen.read(screen.find_window("FreeFall Menu")))
        check("menu: FAQ page selected", "FAQ" in names)
        ff("--once", "close the menu"); time.sleep(0.5); check("menu: closes on request", screen.find_window("FreeFall Menu") is None)
        zoomer.bubble("", "listening", ttl=20); time.sleep(0.8)
        cx, cy = zoomer.ping()["bubble"]             # the bubble can be anywhere the person dragged it
        hands.glide_to(cx, cy, 0.1); hands.click(); time.sleep(0.06); hands.click(); time.sleep(0.8)
        check("menu: opens on double-clicking the bubble", screen.find_window("FreeFall Menu") is not None)
        zoomer.panel_close()
        check("splash: plays", bool(zoomer.splash("FreeFall"))); time.sleep(1.7)
        # holding the zoom key takes the lens back
        el = next(e for e in els if e["name"] == "Save")
        zoomer.focus(rect=el["rect"], label="test", hold=5); time.sleep(0.5)
        hands._send(hands._key(vk=0x12)); time.sleep(0.4); refused = zoomer.focus(rect=el["rect"], label="test")
        hands._send(hands._key(vk=0xE8), hands._key(vk=0xE8, flags=2), hands._key(vk=0x12, flags=2)); time.sleep(0.3)
        check("takeover: holding Alt takes the lens back", bool(refused) and refused.get("ok") is False)
        zoomer.release(); time.sleep(0.3); zoomer.bubble_hide()
        logf = os.path.join(os.path.dirname(ROOT), "OK_ZOOMER_LOG.txt")
        recent = open(logf, encoding="utf-8", errors="replace").read().splitlines()[log_start:] if os.path.exists(logf) else []
        fps = [float(l.split(" fps")[0].split()[-1]) for l in recent if "AI FOLLOW" in l]
        check("lens: no paint errors logged", not any("ERROR" in l for l in recent))
        check("lens: animation at 45 fps or better", bool(fps) and sorted(fps)[len(fps) // 2] >= 45, str(fps[-6:]))
    finally:
        pad.terminate()


if __name__ == "__main__":
    unit()
    if "--unit" not in sys.argv:
        live()
    print(f"\n{sum(results)} of {len(results)} passed")
    sys.exit(0 if all(results) else 1)
