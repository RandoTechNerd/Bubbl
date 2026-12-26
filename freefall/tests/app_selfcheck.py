"""Is everything inside the packaged app?  Bubbl.app/Contents/MacOS/Bubbl --selfcheck [speech.wav]
Opens no window, presses nothing, uses no microphone or camera. build_mac.sh runs it on every build. With a WAV file (16 kHz,
mono) it also hears it with each speech model already on this computer. Ends with "all there", or names what is missing (code 1)."""
import importlib
import os
import subprocess
import sys
import wave

bad = []
for _a in [a for a in sys.argv if a.startswith("--log=")]:                     # Bubbl.exe has no console: build.ps1 reads this file
    sys.argv.remove(_a); sys.stdout = sys.stderr = open(_a[6:], "w", encoding="utf-8", buffering=1)


def check(name, fn):
    try:
        got = fn(); print(f"ok   {name}" + (f": {got}" if isinstance(got, str) else ""), flush=True)
    except BaseException as e:
        bad.append(name); print(f"FAIL {name}: {type(e).__name__}: {str(e)[:300]}", flush=True)


def files():
    import freefall as ff
    here = os.path.dirname(os.path.abspath(ff.__file__)); lost = [f for f in ("README.md", "HARNESS.md", "brepbuild.mjs", "brepparts.mjs", "picmatch_blender.py", "bubble.ico", "icons/mic.svg",
            "tests/test_pad.py", "mag/coin_faces", "mag/coin_frames", "mag/arrow_down.svg") if not os.path.exists(os.path.join(getattr(sys, "_MEIPASS", here), f))]
    assert not lost, lost


def modules():
    import freefall as ff
    _, failed = ff.warm_imports(); real = [n for n in failed if n not in ("winsound", "win32clipboard", "win32api", "win32gui", "pythoncom", "win32com.client")]
    assert not real, real
    for n in ("magnifier", "mag.settings", "mag.panels", "mag.permissions", "mag.webcam_view", "mag.webcam_wear", "mag.prompter_view", "mag.page_view", "mag.turntable", "mag.creator_panel"): importlib.import_module(n)


def mac_parts():
    from platforms import P
    for n in ("ax", "bluetooth", "clipboard", "desktop", "finder", "inputs", "keywatch", "mailbox", "permissions", "recorder", "secrets", "speech", "sysctl", "textbox", "windows"): importlib.import_module(f"platforms.mac.{n}")
    import AVFoundation, IOBluetooth, Security, webview.platforms.cocoa  # noqa: F401,E401
    return P.os_label


def windows_parts():
    from platforms import P
    for n in ("bluetooth", "clipboard", "dpapi", "glass", "inputs", "keywatch", "sysctl", "uia", "windows"): importlib.import_module(f"platforms.win.{n}")
    import clr, comtypes.stream, win32clipboard, webview.platforms.edgechromium, winrt.windows.media.ocr, winsound  # noqa: F401,E401
    assert P.unprotect_secret(P.protect_secret("a made-up secret")) == "a made-up secret", "a saved key does not come back"
    return P.os_label


def beta_places():
    """A beta has its own settings folder, lens port and lock (mag/stage.py)."""
    from mag import stage
    from platforms import P
    from mag.base import BUBBL_LABEL, REMOTE_PORT
    if stage.BUBBL_STAGE and getattr(sys, "frozen", False):
        assert os.path.basename(P.data_root()) == "Bubbl beta" and REMOTE_PORT != 47800, (P.data_root(), REMOTE_PORT)
    return f"{BUBBL_LABEL}, settings in {P.data_root()}, port {REMOTE_PORT}"


def web():
    import urllib.error, urllib.request  # noqa: E401
    try: return f"answered {urllib.request.urlopen('https://bubbl.my', timeout=15).status}"
    except urllib.error.HTTPError as e: return f"answered {e.code}"                  # it was reached and its certificate was good, which is the question


def faces():
    import cv2, mediapipe as mp, numpy as np  # noqa: E401
    from mediapipe.tasks.python import BaseOptions, vision
    from platforms import P
    f = os.path.join(P.data_root(), "Bubbl", "models", "face_landmarker.task"); mp.Image(image_format=mp.ImageFormat.SRGB, data=np.zeros((64, 64, 3), "uint8"))
    if not os.path.exists(f): return "libraries load (its model is fetched the first time it is used)"
    with vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(base_options=BaseOptions(model_asset_path=f))) as m: m.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.zeros((480, 640, 3), "uint8")))
    return "found no face in a black picture"


def natural_voice():
    import espeakng_loader, kokoro_onnx, phonemizer  # noqa: F401,E401
    from phonemizer.backend.espeak.wrapper import EspeakWrapper
    EspeakWrapper.set_library(espeakng_loader.get_library_path()); EspeakWrapper.set_data_path(espeakng_loader.get_data_path())
    return phonemizer.phonemize("hey bubbl", language="en-us", backend="espeak").strip()


def words(path):
    import numpy as np
    with wave.open(path) as w: audio = np.frombuffer(w.readframes(w.getnframes()), "int16").astype("float32") / 32768
    hub = os.path.join(os.path.expanduser("~"), ".cache", "huggingface", "hub")

    def whisper():
        from faster_whisper import WhisperModel
        return " ".join(s.text.strip() for s in WhisperModel("base.en", device="cpu", compute_type="int8").transcribe(audio, language="en", vad_filter=True)[0])

    def parakeet():
        import onnx_asr
        return onnx_asr.load_model("nemo-parakeet-tdt-0.6b-v2", quantization="int8").recognize(audio, sample_rate=16000)
    for name, folder, fn in (("Whisper", "models--Systran--faster-whisper-base.en", whisper), ("Parakeet", "models--istupakov--parakeet-tdt-0.6b-v2-onnx", parakeet)):
        check(f"hearing with {name}", fn) if os.path.isdir(os.path.join(hub, folder)) else print(f"--   {name} is not on this computer yet")


def main():
    check("files", files); check("Bubbl's own parts", modules); check("the web", web); check("faces and pictures", faces); check("natural voices", natural_voice)
    check("sound", lambda: __import__("sounddevice").get_portaudio_version()[1])
    if sys.platform == "darwin":
        check("Mac parts", mac_parts); check("Bluetooth helper", lambda: str(subprocess.run([sys.executable, "--bluetooth", "00-00-00-00-00-00", "off"], capture_output=True, timeout=30).returncode)) if "--bluetooth-too" in sys.argv else None
    if sys.platform == "win32":
        check("Windows parts", windows_parts); check("its own places", beta_places)
    for p in sys.argv[1:]:
        if p.endswith(".wav"): words(p)
    print("all there" if not bad else "MISSING: " + ", ".join(bad), flush=True); os._exit(1 if bad else 0)


if __name__ == "__main__":
    main()
