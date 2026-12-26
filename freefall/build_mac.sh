#!/bin/bash
# Builds dist/Bubbl.app and dist/Bubbl.dmg (the download) on a Mac with Apple silicon. Run it from anywhere.
# Needs: .venv from requirements.txt ("Set up from source.command" makes it), plus:  uv pip install --python .venv/bin/python pyinstaller dmgbuild
#
# Signing. With nothing set, the app is signed for this Mac only: it runs here, but a Mac that downloads it says Apple could
# not check it, and the person has to allow it in System Settings > Privacy & Security. To have it open cleanly everywhere, join the
# Apple Developer Program and set:
#   BUBBL_SIGN_ID="Developer ID Application: NAME (TEAMID)"     the certificate in the login keychain
#   BUBBL_NOTARY=PROFILE                                       a profile saved with: xcrun notarytool store-credentials
set -euo pipefail
cd "$(dirname "$0")"
PY=.venv/bin/python; ART=../tools
VERSION=$($PY -c "import sys; sys.path.insert(0, '..'); from mag.base import BUBBL_VERSION; print(BUBBL_VERSION)")
NAME=$($PY -c "import sys; sys.path.insert(0, '..'); from mag.base import BUBBL_STAGE; print('Bubbl' + BUBBL_STAGE)")      # "Bubbl beta"
echo "Building $NAME $VERSION"
mkdir -p build dist
QT_QPA_PLATFORM=offscreen $PY $ART/mac_art.py build
$PY -m PyInstaller --noconfirm --log-level WARN --distpath dist --workpath build bubbl_mac.spec
rm -rf dist/Bubbl                                      # PyInstaller's loose copy of what is now in Bubbl.app
codesign --verify --deep --strict "dist/$NAME.app"
SCRATCH=$(mktemp -d); trap 'rm -rf "$SCRATCH"' EXIT
say -o "$SCRATCH/say.wav" --data-format=LEI16@16000 "Hey Bubbl, open the calculator."
APPDATA="$SCRATCH" FREEFALL_PORT=47952 "dist/$NAME.app/Contents/MacOS/Bubbl" --selfcheck "$SCRATCH/say.wav"
rm -f "dist/$NAME.dmg"
$PY $ART/mac_dmg.py "dist/$NAME.app" build "dist/$NAME.dmg"
if [ -n "${BUBBL_SIGN_ID:-}" ]; then
  codesign --sign "$BUBBL_SIGN_ID" --timestamp "dist/$NAME.dmg"
  if [ -n "${BUBBL_NOTARY:-}" ]; then
    xcrun notarytool submit "dist/$NAME.dmg" --keychain-profile "$BUBBL_NOTARY" --wait
    xcrun stapler staple "dist/$NAME.dmg"
  fi
fi
hdiutil verify -quiet "dist/$NAME.dmg"
hdiutil attach -quiet -nobrowse -readonly -mountpoint "$SCRATCH/dmg" "dist/$NAME.dmg"                 # the copy people get must still be whole
WHOLE=0; codesign --verify --deep --strict "$SCRATCH/dmg/$NAME.app" || WHOLE=1
hdiutil detach -quiet "$SCRATCH/dmg"; [ $WHOLE = 0 ]
echo "Made dist/$NAME.dmg ($(du -h "dist/$NAME.dmg" | cut -f1 | tr -d ' '))"
