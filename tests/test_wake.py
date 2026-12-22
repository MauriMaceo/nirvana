from __future__ import annotations

import json
from pathlib import Path

import numpy as np

import nirvana.adapters.stt.local as stt_local
from nirvana.adapters.stt.local import (
    CHUNK_SIZE,
    SAMPLE_RATE,
    LocalSTT,
    _espera_turno,
    _frase_incompleta,
    _normalizar_texto,
    _recortar_voz,
    _texto_sospechoso,
    _unir_texto,
)


def make_wake(assistant_name: str = "Nirvana", words=None) -> LocalSTT:
    stt = LocalSTT(
        assistant_name,
        vosk_model=Path("/tmp/no-vosk"),
        nemo_model=Path("/tmp/no-sherpa"),
    )
    stt._wake_targets = stt._build_wake_targets(words or [assistant_name])
    return stt


def test_backend_default_linux_es_hibrido(tmp_path, monkeypatch):
    monkeypatch.delenv("NIRVANA_STT_BACKEND", raising=False)
    monkeypatch.setattr(stt_local.sys, "platform", "linux")
    stt = LocalSTT(
        "Nirvana",
        state_path=tmp_path / "pause.json",
        vosk_model=tmp_path / "vosk",
        nemo_model=tmp_path / "nemo",
    )
    assert stt._backend == "hibrido"


def test_backend_default_windows_es_vosk(tmp_path, monkeypatch):
    monkeypatch.delenv("NIRVANA_STT_BACKEND", raising=False)
    monkeypatch.setattr(stt_local.sys, "platform", "win32")
    stt = LocalSTT(
        "Nirvana",
        state_path=tmp_path / "pause.json",
        vosk_model=tmp_path / "vosk",
        nemo_model=tmp_path / "nemo",
    )
    assert stt._backend == "vosk"


def test_backend_entorno_gana_sobre_plataforma(tmp_path, monkeypatch):
    monkeypatch.setenv("NIRVANA_STT_BACKEND", "es")
    monkeypatch.setattr(stt_local.sys, "platform", "win32")
    stt = LocalSTT(
        "Nirvana",
        state_path=tmp_path / "pause.json",
        vosk_model=tmp_path / "vosk",
        nemo_model=tmp_path / "nemo",
    )
    assert stt._backend == "es"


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


def test_resolver_usa_nemo_si_vosk_es_pobre():
    stt = make_wake()
    sherpa = TrackingSherpa()
    stt.sherpa = sherpa
    audio = np.zeros(1600, dtype=np.float32)

    # Una sola palabra para 1.5 s de audio es sospechoso: conviene NeMo.
    assert stt._resolver("hola", audio, 1.5) == "hola"
    assert sherpa.called is True


def test_texto_sospechoso_por_duracion():
    assert _texto_sospechoso("hola", 1.5) is True
    assert _texto_sospechoso("hola qué tal", 1.5) is False
    assert _texto_sospechoso("una frase razonable para el audio", 2.0) is False
    assert _texto_sospechoso("[unk] hola", 1.0) is True
    assert _texto_sospechoso("", 0.5) is True


def test_unir_texto_conserva_segmentos_y_parcial():
    assert _unir_texto(["parte uno", "parte dos"], "parte tres") == (
        "parte uno parte dos parte tres"
    )
    assert _unir_texto([], "solo parcial") == "solo parcial"
    assert _unir_texto(["", "  "], "") == ""


def test_espera_turno_usa_pausa_larga_si_falta_informacion():
    pausa = _espera_turno(
        "quiero saber si",
        habla_seg=2.0,
        silencio_base=0.6,
        silencio_pausa=1.4,
        desde_ultimo_cambio=2.0,
    )
    assert pausa == 1.4

    completa = _espera_turno(
        "¿qué es una derivada?",
        habla_seg=2.0,
        silencio_base=0.6,
        silencio_pausa=1.4,
        desde_ultimo_cambio=2.0,
    )
    assert completa == 0.6


def test_espera_turno_extiende_si_no_hay_texto_o_parcial_reciente():
    sin_texto = _espera_turno(
        "",
        habla_seg=2.0,
        silencio_base=0.6,
        silencio_pausa=1.4,
        desde_ultimo_cambio=None,
    )
    assert sin_texto == 1.4

    reciente = _espera_turno(
        "esto es una prueba",
        habla_seg=2.0,
        silencio_base=0.6,
        silencio_pausa=1.4,
        desde_ultimo_cambio=0.1,
    )
    assert reciente == 1.1


def _tono(segundos: float, amplitud: float = 0.2) -> np.ndarray:
    n = int(SAMPLE_RATE * segundos)
    t = np.arange(n, dtype=np.float32)
    return (amplitud * np.sin(2 * np.pi * 220 * t / SAMPLE_RATE)).astype(
        np.float32
    )


def test_recortar_voz_conserva_pausas_internas():
    audio = np.concatenate(
        [
            np.zeros(int(SAMPLE_RATE * 1.0), dtype=np.float32),
            _tono(0.5),
            np.zeros(int(SAMPLE_RATE * 0.8), dtype=np.float32),
            _tono(0.5),
            np.zeros(int(SAMPLE_RATE * 1.0), dtype=np.float32),
        ]
    )

    voz, duracion = _recortar_voz(audio, 0.02, 0.6)

    # La pausa interna no debe truncar la segunda mitad de la frase.
    assert duracion > 1.5
    assert duracion < 3.0
    assert voz.size > int(SAMPLE_RATE * 1.5)


def test_recortar_voz_incluye_ultimo_bloque_aislado():
    audio = np.concatenate(
        [
            np.zeros(CHUNK_SIZE * 6, dtype=np.float32),
            np.full(CHUNK_SIZE * 4, 0.2, dtype=np.float32),
            np.zeros(CHUNK_SIZE * 4, dtype=np.float32),
            np.full(CHUNK_SIZE, 0.2, dtype=np.float32),
            np.zeros(CHUNK_SIZE * 4, dtype=np.float32),
        ]
    )

    _, duracion = _recortar_voz(audio, 0.02, 0.8)

    # El último bloque con voz, aunque esté aislado y sea corto, cuenta.
    assert duracion >= 1.0


class FakeRecognizer:
    """Simula a Vosk cerrando dos segmentos a mitad de frase."""

    def __init__(self, model, sample_rate):
        self.i = 0

    def AcceptWaveform(self, raw):
        self.i += 1
        return self.i in (2, 5)

    def Result(self):
        return json.dumps(
            {"text": "parte uno" if self.i == 2 else "parte dos"}
        )

    def PartialResult(self):
        return json.dumps({"partial": ""})

    def FinalResult(self):
        return json.dumps({"text": "final"})


def test_listen_une_segmentos_de_vosk(monkeypatch):
    stt = make_wake()
    stt.vosk = object()
    stt.sherpa = None
    stt._ensure_loaded = lambda: None
    monkeypatch.setattr(stt_local, "KaldiRecognizer", FakeRecognizer)

    chunk = np.full(CHUNK_SIZE, 10000, dtype=np.int16).tobytes()
    stt._capture_chunks = lambda stop_event=None: iter([chunk] * 8)

    capturado: dict[str, str] = {}

    def fake_resolver(texto, voz, duracion):
        capturado["texto"] = texto
        return texto

    monkeypatch.setattr(stt, "_resolver", fake_resolver)

    assert stt._listen_impl(silence_seconds=0.6) == (
        "parte uno parte dos final"
    )
    assert capturado["texto"] == "parte uno parte dos final"
