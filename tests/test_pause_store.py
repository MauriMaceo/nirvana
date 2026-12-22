"""Pruebas del almacén de estado de la autocalibración (stt_pause.json)."""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import pytest

from nirvana.adapters.state import pause_store


def _ruta(tmp_path: Path) -> Path:
    return tmp_path / "state" / "stt_pause.json"


def test_roundtrip_guarda_y_carga(tmp_path: Path) -> None:
    ruta = _ruta(tmp_path)
    muestras = [1.23, 1.4, 1.7]
    pause_store.save_pause_samples(muestras, ruta)
    assert pause_store.load_pause_samples(ruta) == muestras


def test_archivo_ausente_devuelve_none(tmp_path: Path) -> None:
    assert pause_store.load_pause_samples(_ruta(tmp_path)) is None


@pytest.mark.parametrize(
    "contenido",
    [
        "{no es json",
        "[]",
        '{"version": 2, "samples": [1.5]}',
        '{"version": 1, "samples": "no lista"}',
        '{"version": 1, "samples": [1.5, "x"]}',
        '{"version": 1, "samples": [1.5, true]}',
    ],
)
def test_contenido_invalido_devuelve_none(
    tmp_path: Path, contenido: str
) -> None:
    ruta = _ruta(tmp_path)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(contenido, encoding="utf-8")
    assert pause_store.load_pause_samples(ruta) is None


def test_guardar_crea_directorio_y_sin_temporal(tmp_path: Path) -> None:
    ruta = _ruta(tmp_path)
    assert not ruta.parent.exists()
    pause_store.save_pause_samples([0.9], ruta)
    assert ruta.exists()
    assert list(ruta.parent.glob("*.tmp")) == []
    assert pause_store.load_pause_samples(ruta) == [0.9]


def test_muestras_vacias_se_persisten(tmp_path: Path) -> None:
    ruta = _ruta(tmp_path)
    pause_store.save_pause_samples([], ruta)
    assert pause_store.load_pause_samples(ruta) == []


@pytest.mark.skipif(
    sys.platform.startswith("win"),
    reason="chmod es best-effort y casi no-op en NTFS",
)
def test_permisos_0600_en_posix(tmp_path: Path) -> None:
    ruta = _ruta(tmp_path)
    pause_store.save_pause_samples([1.5], ruta)
    modo = ruta.stat().st_mode & 0o777
    assert modo == 0o600


def test_ruta_por_defecto_usa_state_dir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    estado = tmp_path / "estado"
    monkeypatch.setattr(
        pause_store, "default_state_dir", lambda: estado
    )
    pause_store.save_pause_samples([1.31])
    archivo = estado / "stt_pause.json"
    assert archivo.exists()
    data = json.loads(archivo.read_text(encoding="utf-8"))
    assert data["version"] == 1
    assert data["samples"] == [1.31]
    assert pause_store.load_pause_samples() == [1.31]


def test_esquema_escrito_correcto(tmp_path: Path) -> None:
    ruta = _ruta(tmp_path)
    pause_store.save_pause_samples([1.25], ruta)
    data = json.loads(ruta.read_text(encoding="utf-8"))
    assert set(data) == {"version", "samples"}
    assert math.isfinite(data["samples"][0])
