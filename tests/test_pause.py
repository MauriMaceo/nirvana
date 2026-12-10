from __future__ import annotations

import pytest

from nirvana.core.pause import (
    MAX_DOUBT_SECONDS,
    MIN_DOUBT_SECONDS,
    PauseCalibrator,
)


def test_sin_muestras_suficientes_mantiene_el_valor_inicial():
    cal = PauseCalibrator()
    cal.extend([1.7] * 3)
    assert cal.doubt_seconds() == 1.5


def test_subida_rapida_pero_limitada_a_0_20():
    cal = PauseCalibrator()
    cal.extend([1.7] * 4)
    assert cal.doubt_seconds() == 1.7
    cal.add_sample(1.7)
    assert cal.doubt_seconds() == 1.8


def test_bajada_lenta_de_0_10_por_muestra():
    cal = PauseCalibrator(initial=1.8)
    cal.extend([0.9] * 3)
    assert cal.doubt_seconds() == 1.8

    cal.add_sample(0.9)
    assert cal.doubt_seconds() == 1.7
    cal.add_sample(0.9)
    assert cal.doubt_seconds() == 1.6

    cal.extend([0.9] * 10)
    assert cal.doubt_seconds() == MIN_DOUBT_SECONDS


def test_banda_muerta_evita_oscilacion():
    cal = PauseCalibrator(initial=1.6)
    cal.extend([1.3] * 4)
    assert cal.doubt_seconds() == 1.6


def test_no_supera_los_limites():
    cal = PauseCalibrator()
    cal.extend([2.0] * 8)
    assert cal.doubt_seconds() == MAX_DOUBT_SECONDS

    cal.reset()
    cal.extend([0.4] * 40)
    assert cal.doubt_seconds() == MIN_DOUBT_SECONDS


def test_pausas_simuladas_0_9_1_4_1_7():
    cal = PauseCalibrator()
    cal.extend([0.9, 1.4, 1.7, 1.7])
    assert cal.doubt_seconds() == 1.7


def test_ventana_limita_las_muestras_guardadas():
    cal = PauseCalibrator(window=8)
    cal.extend([1.4] * 20)
    assert len(cal.samples) == 8


def test_extend_devuelve_w_y_conserva_el_orden():
    cal = PauseCalibrator(window=8)
    assert cal.extend([1.7, 1.4]) == 1.5
    assert cal.samples == (1.7, 1.4)


def test_ignora_muestras_invalidas():
    cal = PauseCalibrator()
    cal.extend([0, -1.0, float("nan"), float("inf"), None, "no"])
    assert cal.samples == ()
    assert cal.doubt_seconds() == 1.5


def test_reset_vuelve_al_inicial_y_limpia_muestras():
    cal = PauseCalibrator()
    cal.extend([1.7] * 4)
    assert cal.doubt_seconds() == 1.7

    cal.reset()
    assert cal.doubt_seconds() == 1.5
    assert cal.samples == ()

    cal.reset(1.86)
    assert cal.doubt_seconds() == 1.8


def test_initial_fuera_de_rango_se_recorta():
    assert PauseCalibrator(initial=5.0).doubt_seconds() == MAX_DOUBT_SECONDS
    assert PauseCalibrator(initial=0.1).doubt_seconds() == MIN_DOUBT_SECONDS


def test_redondeo_a_dos_decimales():
    cal = PauseCalibrator(lower=1.0, upper=2.0)
    cal.extend([1.234] * 4)
    assert cal.doubt_seconds() == 1.53


def test_conserva_el_idioma():
    cal = PauseCalibrator(language=" en ")
    assert cal.language == "en"


@pytest.mark.parametrize(
    "kwargs",
    [
        {"window": 0},
        {"min_samples": 0},
        {"lower": 0},
        {"lower": 2.0, "upper": 1.0},
        {"language": "  "},
    ],
)
def test_parametros_invalidos(kwargs):
    with pytest.raises(ValueError):
        PauseCalibrator(**kwargs)
