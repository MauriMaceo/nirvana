"""Adaptador TTS: Piper persistente con reproducción en streaming.

Mantiene el modelo de voz cargado, sintetiza por frases y reproduce por
chunks. Soporta barge-in: ``stop()`` aborta el stream de audio en curso.
"""

from __future__ import annotations

import json
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

from ...core.chunker import SentenceChunker, clean_for_speech
from ...core.models import TTSSettings, Voice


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

    def _stream_audio(self, texto: str) -> bool:
        try:
            import sounddevice as sd

            voice = self._load_voice()
            generador = voice.synthesize(
                texto, syn_config=self._synth_config()
            )
            primero = next(generador, None)
            if primero is None:
                return False
        except Exception:
            return False

        try:
            with sd.RawOutputStream(
                samplerate=primero.sample_rate,
                channels=primero.sample_channels,
                dtype="int16",
            ) as stream:
                with self._output_lock:
                    self._output_stream = stream
                try:
                    stream.write(primero.audio_int16_bytes)
                    for chunk in generador:
                        if self._stop_event.is_set():
                            try:
                                stream.abort()
                            except Exception:
                                pass
                            return False
                        stream.write(chunk.audio_int16_bytes)
                finally:
                    with self._output_lock:
                        if self._output_stream is stream:
                            self._output_stream = None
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
    """Convierte tokens del LLM en frases habladas, en orden."""

    def __init__(self, tts: PiperTTS, generation: int) -> None:
        self._tts = tts
        self._generation = generation
        self._chunker = SentenceChunker()
        self._queue: queue.Queue[str | None] = queue.Queue()
        self._lock = threading.Lock()
        self._closed = False
        self._cancelled = False
        self._worker = threading.Thread(target=self._work, daemon=True)
        self._tts._register_sink(self)
        self._worker.start()

    def feed(self, text: str) -> None:
        with self._lock:
            if self._closed or self._cancelled:
                return
            frases = self._chunker.feed(text)
        for frase in frases:
            self._queue.put(frase)

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            resto = self._chunker.close()
        for frase in resto:
            self._queue.put(frase)
        self._queue.put(None)

    def cancel(self) -> None:
        with self._lock:
            if self._cancelled:
                return
            self._cancelled = True
            self._closed = True
        while True:
            try:
                self._queue.get_nowait()
            except queue.Empty:
                break
        self._queue.put(None)
        self._tts.stop()

    def _work(self) -> None:
        try:
            while True:
                frase = self._queue.get()
                if frase is None:
                    return
                if self._cancelled or self._generation != self._tts.generation:
                    continue
                try:
                    self._tts._speak_impl(frase, self._generation)
                except Exception:
                    pass
        finally:
            self._tts._unregister_sink(self)


# --- compatibilidad con pruebas/uso aislado ---------------------------


def limpiar_para_tts(texto: str) -> str:
    """Alias histórico usado por scripts y pruebas."""
    return clean_for_speech(texto)
