"""Pictures without a real Gemini: a fake server on this PC answers like the Gemini API (model list + generateContent
with an inline picture). Checks model picking, a bad key, making a picture, editing it, a refusal, and the phrases.
Run: python tests\\images_check.py"""
import base64, io, json, os, sys, tempfile, threading, time
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PIL import Image
import images

def png(colour):
    b = io.BytesIO(); Image.new("RGB", (64, 48), colour).save(b, "PNG"); return base64.b64encode(b.getvalue()).decode()
seen = {}
class Fake(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def _send(self, code, obj):
        out = json.dumps(obj).encode(); self.send_response(code); self.send_header("Content-Length", str(len(out))); self.end_headers(); self.wfile.write(out)
    def do_GET(self):
        if self.headers.get("x-goog-api-key") != "AIzaGOOD": return self._send(400, {"error": {"message": "API key not valid"}})
        self._send(200, {"models": [{"name": "models/gemini-9-flash", "supportedGenerationMethods": ["generateContent"]},
                                    {"name": "models/gemini-9-flash-image", "supportedGenerationMethods": ["generateContent"]},
                                    {"name": "models/imagen-9", "supportedGenerationMethods": ["predict"]}]})
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        parts = body["contents"][0]["parts"]; text = parts[-1]["text"]; seen["edit"] = any("inlineData" in p for p in parts)
        seen["mimes"] = [p["inlineData"]["mimeType"] for p in parts if "inlineData" in p]; seen["text"] = text
        if "nomodal" in text and "generationConfig" in body: return self._send(400, {"error": {"message": "responseModalities is not supported by this model"}})
        if "thinks" in text: return self._send(200, {"candidates": [{"content": {"parts": [{"thought": True, "inlineData": {"mimeType": "image/png", "data": png((1, 2, 3))}}, {"inlineData": {"mimeType": "image/png", "data": png((9, 200, 9))}}]}}]})
        if "forbidden" in text: return self._send(200, {"promptFeedback": {"blockReason": "SAFETY"}})
        self._send(200, {"candidates": [{"content": {"parts": [{"text": "A fox."}, {"inlineData": {"mimeType": "image/png", "data": png((200, 80, 40) if not seen["edit"] else (20, 20, 60))}}]}}]})

srv = ThreadingHTTPServer(("127.0.0.1", 0), Fake); threading.Thread(target=srv.serve_forever, daemon=True).start()
images.API = f"http://127.0.0.1:{srv.server_address[1]}/v1beta"; images.OUT = tempfile.mkdtemp()
store = {}
images._settings = lambda: dict(store, images=True)
images.key = lambda cfg=None: "AIzaGOOD"
fails = total = 0
def check(name, ok):
    global fails, total
    total += 1; print(("PASS " if ok else "FAIL ") + name); fails += 0 if ok else 1

check("picks the image model", images.pick_model("AIzaGOOD") == "models/gemini-9-flash-image")
check("a key that is not Gemini's", not images.setup("gsk_x", store.update)[0])
check("a refused key", not images.setup("AIzaBAD", store.update)[0])
ok, words = images.setup("AIzaGOOD", store.update); check(f"setup ({words})", ok and store["image_model"] == "models/gemini-9-flash-image")
path, words = images.generate("make me a picture of a red fox", save=store.update)
check(f"makes a picture ({words})", path and os.path.exists(path) and Image.open(path).getpixel((5, 5)) == (200, 80, 40) and not seen["edit"])
path2, _ = images.generate("Change this picture: make it night time", edit_from=path, save=store.update)
check("an edit sends the last picture back", path2 and seen["edit"] and Image.open(path2).getpixel((5, 5)) == (20, 20, 60))
p3, why = images.generate("something forbidden", save=store.update); check(f"a refusal is explained ({why})", p3 is None and "wouldn't" in why)
check("phrases", images.wanted("make me a picture of a red fox") and images.wanted("generate an image of a lighthouse") and not images.wanted("draw a circle")
      and not images.wanted("draw a picture of my screen") and images.editing("now make it night time") and not images.editing("add a sticky note"))
# references: the screen, a file, the webcam (a fake camera: the real one is never opened here)
images.REF_DIR = tempfile.mkdtemp()
shot = images.grab_screen(); check("grabs the screen the mouse is on", bool(shot) and Image.open(shot).size[0] > 100)
os.remove(shot)                                                   # a picture of the screen: never left lying about
big = os.path.join(images.REF_DIR, "big.png"); Image.new("RGB", (4000, 3000), (10, 120, 200)).save(big)
path, _ = images.generate(images.ref_prompt("make it a watercolour", "file"), refs=[big], save=store.update)
check("a reference file is sent, shrunk to JPEG", path and seen["edit"] and seen["mimes"] == ["image/jpeg"] and "attached image" in seen["text"])
bad = os.path.join(images.REF_DIR, "not.png"); open(bad, "w").write("hello")
p4, why = images.generate("x", refs=[bad], save=store.update); check(f"a broken reference is explained ({why})", p4 is None and "isn't a picture" in why)
p5, _ = images.generate("nomodal fox", save=store.update); check("retries without responseModalities", bool(p5))
p6, _ = images.generate("thinks fox", save=store.update); check("skips thought sketches, keeps the final picture", p6 and Image.open(p6).getpixel((5, 5)) == (9, 200, 9))
import types, numpy as np
class Cam:
    def __init__(self, *a): pass
    def isOpened(self): return True
    def set(self, *a): pass
    def read(self): return True, np.full((48, 64, 3), (40, 80, 160), np.uint8)
    def release(self): pass
fake_cv2 = types.SimpleNamespace(VideoCapture=Cam, CAP_DSHOW=0, CAP_PROP_FRAME_WIDTH=3, CAP_PROP_FRAME_HEIGHT=4, COLOR_BGR2RGB=4, cvtColor=lambda f, c: f[:, :, ::-1])
sys.modules["cv2"] = fake_cv2
cam, why = images.grab_camera(); check("webcam frame saved as a reference (fake camera)", bool(cam) and Image.open(cam).getpixel((1, 1)) == (160, 80, 40))
check("reference phrases", images.reference("make a picture from my screen as a watercolour") == "screen" and images.reference("use my webcam to make me an astronaut") == "camera"
      and images.reference("turn this file into a poster") == "file" and images.reference("make a picture of a camera") == "" and images.reference("draw a picture of my screen") == ""
      and images.reference("take a picture with my webcam") == "")
check("model order prefers the newest", [images.PREFER.index(w) for w in ("nano-banana-3", "3.1-flash-image")] == [0, 1])
print(f"\n{total - fails} of {total} passed"); sys.exit(1 if fails else 0)
