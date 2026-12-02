#!/usr/bin/env bash
# Installe AAD2027 pour l'utilisateur courant (sans droits administrateur) :
#   ~/.local/opt/AAD2027                 l'application
#   ~/.local/bin/aad2027                 commande pour la lancer
#   menu des applications + fichiers .AAD ouverts par AAD2027
#
#   ./install.sh             installer (ou mettre à jour)
#   ./install.sh --remove    désinstaller (vos projets ne sont pas touchés)
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
DEST="$HOME/.local/opt/AAD2027"
BIN="$HOME/.local/bin"
APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
MIME="${XDG_DATA_HOME:-$HOME/.local/share}/mime"
ICONS="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/256x256/apps"

if [ "${1:-}" = "--remove" ]; then
  rm -rf "$DEST" "$BIN/aad2027" "$APPS/aad2027.desktop" "$ICONS/aad2027.png" \
         "$MIME/packages/aad2027-mime.xml"
  update-mime-database "$MIME" 2>/dev/null || true
  update-desktop-database "$APPS" 2>/dev/null || true
  echo "AAD2027 désinstallé."
  exit 0
fi

mkdir -p "$DEST" "$BIN" "$APPS" "$MIME/packages" "$ICONS"
rm -rf "$DEST"
cp -R "$HERE/AAD2027" "$DEST"
ln -sf "$DEST/AAD2027" "$BIN/aad2027"
cp "$HERE/AAD2027.png" "$ICONS/aad2027.png"
sed "s|@EXEC@|$DEST/AAD2027|" "$HERE/aad2027.desktop" > "$APPS/aad2027.desktop"
cp "$HERE/aad2027-mime.xml" "$MIME/packages/"
update-mime-database "$MIME" 2>/dev/null || true
update-desktop-database "$APPS" 2>/dev/null || true
gtk-update-icon-cache -q "${ICONS%/256x256/apps}" 2>/dev/null || true
echo "AAD2027 installé : menu des applications, ou commande « aad2027 »."
case ":$PATH:" in *":$BIN:"*) ;; *) echo "(ajoutez $BIN à votre PATH pour la commande)";; esac
