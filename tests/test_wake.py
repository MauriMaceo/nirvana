from __future__ import annotations

from pathlib import Path

import numpy as np

from artificial_nirvana.adapters.stt.local import (
    LocalSTT,
    _frase_incompleta,
    _normalizar_texto,
)


def make_wake(assistant_name: str = "Nirvana", words=None) -> LocalSTT:
    stt = LocalSTT(
        assistant_name,
        vosk_model=Path("/tmp/no-vosk"),
        nemo_model=Path("/tmp/no-sherpa"),
    )
    stt._wake_targets = stt._build_wake_targets(words or [assistant_name])
    return stt


def test_normaliza_texto():
    assert _normalizar_texto("¿Nirvana?") == "nirvana"
    assert _normalizar_texto("  OYE   Nirvana!! ") == "oye nirvana"


def test_wake_detecta_nombre_aislado():
    stt = make_wake()
    assert stt._wake_match("nirvana") is True
    assert stt._wake_match("hey nirvana") is True
    assert stt._wake_match("oye, Nirvana") is True
    assert stt._wake_match("nirvana nirvana") is True


def test_wake_ignora_frases_largas():
    stt = make_wake()
    assert stt._wake_match("") is False
    assert stt._wake_match("una herida mi el cambio") is False
    assert (
        stt._wake_match("mire hermana me ayudas con una derivada") is False
    )
    assert stt._wake_match("hola qué tal cómo estás") is False


def test_wake_incluye_variantes_conocidas():
    stt = make_wake()
    assert stt._wake_match("nirbana") is True
    assert stt._wake_match("mirvana") is True


def test_wake_admite_alias_personalizados():
    stt = make_wake("Aria", ["Aria", "oye aria"])
    assert stt._wake_match("aria") is True
    assert stt._wake_match("oye aria") is True
    assert stt._wake_match("nada que ver") is False


def test_stop_wake_listener_sin_hilo_no_falla():
    stt = make_wake()
    stt.stop_wake_listener()  # nunca se inició: no debe lanzar
    assert stt.wake_running is False


def test_frase_incompleta_detecta_conectores():
    assert _frase_incompleta("quiero saber si") is True
    assert _frase_incompleta("dime") is True
    assert _frase_incompleta("¿qué es una derivada?") is False
    assert _frase_incompleta("") is False


class TrackingSherpa:
    def __init__(self) -> None:
        self.called = False

    def create_stream(self):
        self.called = True
        raise RuntimeError("no debería decodificar")


def test_resolver_evita_nemo_en_turnos_cortos():
    stt = make_wake()
    sherpa = TrackingSherpa()
    stt.sherpa = sherpa
    audio = np.zeros(1600, dtype=np.float32)

    assert stt._resolver("hola qué tal", audio, 1.5) == "hola qué tal"
    assert sherpa.called is False

    stt._resolver("hola qué tal", audio, 3.0)
    assert sherpa.called is True
