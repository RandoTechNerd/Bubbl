# Builds dist\Bubbl (the app) and dist\Bubbl-Setup.exe (the installer). Run from this folder.
# Needs: the .venv from requirements.txt plus  pip install pyinstaller pillow , and NSIS (makensis) on PATH or in $env:MAKENSIS.
$ErrorActionPreference = "Stop"
$py = ".venv\Scripts\python.exe"
New-Item -ItemType Directory -Force build | Out-Null
& $py ..\magnifier.py --make-icon build\bubble.png
& $py -c "from PIL import Image; im=Image.open('build/bubble.png').convert('RGBA'); im.save('bubble.ico', sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)]); im.resize((256,256), Image.LANCZOS).save('bubble.png')"
& $py -m PyInstaller --noconfirm --windowed --name Bubbl --icon bubble.ico --paths . --paths .. `
    --collect-all ctranslate2 --collect-all faster_whisper --collect-all sounddevice --hidden-import comtypes.stream `
    --exclude-module mcp --exclude-module PyInstaller --add-data "bubble.ico;." --add-data "bubble.png;." --add-data "tests\test_pad.py;tests" --add-data "icons;icons" --add-data "..\mag\coin_faces;mag\coin_faces" --add-data "..\mag\coin_frames;mag\coin_frames" --hidden-import PyQt6.QtSvg --hidden-import pypdf --hidden-import psutil --hidden-import win32clipboard --hidden-import docx --collect-data docx --collect-data tzdata --distpath dist --workpath build app.py
$nsis = if ($env:MAKENSIS) { $env:MAKENSIS } else { "makensis" }
& $nsis installer.nsi
