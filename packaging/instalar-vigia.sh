#!/usr/bin/env bash
# Instalador de Vigía para Arch Linux y derivadas.
# Descarga el último paquete publicado y lo instala con pacman (pedirá tu contraseña).
set -euo pipefail

REPO="melvinfranco99/vigia"
URL="https://github.com/${REPO}/releases/latest/download/vigia-x86_64.pkg.tar.zst"

if ! command -v pacman >/dev/null 2>&1; then
  echo "Este instalador es para Arch Linux (no se encontró pacman)." >&2
  exit 1
fi
if [ "$(id -u)" -eq 0 ]; then
  echo "Ejecuta este script como usuario normal; pedirá permisos solo para instalar." >&2
  exit 1
fi

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
echo "→ Descargando Vigía…"
curl -fL --progress-bar -o "$TMP/vigia-x86_64.pkg.tar.zst" "$URL"
echo "→ Instalando (se pedirá la contraseña de administrador)…"
sudo pacman -U --needed "$TMP/vigia-x86_64.pkg.tar.zst"
echo "✓ Vigía instalado. Ábrelo desde el menú de aplicaciones o escribiendo: vigia"
