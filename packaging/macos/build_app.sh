#!/bin/zsh
# Build Aura.app with PyInstaller and install it into /Applications.
#   packaging/macos/build_app.sh            build and install
#   packaging/macos/build_app.sh --no-install   build only (dist/Aura.app)
set -euo pipefail

ROOT="${0:A:h:h:h}"
cd "$ROOT"
PY="$ROOT/venv/bin/python"
APP="$ROOT/dist/Aura.app"
DEST="/Applications/Aura.app"
LABEL="local.aura.app"

if [[ ! -x "$PY" ]]; then
  echo "Creating venv with Python 3.11..."
  /opt/homebrew/opt/python@3.11/bin/python3.11 -m venv venv
fi
"$PY" -m pip install -q -r requirements.txt -r packaging/macos/requirements-build.txt

echo "Making the app icon from logo.png..."
ICONSET="$ROOT/build/Aura.iconset"
rm -rf "$ICONSET"; mkdir -p "$ICONSET"
for size in 16 32 128 256 512; do
  sips -z $size $size logo.png --out "$ICONSET/icon_${size}x${size}.png" >/dev/null
  sips -z $((size * 2)) $((size * 2)) logo.png --out "$ICONSET/icon_${size}x${size}@2x.png" >/dev/null
done
iconutil -c icns "$ICONSET" -o "$ROOT/build/Aura.icns"

echo "Building Aura.app..."
"$PY" -m PyInstaller --noconfirm --clean --distpath "$ROOT/dist" --workpath "$ROOT/build/pyinstaller" \
  packaging/macos/Aura.spec
codesign --verify --deep "$APP"

if [[ "${1:-}" == "--no-install" ]]; then
  echo "Built $APP"
  exit 0
fi

# Stop the running copy before replacing it. bootout ends the launchd job; it is
# bootstrapped again when the new app opens.
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
rm -rf "$DEST"
ditto "$APP" "$DEST"
# Rebuilt bundles get a new ad-hoc signature; refresh Launch Services' record.
/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f "$DEST"
echo "Installed $DEST. Opening it..."
open "$DEST"
