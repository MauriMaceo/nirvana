"""Comprueba los assets del icono de Nirvana y su empaquetado.

Los PNG y el .ico los genera packaging/icons/build.py; los SVG son la
fuente de verdad vectorial (D16 en CONTEXT.md).
"""

from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ICONS = ROOT / "src" / "nirvana" / "data" / "icons"
GENERATED = ROOT / "packaging" / "icons" / "generated"

SIZES = (16, 24, 32, 48, 64, 128, 256, 512)


def test_svg_masters_exist() -> None:
    assert (ICONS / "nirvana.svg").exists()
    assert (ICONS / "nirvana-small.svg").exists()


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("stem", ["nirvana", "nirvana-light"])
def test_runtime_png_variants(size: int, stem: str) -> None:
    path = ICONS / f"{stem}-{size}.png"
    assert path.exists(), f"falta {path.name}: ejecuta packaging/icons/build.py"


def test_ico_container_is_valid() -> None:
    path = GENERATED / "nirvana.ico"
    assert path.exists(), "falta nirvana.ico: ejecuta packaging/icons/build.py"
    data = path.read_bytes()
    assert data[:4] == b"\x00\x00\x01\x00"
    count = int.from_bytes(data[4:6], "little")
    assert count >= 7
    assert len(data) > 10_000


def test_icons_dir_helper_points_to_package_data() -> None:
    from nirvana.config import icons_dir

    assert (icons_dir() / "nirvana.svg").exists()
    assert (icons_dir() / "nirvana-24.png").exists()
