# Builds dist\Bubbl (the app) and dist\Bubbl-Setup.exe (the installer). Run from this folder.
# Needs: the .venv from requirements.txt plus  pip install pyinstaller pillow , and NSIS (makensis) on PATH or in $env:MAKENSIS.
$ErrorActionPreference = "Stop"
$py = ".venv\Scripts\python.exe"
# The version in the app (mag\base.py BUBBL_VERSION) and in the installer (installer.nsi) must agree.
$appVer = (& $py -c "import sys; sys.path.insert(0, '..'); from mag.base import BUBBL_VERSION; print(BUBBL_VERSION)").Trim()
$nsiVer = ((Select-String -Path installer.nsi -Pattern '!define VERSION\s+"([^"]+)"').Matches[0].Groups[1].Value)
if ($appVer -ne $nsiVer) { throw "Version mismatch: app $appVer, installer $nsiVer" }
Write-Host "Building Bubbl $appVer"
New-Item -ItemType Directory -Force build | Out-Null
& $py ..\magnifier.py --make-icon build\bubble.png
& $py -c "from PIL import Image; im=Image.open('build/bubble.png').convert('RGBA'); im.save('bubble.ico', sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)]); im.resize((256,256), Image.LANCZOS).save('bubble.png')"
& $py -m PyInstaller --noconfirm --windowed --name Bubbl --icon bubble.ico --add-data "..\README.md;." --add-data "HARNESS.md;." --paths . --paths .. `
    --collect-all ctranslate2 --collect-all faster_whisper --collect-all sounddevice --collect-all onnx_asr --copy-metadata onnx-asr --collect-all onnxruntime --copy-metadata onnxruntime --copy-metadata huggingface-hub --hidden-import comtypes.stream `
    --exclude-module mcp --exclude-module PyInstaller --add-data "bubble.ico;." --add-data "bubble.png;." --add-data "brepbuild.mjs;." --add-data "tests\test_pad.py;tests" --add-data "icons;icons" --add-data "..\mag\coin_faces;mag\coin_faces" --add-data "..\mag\coin_frames;mag\coin_frames" --add-data "..\mag\arrow_down.svg;mag" --hidden-import PyQt6.QtSvg --hidden-import webview.platforms.winforms --hidden-import webview.platforms.edgechromium --hidden-import clr --collect-all pythonnet --collect-all clr_loader --exclude-module webview.platforms.qt --exclude-module webview.platforms.cef --exclude-module qtpy --hidden-import pypdf --hidden-import psutil --hidden-import win32clipboard --hidden-import docx --collect-data docx --collect-data tzdata --distpath dist --workpath build app.py
$nsis = if ($env:MAKENSIS) { $env:MAKENSIS } else { "makensis" }
# The BREPcode builder and the Blender script are run by other programs (Node, Blender), so they ship as plain files beside the app's own.
Copy-Item picmatch_blender.py, brepparts.mjs dist\Bubbl\_internal\
& $nsis installer.nsi
