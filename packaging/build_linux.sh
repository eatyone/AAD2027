#!/usr/bin/env bash
# Fabrique AAD2027 pour Linux : dist/AAD2027-<version>-linux-<arch>.tar.gz
#
#   bash packaging/build_linux.sh
#
# L'archive contient le dossier AAD2027/ (l'application et tout ce qu'il lui
# faut), une icône, et install.sh qui l'ajoute au menu des applications et
# associe les fichiers .AAD. Fabriquer sur une distribution ancienne (Ubuntu
# 22.04) la rend utilisable sur les plus récentes.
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

echo "==> Modèle de détourage IA (43 Mo, embarqué)"
if [ ! -s models/silueta.onnx ]; then
  mkdir -p models
  curl -fL --retry 3 -o models/silueta.onnx \
    "https://github.com/danielgatis/rembg/releases/download/v0.0.0/silueta.onnx" \
    || { echo "(téléchargement impossible : le modèle sera proposé au premier détourage)"; rm -f models/silueta.onnx; }
fi

echo "==> Construction"
rm -rf build dist
pyinstaller --noconfirm --clean packaging/AAD2027.spec
[ -x dist/AAD2027/AAD2027 ] || { echo "Échec : dist/AAD2027/AAD2027 introuvable"; exit 1; }

echo "==> Test de l'application construite"
QT_QPA_PLATFORM=offscreen dist/AAD2027/AAD2027 --selftest

echo "==> Archive"
STAGE="$(mktemp -d)/AAD2027-${VERSION}"
mkdir -p "$STAGE"
cp -R dist/AAD2027 "$STAGE/AAD2027"
cp packaging/AAD2027.png "$STAGE/AAD2027.png"
cp packaging/linux/install.sh packaging/linux/aad2027.desktop packaging/linux/aad2027-mime.xml \
   packaging/linux/LISEZMOI.txt "$STAGE/"
chmod +x "$STAGE/install.sh"
OUT="dist/AAD2027-${VERSION}-linux-${ARCH}.tar.gz"
tar -C "$(dirname "$STAGE")" -czf "$OUT" "AAD2027-${VERSION}"
rm -rf "$(dirname "$STAGE")"

deactivate
echo
echo "Terminé : $ROOT/$OUT"
