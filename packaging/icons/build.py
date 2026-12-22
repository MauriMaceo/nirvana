"""Genera los assets de icono de Nirvana desde los SVG maestros.

Rasteriza con Qt/QtSvg del propio venv (sin dependencias nuevas), escribe
los PNG de tinta oscura y clara junto a los SVG para uso de la UI, y la
variante Windows con placa y el .ico multi-tamaño en packaging/icons/generated/.
"""

from __future__ import annotations

import os
import struct
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QByteArray, QSize  # noqa: E402
from PySide6.QtGui import QImage, QPainter  # noqa: E402
from PySide6.QtSvg import QSvgRenderer  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
SRC_ICONS = ROOT / "src" / "nirvana" / "data" / "icons"
GENERATED = ROOT / "packaging" / "icons" / "generated"

INK_DARK = "#1a1a1a"
INK_LIGHT = "#f5f5f5"
PLATE_BG = "#f5f5f5"
PLATE_INK = "#111111"

SMALL_SIZES = (16, 24)
MASTER_SIZES = (32, 48, 64, 128, 256, 512)
ICO_SIZES = (16, 24, 32, 48, 64, 128, 256)


def _svg_text(name: str) -> str:
    return (SRC_ICONS / name).read_text(encoding="utf-8")


def _tinted(svg: str, ink: str) -> str:
    #//currentColor se sustituye por la tinta concreta del asset//
    return svg.replace("currentColor", ink)


def _with_plate(svg: str) -> str:
    #//Anade una placa redondeada detras del arte para Windows//
    plate = (
        f'<rect x="4" y="4" width="248" height="248" rx="52" '
        f'fill="{PLATE_BG}"/>'
    )
    start = svg.index(">", svg.index("<svg")) + 1
    return svg[:start] + plate + svg[start:]


def _render_to(path: Path, svg: str, size: int) -> None:
    #//Renderiza el SVG a PNG en ruta y verifica el tamano al releerlo//
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    if not renderer.isValid():
        raise RuntimeError(f"SVG de icono no válido para {path.name}")
    image = QImage(size, size, QImage.Format.Format_ARGB32)
    image.fill(0)
    painter = QPainter(image)
    try:
        renderer.render(painter)
    finally:
        painter.end()
    path.parent.mkdir(parents=True, exist_ok=True)
    if not image.save(str(path), "PNG"):
        raise RuntimeError(f"No se pudo escribir {path}")
    check = QImage(str(path))
    if check.isNull() or check.size() != QSize(size, size):
        raise RuntimeError(f"PNG inválido para {path.name}")


def _write_ico(path: Path, png_paths: dict[int, Path]) -> None:
    #//Contenedor ICO clasico con payloads PNG (valido en 16..256 px)//
    payloads = {size: p.read_bytes() for size, p in png_paths.items()}
    entries = sorted(payloads)
    offset = 6 + 16 * len(entries)
    body = bytearray(struct.pack("<HHH", 0, 1, len(entries)))
    for size in entries:
        width = 0 if size >= 256 else size
        payload = payloads[size]
        body += struct.pack(
            "<BBBBHHII",
            width,
            width,
            0,
            0,
            1,
            32,
            len(payload),
            offset,
        )
        offset += len(payload)
    for size in entries:
        body += payloads[size]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(bytes(body))


def main() -> None:
    master = _svg_text("nirvana.svg")
    small = _svg_text("nirvana-small.svg")

    for ink, stem in ((INK_DARK, "nirvana"), (INK_LIGHT, "nirvana-light")):
        for size in SMALL_SIZES:
            _render_to(
                SRC_ICONS / f"{stem}-{size}.png", _tinted(small, ink), size
            )
        for size in MASTER_SIZES:
            _render_to(
                SRC_ICONS / f"{stem}-{size}.png", _tinted(master, ink), size
            )

    #//Variante Windows: placa clara, tinta negra, tamano segun arte//
    for size in SMALL_SIZES:
        _render_to(
            GENERATED / "win" / f"nirvana-{size}.png",
            _tinted(_with_plate(small), PLATE_INK),
            size,
        )
    for size in MASTER_SIZES:
        _render_to(
            GENERATED / "win" / f"nirvana-{size}.png",
            _tinted(_with_plate(master), PLATE_INK),
            size,
        )

    ico_pngs = {
        size: GENERATED / "win" / f"nirvana-{size}.png"
        for size in ICO_SIZES
    }
    _write_ico(GENERATED / "nirvana.ico", ico_pngs)

    runtime = 2 * (len(SMALL_SIZES) + len(MASTER_SIZES))
    print(
        f"iconos: {runtime} PNG de runtime + {len(ICO_SIZES)} PNG win + "
        f"nirvana.ico"
    )


if __name__ == "__main__":
    main()
