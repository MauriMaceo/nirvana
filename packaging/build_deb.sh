#!/bin/bash
#//Construye el .deb de Nirvana a partir del onedir Linux ya generado//
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="$ROOT/.venv/bin/python"
DIST="$ROOT/dist/linux"
REQUIRE=0
case "${1:-}" in
  -RequireDeb|--require-deb) REQUIRE=1 ;;
esac

if [ ! -x "$DIST/Nirvana/Nirvana" ]; then
  #//Sin onedir previo se regenera antes de empaquetar//
  "$ROOT/packaging/build_linux.sh"
fi
"$PY" "$ROOT/packaging/icons/build.py"

STAGE_PARENT="$DIST/deb-stage"
HAVE_DH=0
command -v dh >/dev/null 2>&1 && command -v dpkg-buildpackage >/dev/null 2>&1 && HAVE_DH=1
if [ "$REQUIRE" -eq 1 ] && [ "$HAVE_DH" -ne 1 ]; then
  #//CI exige la ruta completa: sin debhelper no se publica un fallback//
  echo "error: -RequireDeb y faltan dh/dpkg-buildpackage" >&2
  exit 1
fi
rm -rf "$STAGE_PARENT"
STAGE="$STAGE_PARENT/nirvana"
mkdir -p "$STAGE/src/nirvana/data/icons" "$STAGE/scripts" "$STAGE/dist/linux"
cp -a "$ROOT/debian" "$STAGE/debian"
cp "$ROOT/scripts/nirvana.desktop" "$STAGE/scripts/"
cp "$ROOT"/src/nirvana/data/icons/nirvana-*.png "$STAGE/src/nirvana/data/icons/"
cp "$ROOT"/src/nirvana/data/icons/nirvana.svg "$STAGE/src/nirvana/data/icons/"
cp -a "$DIST/Nirvana" "$STAGE/dist/linux/Nirvana"

VERSION="$(dpkg-parsechangelog -S Version -l "$ROOT/debian/changelog")"
OUT="$DIST/nirvana_${VERSION}_amd64.deb"
rm -f "$OUT" "$STAGE_PARENT"/nirvana_*.deb "$STAGE_PARENT"/pkgroot

if [ "$HAVE_DH" -eq 1 ]; then  #//Ruta completa: debhelper expande substvars y mete triggers reales//
  ( cd "$STAGE" && dpkg-buildpackage -us -uc -b )
  mv "$STAGE_PARENT"/nirvana_*_amd64.deb "$OUT"
else
  #//Fallback local sin debhelper: arbol manual y dpkg-deb --build//
  PKG="$STAGE_PARENT/pkgroot/nirvana"
  install -d "$PKG/opt/nirvana" "$PKG/usr/bin" "$PKG/usr/share/applications"
  cp -a "$DIST/Nirvana/." "$PKG/opt/nirvana/"
  ln -s /opt/nirvana/Nirvana "$PKG/usr/bin/nirvana"
  install -m 0644 "$STAGE/scripts/nirvana.desktop" \
    "$PKG/usr/share/applications/nirvana.desktop"
  for s in 16 24 32 48 64 128 256 512; do
    install -D -m 0644 "$STAGE/src/nirvana/data/icons/nirvana-$s.png" \
      "$PKG/usr/share/icons/hicolor/${s}x${s}/apps/nirvana.png"
  done
  install -D -m 0644 "$STAGE/src/nirvana/data/icons/nirvana.svg" \
    "$PKG/usr/share/icons/hicolor/scalable/apps/nirvana.svg"
  mkdir -p "$PKG/DEBIAN"
  #//control binario sintetico: dpkg-buildpackage normalmente anade estos campos//
  MAINT="$(sed -n 's/^Maintainer: //p' "$ROOT/debian/control")"
  {
    printf 'Package: nirvana\n'
    printf 'Version: %s\n' "$VERSION"
    printf 'Architecture: amd64\n'
    printf 'Maintainer: %s\n' "$MAINT"
    printf 'Depends: libc6, libegl1, libgl1, libdrm2, libwayland-client0, libwayland-cursor0, libwayland-egl1, libxcb1, libstdc++6, libgcc-s1\n'
    printf 'Section: sound\n'
    printf 'Priority: optional\n'
    awk '/^Description:/,0' "$ROOT/debian/control"
  } > "$PKG/DEBIAN/control"
  ( cd "$STAGE_PARENT/pkgroot" && fakeroot dpkg-deb --build nirvana )
  mv "$STAGE_PARENT/pkgroot/nirvana.deb" "$OUT"
  echo "aviso: fallback sin debhelper; usar dpkg-buildpackage en T10" >&2
fi

rm -rf "$STAGE_PARENT"
echo "$OUT"
