"""Pruebas de la integración del calibrador de pausa en el STT local.

La sonda real se valida alimentando muestras de reanudación a través de
``LocalSTT.register_pause`` sin micrófono; el arranque usa rutas de estado
temporales para no tocar el XDG real del usuario.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from nirvana.adapters.stt.local import LocalSTT
from nirvana.adapters.state import pause_store


def _stt(tmp_path: Path, **kwargs) -> LocalSTT:
    ruta = tmp_path / "stt_pause.json"
    return LocalSTT(
        "Nirvana", state_path=ruta, persist_every=1, **kwargs
    )


def test_sin_muestras_el_valor_por_defecto_es_1_5(tmp_path: Path) -> None:
    stt = _stt(tmp_path)
    assert stt.doubt_seconds() == 1.5


def test_pausas_simuladas_09_14_17(tmp_path: Path) -> None:
    stt = _stt(tmp_path)
    for _ in range(4):
        stt.register_pause(0.9)
    #//Cuatro muestras de 0.9 s: baja despacio hasta 1.4//
    assert stt.doubt_seconds() == 1.4
    for _ in range(2):
        stt.register_pause(1.7)
    #//Escalon intermedio: subir rapido avanza de 1.4 a 1.6//
    assert stt.doubt_seconds() == 1.6
    for _ in range(6):
        stt.register_pause(1.7)
    for _ in range(4):
        stt.register_pause(1.7)
    #//Ventana solo con 1.7 s: toca el techo del calibrador//
    assert stt.doubt_seconds() == 1.8


def test_clamp_inferior_con_muestras_cortas(tmp_path: Path) -> None:
    stt = _stt(tmp_path)
    for _ in range(12):
        stt.register_pause(0.5)
    #//Bajar despacio: 1.4 -> 1.3 -> 1.2 (suelo del calibrador)//
    assert stt.doubt_seconds() == 1.2


def test_muestras_fuera_de_rango_se_descartan(tmp_path: Path) -> None:
    stt = _stt(tmp_path)
    assert stt.register_pause(0.1) == 1.5
    assert stt.register_pause(4.2) == 1.5
    assert list(stt._calibrator.samples) == []


def test_persistencia_por_lote_y_recarga(tmp_path: Path) -> None:
    stt = _stt(tmp_path)
    for _ in range(4):
        stt.register_pause(1.7)
    ruta = tmp_path / "stt_pause.json"
    assert ruta.exists()
    muestras = pause_store.load_pause_samples(ruta)
    assert muestras == [1.7, 1.7, 1.7, 1.7]
    #//Un arranque posterior hereda el historial y su estimacion//
    segundo = _stt(tmp_path)
    assert segundo.doubt_seconds() == 1.7


def test_archivo_corrupto_arranca_con_1_5(tmp_path: Path) -> None:
    ruta = tmp_path / "stt_pause.json"
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text("{no json", encoding="utf-8")
    stt = _stt(tmp_path)
    assert stt.doubt_seconds() == 1.5
    assert json.loads(json.dumps("ok")) == "ok"


def test_override_manual_gana_sobre_calibrado(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("NIRVANA_STT_PAUSA", "1.35")
    stt = _stt(tmp_path)
    assert stt.doubt_seconds() == 1.35
    stt.register_pause(1.7)
    #//Con override activo, las muestras no mueven la pausa efectiva//
    assert stt.doubt_seconds() == 1.35


def test_shutdown_persiste_el_resto(tmp_path: Path) -> None:
    stt = LocalSTT(
        "Nirvana",
        state_path=tmp_path / "stt_pause.json",
        persist_every=100,
    )
    stt.register_pause(1.4)
    stt.register_pause(1.4)
    assert not (tmp_path / "stt_pause.json").exists()
    stt.shutdown()
    assert pause_store.load_pause_samples(
        tmp_path / "stt_pause.json"
    ) == [1.4, 1.4]


def test_calibrador_inyectable_para_otros_tests(tmp_path: Path) -> None:
    from nirvana.core.pause import PauseCalibrator

    calibrador = PauseCalibrator(language="es", initial=1.5)
    stt = LocalSTT(
        "Nirvana",
        state_path=tmp_path / "otro.json",
        pause_calibrator=calibrador,
        persist_every=1,
    )
    stt.register_pause(1.7)
    assert calibrador.samples == (1.7,)
