# Builds dist\Bubbl (the app) and dist\Bubbl-Setup.exe (the installer). Run from this folder.
# While mag\stage.py says beta, they are "dist\Bubbl beta" and dist\Bubbl-beta-Setup.exe instead: an app of its own, which installs
# and runs beside the full release with its own settings.
# Needs: the .venv from requirements.txt plus  pip install pyinstaller pillow , and NSIS (makensis) on PATH or in $env:MAKENSIS.
$ErrorActionPreference = "Stop"
function Assert-Ok($what) { if ($LASTEXITCODE -ne 0) { throw "$what failed (exit code $LASTEXITCODE)" } }      # PowerShell carries on past a failed program by itself
$py = ".venv\Scripts\python.exe"
# The version in the app (mag\base.py BUBBL_VERSION) and in the installer (installer.nsi) must agree.
$appVer = (& $py -c "import sys; sys.path.insert(0, '..'); from mag.base import BUBBL_VERSION; print(BUBBL_VERSION)").Trim()
$nsiVer = ((Select-String -Path installer.nsi -Pattern '!define VERSION\s+"([^"]+)"').Matches[0].Groups[1].Value)
if ($appVer -ne $nsiVer) { throw "Version mismatch: app $appVer, installer $nsiVer" }
$stage = (& $py -c "import sys; sys.path.insert(0, '..'); from mag.stage import BUBBL_STAGE; print(BUBBL_STAGE.strip())")
$stage = "$stage".Trim()
$name = if ($stage) { "Bubbl $stage" } else { "Bubbl" }
$app = "dist\$name"
Write-Host "Building $name $appVer"
New-Item -ItemType Directory -Force build | Out-Null
& $py ..\magnifier.py --make-icon build\bubble.png
Assert-Ok "The icon"
& $py -c "from PIL import Image; im=Image.open('build/bubble.png').convert('RGBA'); im.save('bubble.ico', sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)]); im.resize((256,256), Image.LANCZOS).save('bubble.png')"
Assert-Ok "The icon"
# Bubbl's own parts are often imported by name, late: bring every one, so nothing is missing the first time it is asked for.
$own = @(Get-ChildItem *.py | Where-Object { $_.Name -notin 'app.py', 'picmatch_blender.py', 'mcp_server.py' } | ForEach-Object { $_.BaseName })
foreach ($d in @('steer', 'steer'), @('..\mag', 'mag'), @('platforms', 'platforms'), @('platforms\win', 'platforms.win')) {
    $own += Get-ChildItem "$($d[0])\*.py" | Where-Object Name -ne '__init__.py' | ForEach-Object { "$($d[1]).$($_.BaseName)" }
}
$hidden = $own | ForEach-Object { '--hidden-import'; $_ }
& $py -m PyInstaller --noconfirm --windowed --name $name --icon bubble.ico --add-data "..\README.md;." --add-data "HARNESS.md;." --paths . --paths .. `
    --collect-all ctranslate2 --collect-all faster_whisper --collect-all sounddevice --collect-all onnx_asr --copy-metadata onnx-asr --collect-all onnxruntime --copy-metadata onnxruntime --copy-metadata huggingface-hub --hidden-import comtypes.stream `
    --collect-all mediapipe --collect-all kokoro_onnx --copy-metadata kokoro-onnx --collect-all espeakng_loader --collect-all phonemizer --collect-data webview `
    --exclude-module mcp --exclude-module PyInstaller --add-data "bubble.ico;." --add-data "bubble.png;." --add-data "brepbuild.mjs;." --add-data "tests\test_pad.py;tests" --add-data "tests\app_selfcheck.py;tests" --add-data "..\LICENSE;." --add-data "icons;icons" --add-data "..\mag\coin_faces;mag\coin_faces" --add-data "..\mag\coin_frames;mag\coin_frames" --add-data "..\mag\arrow_down.svg;mag" --hidden-import PyQt6.QtSvg --hidden-import webview.platforms.winforms --hidden-import webview.platforms.edgechromium --hidden-import clr --collect-all pythonnet --collect-all clr_loader --exclude-module webview.platforms.qt --exclude-module webview.platforms.cef --exclude-module qtpy --hidden-import pypdf --hidden-import psutil --hidden-import win32clipboard --hidden-import docx --collect-data docx --collect-data tzdata @hidden --distpath dist --workpath build app.py
Assert-Ok "PyInstaller"
$nsis = if ($env:MAKENSIS) { $env:MAKENSIS } else { "makensis" }
# The BREPcode builder and the Blender script are run by other programs (Node, Blender), so they ship as plain files beside the app's own.
Copy-Item picmatch_blender.py, brepparts.mjs "$app\_internal\"
# Is everything inside? Opens no window and uses no microphone (tests\app_selfcheck.py). It has its own throwaway settings folder.
$tmp = Join-Path $env:TEMP "bubbl_selfcheck_$PID"; New-Item -ItemType Directory -Force $tmp | Out-Null
$was = $env:APPDATA, $env:FREEFALL_PORT; $env:APPDATA = $tmp; $env:FREEFALL_PORT = "47952"
try {
    $log = "$tmp\selfcheck.txt"
    $p = Start-Process -FilePath "$app\$name.exe" -ArgumentList "--selfcheck", "--log=`"$log`"" -Wait -PassThru
    if (Test-Path $log) { Get-Content $log -Encoding utf8 }
    if ($p.ExitCode -ne 0) { throw "The packaged app is missing something (above)" }
} finally { $env:APPDATA, $env:FREEFALL_PORT = $was }
$def = if ($stage) { "/DBETA" } else { "/DFULL" }
& $nsis /INPUTCHARSET UTF8 $def installer.nsi
Assert-Ok "The installer"
