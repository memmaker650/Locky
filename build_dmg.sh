#!/bin/bash
# Genera la aplicación de macOS y la empaqueta en un DMG.
#
#   ./build_dmg.sh          usa el tag del commit actual o, si no tiene, "dev"
#   ./build_dmg.sh v1.0.0   usa la versión indicada
#
# Resultado: dist/Locky-<versión>.dmg
# Incluye los cambios que aún no tengan commit. Lo usan también GitHub
# (.github/workflows/release.yml) y el dashboard, que lo ejecuta sobre una copia
# de cada commit o tag nuevo.
# Se puede elegir otro Python con: PYTHON=/ruta/a/python3 ./build_dmg.sh
set -euo pipefail
cd "$(dirname "$0")"

PYTHON="${PYTHON:-python3.14}"

if [[ "$(uname)" != "Darwin" ]]; then
    echo "Error: el DMG solo se puede generar en macOS." >&2
    exit 1
fi

VERSION="${1:-$(git describe --tags --exact-match 2>/dev/null || echo dev)}"
DMG="dist/Locky-${VERSION//\//-}.dmg"  # un tag puede llevar "/"
# La versión interna de la app solo admite números: v1.2.3-beta -> 1.2.3
# Si no los hay (p. ej. "dev") se queda la de pyproject.toml.
NUMBER="$(echo "$VERSION" | grep -oE '^v?[0-9]+(\.[0-9]+){1,2}' | tr -d v || true)"

# Arquitectura real del Mac: si algo de Intel (Rosetta) lanza este script, Python
# arrancaría también como Intel y Briefcase no lo admite.
ARCH="$(uname -m)"
[[ "$(sysctl -n hw.optional.arm64 2>/dev/null || true)" == 1 ]] && ARCH=arm64

echo "==> Preparando Briefcase"
if [[ -x .venv/bin/briefcase ]]; then
    ENV_PYTHON="$PWD/.venv/bin/python"
else
    if ! command -v "$PYTHON" >/dev/null; then
        echo "Error: no se encuentra $PYTHON." >&2
        exit 1
    fi
    [[ -x build/venv/bin/python ]] || arch "-$ARCH" "$PYTHON" -m venv build/venv
    ENV_PYTHON="$PWD/build/venv/bin/python"
    arch "-$ARCH" "$ENV_PYTHON" -m pip install --quiet --disable-pip-version-check \
        "briefcase~=0.4.8"
fi

# Se compila en una copia: ni la versión de pyproject.toml ni build/ cambian aquí.
WORK="$(mktemp -d)"
trap 'rm -rf "${WORK:?}"' EXIT
cp -R pyproject.toml README.md LICENSE CHANGELOG src tests "$WORK/"
if [[ -n "$NUMBER" ]]; then
    sed -i '' -E "s/^version = \".*\"/version = \"$NUMBER\"/" "$WORK/pyproject.toml"
fi

echo "==> Generando la aplicación ($VERSION)"
# --adhoc-sign: firma local, sin cuenta de desarrollador de Apple
(cd "$WORK" && arch "-$ARCH" "$ENV_PYTHON" -m briefcase package macOS \
    --packaging-format dmg --adhoc-sign --no-input)
codesign --verify --deep --strict "$WORK/build/locky/macos/app/Locky.app"

mkdir -p dist
mv -f "$WORK"/dist/*.dmg "$DMG"
hdiutil verify -quiet "$DMG"

echo "==> Hecho: $DMG ($(du -h "$DMG" | cut -f1 | tr -d ' '))"
