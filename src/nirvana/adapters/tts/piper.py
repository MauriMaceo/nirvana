"""Adaptador TTS: Piper persistente con reproducción en streaming.

Mantiene el modelo de voz cargado, sintetiza por frases y reproduce por
chunks. Soporta barge-in: ``stop()`` aborta el stream de audio en curso.
"""

from __future__ import annotations

import json
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

import numpy as np

from ...core.chunker import SentenceChunker, clean_for_speech
from ...core.models import TTSSettings, Voice

# Pausa controlada entre frases. Piper suele dejar bastante silencio al
# final de cada síntesis; recortarlo y añadir un hueco corto evita el
# efecto de "frases separadas" y suena más natural.
def _tts_gap() -> float:
    value = os.getenv("NIRVANA_TTS_GAP", "").strip()
    try:
        return max(0.0, float(value or "0.08"))
    except ValueError:
        return 0.08


TTS_GAP_SEG = _tts_gap()
TTS_TRIM_REL = 0.02
TTS_TRIM_MIN = 0.002
TTS_TRIM_PAD_SEG = 0.025
TTS_WRITE_BLOCK_SEG = 0.04


def _trim_silence(
    samples: np.ndarray,
    sample_rate: int,
    *,
    rel: float = TTS_TRIM_REL,
    pad: float = TTS_TRIM_PAD_SEG,
) -> np.ndarray:
    """Quita el silencio de los extremos de una frase sintetizada."""
    audio = np.asarray(samples, dtype=np.float32).reshape(-1)
    if audio.size == 0:
        return np.zeros(0, dtype=np.float32)
    pico = float(np.max(np.abs(audio)))
    if pico < 1e-4:
        return np.zeros(0, dtype=np.float32)
    umbral = max(pico * rel, TTS_TRIM_MIN)
    indices = np.flatnonzero(np.abs(audio) > umbral)
    if indices.size == 0:
        return np.zeros(0, dtype=np.float32)
    pad_n = int(sample_rate * pad)
    inicio = max(0, int(indices[0]) - pad_n)
    fin = min(audio.size, int(indices[-1]) + pad_n + 1)
    return audio[inicio:fin].copy()


class PiperTTS:
    """Motor Piper para una voz concreta."""

    def __init__(
        self,
        voice: Voice,
        voices_dir: Path,
        settings: TTSSettings | None = None,
    ) -> None:
        self.voice = voice
        self.voices_dir = Path(voices_dir)
        self.settings = (settings or TTSSettings()).normalized()
        self.model_path = self.voices_dir / voice.filename
        self._voice_obj = None
        self._voice_lock = threading.Lock()
        self._speak_lock = threading.Lock()
        self._stop_event = threading.Event()
        self._output_stream = None
        self._output_lock = threading.Lock()
        self._generation = 0
        self._generation_lock = threading.Lock()
        self._preload_thread: threading.Thread | None = None
        self._shutdown = threading.Event()
        self._workers: set[threading.Thread] = set()
        self._workers_lock = threading.Lock()
        self._sinks: set["_PiperSpeechSink"] = set()
        self._sinks_lock = threading.Lock()

    # --- carga ---------------------------------------------------------

    @property
    def available(self) -> bool:
        return self.model_path.exists()

    def _load_voice(self):
        if self._voice_obj is not None:
            return self._voice_obj
        with self._voice_lock:
            if self._voice_obj is None:
                from piper import PiperVoice

                self._voice_obj = PiperVoice.load(str(self.model_path))
        return self._voice_obj

    def preload(self) -> None:
        if self._shutdown.is_set():
            return
        if not self.available or self._voice_obj is not None:
            return
        if self._preload_thread is not None and self._preload_thread.is_alive():
            return
        # Hilo no daemon: si el usuario cierra mientras se carga el modelo,
        # Python espera a que termine en vez de destruir ONNX a medias.
        self._preload_thread = threading.Thread(
            target=self._load_voice, daemon=False
        )
        self._preload_thread.start()

    def shutdown(self) -> None:
        """Detiene el audio y espera a la carga en curso."""
        self._shutdown.set()
        with self._sinks_lock:
            sinks = list(self._sinks)
        for sink in sinks:
            try:
                sink.cancel()
            except Exception:
                pass
        self.stop()
        with self._workers_lock:
            workers = list(self._workers)
        for worker in workers:
            worker.join(timeout=2.0)
        if self._preload_thread is not None:
            self._preload_thread.join(timeout=5.0)
            self._preload_thread = None

    def _register_sink(self, sink: "_PiperSpeechSink") -> None:
        with self._sinks_lock:
            self._sinks.add(sink)

    def _unregister_sink(self, sink: "_PiperSpeechSink") -> None:
        with self._sinks_lock:
            self._sinks.discard(sink)

    @property
    def is_speaking(self) -> bool:
        """True mientras quede audio por reproducir o una síntesis activa."""
        with self._workers_lock:
            if self._workers:
                return True
        with self._sinks_lock:
            if self._sinks:
                return True
        with self._output_lock:
            return self._output_stream is not None

    # --- síntesis ------------------------------------------------------

    def _synth_config(self):
        from piper.config import SynthesisConfig

        return SynthesisConfig(
            length_scale=self.settings.length_scale,
            noise_scale=self.settings.noise_scale,
            noise_w_scale=self.settings.noise_w_scale,
        )

    def _synth_samples(self, texto: str) -> tuple[np.ndarray, int] | None:
        """Sintetiza una frase y devuelve muestras float32 sin silencios.

        Se acumulan todos los ``AudioChunk`` que Piper emite para la frase
        (una frase puede producir varios) y se recortan los extremos.
        """
        try:
            voice = self._load_voice()
            generador = voice.synthesize(
                texto, syn_config=self._synth_config()
            )
            primero = next(generador, None)
            if primero is None:
                return None
            sample_rate = int(primero.sample_rate)
            partes = [
                np.asarray(
                    primero.audio_float_array, dtype=np.float32
                ).reshape(-1)
            ]
            for chunk in generador:
                if self._stop_event.is_set():
                    return None
                partes.append(
                    np.asarray(
                        chunk.audio_float_array, dtype=np.float32
                    ).reshape(-1)
                )
            muestras = (
                np.concatenate(partes) if len(partes) > 1 else partes[0]
            )
            muestras = _trim_silence(muestras, sample_rate)
            if muestras.size == 0:
                return None
            return muestras, sample_rate
        except Exception:
            return None

    def _bind_output_stream(self, stream) -> None:
        with self._output_lock:
            self._output_stream = stream

    def _unbind_output_stream(self, stream) -> None:
        with self._output_lock:
            if self._output_stream is stream:
                self._output_stream = None

    def _write_samples(self, stream, muestras: np.ndarray, sample_rate: int) -> bool:
        bloque = max(1, int(sample_rate * TTS_WRITE_BLOCK_SEG))
        data = np.clip(
            np.asarray(muestras, dtype=np.float32) * 32767.0, -32768, 32767
        ).astype(np.int16)
        for i in range(0, len(data), bloque):
            if self._stop_event.is_set():
                try:
                    stream.abort()
                except Exception:
                    pass
                return False
            try:
                stream.write(data[i : i + bloque].tobytes())
            except Exception:
                return False
        return True

    def _stream_audio(self, texto: str) -> bool:
        resultado = self._synth_samples(texto)
        if resultado is None:
            return False
        muestras, sample_rate = resultado
        try:
            import sounddevice as sd

            with sd.RawOutputStream(
                samplerate=sample_rate,
                channels=1,
                dtype="int16",
            ) as stream:
                self._bind_output_stream(stream)
                try:
                    if not self._write_samples(stream, muestras, sample_rate):
                        return False
                finally:
                    self._unbind_output_stream(stream)
            return not self._stop_event.is_set()
        except Exception:
            return False

    def _synthesize_wav(self, texto: str) -> Path | None:
        if not self.available or shutil.which("piper") is None:
            return None
        try:
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
                wav_path = Path(f.name)
            subprocess.run(
                [
                    "piper",
                    "--model",
                    str(self.model_path),
                    "--length_scale",
                    str(self.settings.length_scale),
                    "--noise_scale",
                    str(self.settings.noise_scale),
                    "--noise_w",
                    str(self.settings.noise_w_scale),
                    "--output_file",
                    str(wav_path),
                ],
                input=texto,
                text=True,
                timeout=120,
                capture_output=True,
            )
            return wav_path
        except (subprocess.TimeoutExpired, OSError):
            return None

    def _play_wav(self, wav_path: Path) -> bool:
        for player in ("paplay", "aplay", "ffplay"):
            if shutil.which(player) is None:
                continue
            cmd = [player]
            if player == "ffplay":
                cmd += ["-nodisp", "-autoexit", "-loglevel", "quiet"]
            cmd.append(str(wav_path))
            try:
                subprocess.run(cmd, timeout=120, capture_output=True)
                return True
            except (subprocess.TimeoutExpired, OSError):
                continue
        return False

    def _speak_wav(self, texto: str) -> bool:
        wav_path = self._synthesize_wav(texto)
        if wav_path is None:
            return False
        try:
            return self._play_wav(wav_path)
        finally:
            wav_path.unlink(missing_ok=True)

    def _speak_system(self, texto: str) -> bool:
        if sys.platform == "win32":
            powershell = shutil.which("powershell") or shutil.which("pwsh")
            if powershell is None:
                return False
            script = (
                "Add-Type -AssemblyName System.Speech; "
                "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                f"$s.Speak({json.dumps(texto)})"
            )
            try:
                result = subprocess.run(
                    [powershell, "-NoProfile", "-Command", script],
                    capture_output=True,
                    text=True,
                    timeout=120,
                )
                return result.returncode == 0
            except (subprocess.TimeoutExpired, OSError):
                return False

        if shutil.which("spd-say") is None:
            return False
        try:
            result = subprocess.run(
                ["spd-say", texto], capture_output=True, text=True, timeout=120
            )
            return result.returncode == 0
        except (subprocess.TimeoutExpired, OSError):
            return False

    def _speak_impl(self, texto: str, generation: int | None = None) -> bool:
        if self._shutdown.is_set():
            return False
        if generation is not None and generation != self.generation:
            return False
        if self._stop_event.is_set():
            return False

        limpio = clean_for_speech(texto)
        if not limpio:
            return False

        with self._speak_lock:
            if generation is not None and generation != self.generation:
                return False
            if self._stop_event.is_set():
                return False
            if self.available:
                if self._stream_audio(limpio):
                    return True
                if self._stop_event.is_set():
                    return False
                if self._speak_wav(limpio):
                    return True
            return self._speak_system(limpio)

    def speak(self, text: str, *, wait: bool = False) -> bool:
        if not text or not text.strip() or self._shutdown.is_set():
            return False
        self._stop_event.clear()
        if wait:
            return self._speak_impl(text)
        worker = threading.Thread(
            target=self._worker_speak, args=(text,), daemon=True
        )
        with self._workers_lock:
            self._workers.add(worker)
        worker.start()
        return True

    def _worker_speak(self, text: str) -> None:
        try:
            self._speak_impl(text)
        finally:
            with self._workers_lock:
                self._workers.discard(threading.current_thread())

    def stop(self) -> bool:
        """Interrumpe el audio en curso (barge-in)."""
        activo = False
        with self._generation_lock:
            self._generation += 1
        self._stop_event.set()

        with self._output_lock:
            stream = self._output_stream
            self._output_stream = None
        if stream is not None:
            try:
                stream.abort()
                activo = True
            except Exception:
                pass

        if sys.platform != "win32" and shutil.which("spd-say") is not None:
            try:
                subprocess.run(
                    ["spd-say", "-C"],
                    capture_output=True,
                    timeout=5,
                )
                activo = True
            except (subprocess.TimeoutExpired, OSError):
                pass
        return activo

    def open_stream(self) -> "_PiperSpeechSink":
        self.stop()
        self._stop_event.clear()
        with self._generation_lock:
            self._generation += 1
            generation = self._generation
        return _PiperSpeechSink(self, generation)

    @property
    def generation(self) -> int:
        with self._generation_lock:
            return self._generation


class _PiperSpeechSink:
    """Convierte tokens del LLM en frases habladas, en orden.

    Usa dos hilos: uno sintetiza la siguiente frase mientras otro reproduce
    la actual. Así el audio entre frases no espera a que Piper termine de
    generar la siguiente, y la pausa se controla con ``TTS_GAP_SEG``.
    """

    def __init__(self, tts: PiperTTS, generation: int) -> None:
        self._tts = tts
        self._generation = generation
        self._chunker = SentenceChunker()
        self._text_queue: queue.Queue[str | None] = queue.Queue()
        self._audio_queue: queue.Queue[
            tuple[str, tuple[np.ndarray, int] | None] | None
        ] = queue.Queue()
        self._lock = threading.Lock()
        self._closed = False
        self._cancelled = False
        self._first_audio = True
        self._synth_worker = threading.Thread(
            target=self._synth_work, daemon=True
        )
        self._play_worker = threading.Thread(
            target=self._play_work, daemon=True
        )
        self._tts._register_sink(self)
        self._synth_worker.start()
        self._play_worker.start()

    def feed(self, text: str) -> None:
        with self._lock:
            if self._closed or self._cancelled:
                return
            frases = self._chunker.feed(text)
        for frase in frases:
            self._text_queue.put(frase)

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            resto = self._chunker.close()
        for frase in resto:
            self._text_queue.put(frase)
        self._text_queue.put(None)

    def cancel(self) -> None:
        with self._lock:
            if self._cancelled:
                return
            self._cancelled = True
            self._closed = True
        for cola in (self._text_queue, self._audio_queue):
            while True:
                try:
                    cola.get_nowait()
                except queue.Empty:
                    break
        self._text_queue.put(None)
        self._audio_queue.put(None)
        self._tts.stop()

    def _synth_work(self) -> None:
        while True:
            frase = self._text_queue.get()
            if frase is None:
                self._audio_queue.put(None)
                return
            if self._cancelled or self._generation != self._tts.generation:
                continue
            resultado: tuple[np.ndarray, int] | None = None
            try:
                resultado = self._tts._synth_samples(frase)
            except Exception:
                resultado = None
            if self._cancelled:
                return
            self._audio_queue.put((frase, resultado))

    def _play_work(self) -> None:
        stream = None
        try:
            while True:
                item = self._audio_queue.get()
                if item is None:
                    return
                frase, resultado = item
                if self._cancelled or self._generation != self._tts.generation:
                    return
                if resultado is None:
                    # Sin Piper/sounddevice: usar el camino clásico de una
                    # frase (incluye los motores alternativos). Si ya hay un
                    # stream abierto, se omite la frase para no abrir otro
                    # stream en paralelo.
                    if stream is None:
                        try:
                            self._tts._speak_impl(frase, self._generation)
                        except Exception:
                            pass
                    continue

                muestras, sample_rate = resultado
                if stream is None:
                    stream = self._open_stream(sample_rate)
                    if stream is None:
                        try:
                            self._tts._speak_impl(frase, self._generation)
                        except Exception:
                            pass
                        continue
                    self._tts._bind_output_stream(stream)

                if not self._first_audio:
                    hueco = np.zeros(
                        int(sample_rate * TTS_GAP_SEG), dtype=np.float32
                    )
                    if not self._write_samples(stream, hueco, sample_rate):
                        return
                self._first_audio = False
                if not self._write_samples(stream, muestras, sample_rate):
                    return
        finally:
            if stream is not None:
                self._tts._unbind_output_stream(stream)
                try:
                    stream.stop()
                except Exception:
                    pass
                try:
                    stream.close()
                except Exception:
                    pass
            self._tts._unregister_sink(self)

    def _open_stream(self, sample_rate: int):
        try:
            import sounddevice as sd

            stream = sd.RawOutputStream(
                samplerate=sample_rate,
                channels=1,
                dtype="int16",
            )
            stream.start()
            return stream
        except Exception:
            return None

    def _write_samples(
        self, stream, muestras: np.ndarray, sample_rate: int
    ) -> bool:
        bloque = max(1, int(sample_rate * TTS_WRITE_BLOCK_SEG))
        data = np.clip(
            np.asarray(muestras, dtype=np.float32) * 32767.0, -32768, 32767
        ).astype(np.int16)
        for i in range(0, len(data), bloque):
            if (
                self._cancelled
                or self._generation != self._tts.generation
                or self._tts._stop_event.is_set()
            ):
                try:
                    stream.abort()
                except Exception:
                    pass
                return False
            try:
                stream.write(data[i : i + bloque].tobytes())
            except Exception:
                return False
        return True


# --- compatibilidad con pruebas/uso aislado ---------------------------


def limpiar_para_tts(texto: str) -> str:
    """Alias histórico usado por scripts y pruebas."""
    return clean_for_speech(texto)
