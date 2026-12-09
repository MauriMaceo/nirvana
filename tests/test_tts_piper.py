from __future__ import annotations

import threading
import time

import numpy as np

from artificial_nirvana.adapters.tts.piper import (
    TTS_GAP_SEG,
    _PiperSpeechSink,
    _trim_silence,
)


def test_trim_silence_quita_silencio_de_los_extremos():
    sr = 16000
    audio = np.concatenate(
        [
            np.zeros(sr // 2, dtype=np.float32),
            np.full(sr // 2, 0.2, dtype=np.float32),
            np.zeros(sr // 2, dtype=np.float32),
        ]
    )

    recortado = _trim_silence(audio, sr)

    assert 0 < recortado.size < audio.size
    assert recortado.size >= sr // 2


def test_trim_silence_descarta_audio_vacio():
    sr = 16000
    assert _trim_silence(np.zeros(1000, dtype=np.float32), sr).size == 0
    assert _trim_silence(np.zeros(0, dtype=np.float32), sr).size == 0


class FakeTTS:
    def __init__(self) -> None:
        self._stop_event = threading.Event()
        self._generation = 1
        self.sinks = []
        self.spoken = []
        self.bound = []

    @property
    def generation(self) -> int:
        return self._generation

    def _register_sink(self, sink) -> None:
        self.sinks.append(sink)

    def _unregister_sink(self, sink) -> None:
        if sink in self.sinks:
            self.sinks.remove(sink)

    def _synth_samples(self, texto):
        return np.full(1000, 0.1, dtype=np.float32), 16000

    def _speak_impl(self, texto, generation=None):
        self.spoken.append(texto)
        return True

    def _bind_output_stream(self, stream) -> None:
        self.bound.append(stream)

    def _unbind_output_stream(self, stream) -> None:
        if stream in self.bound:
            self.bound.remove(stream)

    def stop(self) -> bool:
        self._stop_event.set()
        return True


class FakeStream:
    def __init__(self) -> None:
        self.writes = []
        self.stopped = False

    def write(self, data) -> None:
        self.writes.append(len(data))

    def abort(self) -> None:
        pass

    def stop(self) -> None:
        self.stopped = True

    def close(self) -> None:
        self.stopped = True


def test_sink_inserta_hueco_corto_entre_frases(monkeypatch):
    tts = FakeTTS()
    sink = _PiperSpeechSink(tts, tts.generation)
    stream = FakeStream()
    escrituras: list[tuple[int, bool]] = []

    def fake_write(stream, muestras, sample_rate):
        escrituras.append((len(muestras), bool(np.all(muestras == 0))))
        return True

    monkeypatch.setattr(sink, "_open_stream", lambda sr: stream)
    monkeypatch.setattr(sink, "_write_samples", fake_write)

    sink.feed("Primera frase completa. ")
    sink.feed("Segunda frase completa. ")
    sink.close()

    for _ in range(500):
        if not sink._play_worker.is_alive():
            break
        time.sleep(0.005)

    assert not sink._play_worker.is_alive()
    assert escrituras == [
        (1000, False),
        (int(16000 * TTS_GAP_SEG), True),
        (1000, False),
    ]
    assert stream.stopped is True
    assert 0.0 < TTS_GAP_SEG <= 0.15
