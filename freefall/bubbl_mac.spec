# Bubbl.app. build_mac.sh runs this; see there. The Windows app is built by build.ps1, and the two lists of things to bring should stay alike.
import os
import sys

from PyInstaller.utils.hooks import collect_all, collect_data_files, copy_metadata

HERE = SPECPATH
ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE, ROOT]
from mag.base import BUBBL_STAGE, BUBBL_VERSION

NAME = "Bubbl" + BUBBL_STAGE                                  # "Bubbl beta": its own app beside an earlier Bubbl.app, with its own switches in System Settings
IDENT = "my.bubbl.Bubbl" + BUBBL_STAGE.replace(" ", ".")

datas = [(os.path.join(ROOT, "README.md"), "."), ("HARNESS.md", "."), ("bubble.ico", "."), ("bubble.png", "."),
         ("brepbuild.mjs", "."), ("brepparts.mjs", "."), ("picmatch_blender.py", "."),          # run by Node and Blender, so plain files
         ("tests/test_pad.py", "tests"), ("tests/app_selfcheck.py", "tests"), ("icons", "icons"),
         (os.path.join(ROOT, "mag", "coin_faces"), "mag/coin_faces"), (os.path.join(ROOT, "mag", "coin_frames"), "mag/coin_frames"),
         (os.path.join(ROOT, "mag", "arrow_down.svg"), "mag"), (os.path.join(ROOT, "LICENSE"), ".")]
binaries, hidden = [], ["PyQt6.QtSvg", "webview.platforms.cocoa", "pypdf", "psutil", "docx", "tkinter", "IOBluetooth"]
for name in ("ctranslate2", "faster_whisper", "sounddevice", "onnx_asr", "onnxruntime", "mediapipe", "kokoro_onnx", "espeakng_loader", "phonemizer"):
    d, b, h = collect_all(name)
    datas += d; binaries += b; hidden += h
for name in ("onnx-asr", "onnxruntime", "huggingface-hub", "kokoro-onnx"):
    datas += copy_metadata(name)
datas += collect_data_files("docx") + collect_data_files("tzdata") + collect_data_files("webview")
# Bubbl's own modules are often imported by name, late: bring every one, so nothing is missing the first time it is asked for.
hidden += [f[:-3] for f in os.listdir(HERE) if f.endswith(".py") and f not in ("app.py", "picmatch_blender.py", "mcp_server.py")]
for folder, dotted in ((os.path.join(HERE, "steer"), "steer"), (os.path.join(ROOT, "mag"), "mag"), (os.path.join(HERE, "platforms"), "platforms"),
                       (os.path.join(HERE, "platforms", "mac"), "platforms.mac")):
    hidden += [f"{dotted}.{f[:-3]}" for f in os.listdir(folder) if f.endswith(".py") and f != "__init__.py"]

a = Analysis(["app.py"], pathex=[HERE, ROOT], binaries=binaries, datas=datas, hiddenimports=hidden,
             excludes=["mcp", "PyInstaller", "webview.platforms.qt", "webview.platforms.cef", "webview.platforms.winforms", "webview.platforms.edgechromium", "qtpy", "pytest"])
pyz = PYZ(a.pure)
SIGN = os.environ.get("BUBBL_SIGN_ID") or None              # "Developer ID Application: ..." when there is one; else signed for this Mac only
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Bubbl", console=False, icon="build/Bubbl.icns", target_arch="arm64",
          codesign_identity=SIGN, entitlements_file="bubbl_mac.entitlements")
coll = COLLECT(exe, a.binaries, a.datas, name="Bubbl")
WHY = "Bubbl works with the files you ask it to find, open, save or tidy."
app = BUNDLE(coll, name=NAME + ".app", icon="build/Bubbl.icns", bundle_identifier=IDENT, version=BUBBL_VERSION, info_plist={
    "CFBundleDisplayName": NAME,
    "CFBundleName": NAME,
    "CFBundleVersion": BUBBL_VERSION,
    "LSUIElement": True,                                     # lives in the menu bar and as the bubble, with no Dock icon
    "LSMinimumSystemVersion": "15.0",                        # what the bundled OpenCV was built for
    "LSApplicationCategoryType": "public.app-category.utilities",
    "NSHighResolutionCapable": True,
    "NSHumanReadableCopyright": "RandoTechNerd",
    "NSMicrophoneUsageDescription": "Bubbl listens for \"Hey Bubbl\" and what you say next. Your speech is turned into words on this Mac.",
    "NSCameraUsageDescription": "Only for webcam effects and scrolling with your eyes, and only when you ask for them.",
    "NSBluetoothAlwaysUsageDescription": "To connect and disconnect your headphones and other devices when you ask.",
    "NSAppleEventsUsageDescription": "To do things like empty the Trash or change the volume when you ask.",
    "NSDesktopFolderUsageDescription": WHY, "NSDocumentsFolderUsageDescription": WHY, "NSDownloadsFolderUsageDescription": WHY,
    "NSRemovableVolumesUsageDescription": WHY,
})
