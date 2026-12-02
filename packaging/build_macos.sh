#!/usr/bin/env bash
# Fabrique AAD2027.app et AAD2027-<version>-<arch>.dmg sur un Mac.
#
#   cd assistant_artistique
#   bash packaging/build_macos.sh
#
# Le résultat est dans dist/. Nécessite Python 3.10+ (python.org ou Homebrew).
# L'application produite fonctionne sur les Mac de la même architecture que
# celui qui la fabrique (Apple Silicon -> arm64, Intel -> x86_64).
set -euo pipefail

cd "$(dirname "$0")/.."
ROOT="$(pwd)"
PYTHON="${PYTHON:-python3}"
ARCH="$(uname -m)"
VERSION="$("$PYTHON" -c 'import re,pathlib;print(re.search(r"__version__ = \"(.+?)\"", pathlib.Path("assistant_artistique/__init__.py").read_text()).group(1))')"

echo "==> Environnement Python isolé (.venv-build)"
"$PYTHON" -m venv .venv-build
source .venv-build/bin/activate
python -m pip install --upgrade pip wheel >/dev/null
python -m pip install -r requirements.txt pyinstaller

echo "==> Modèle de détourage IA (43 Mo, embarqué dans l'application)"
if [ ! -s models/silueta.onnx ]; then
  mkdir -p models
  curl -fL --retry 3 -o models/silueta.onnx \
    "https://github.com/danielgatis/rembg/releases/download/v0.0.0/silueta.onnx"
fi

echo "==> Vérification rapide"
python -c "import assistant_artistique.gui"

echo "==> Construction de l'application"
rm -rf build dist
pyinstaller --noconfirm --clean packaging/AAD2027.spec

APP="dist/AAD2027.app"
[ -d "$APP" ] || { echo "Échec : $APP introuvable"; exit 1; }

# Signature « ad hoc » (sans compte développeur) : obligatoire sur Apple Silicon.
codesign --force --deep --sign - "$APP"

echo "==> Test de l'application construite"
"$APP/Contents/MacOS/AAD2027" --selftest

echo "==> Image disque"
DMG="dist/AAD2027-${VERSION}-${ARCH}.dmg"
STAGE="$(mktemp -d)"
cp -R "$APP" "$STAGE/"
ln -s /Applications "$STAGE/Applications"      # glisser l'app sur ce raccourci pour l'installer
hdiutil create -volname "AAD2027" -srcfolder "$STAGE" -ov -format UDZO "$DMG" >/dev/null
rm -rf "$STAGE"

deactivate
echo
echo "Terminé :"
echo "  $ROOT/$APP"
echo "  $ROOT/$DMG"
