"""Adaptador STT local híbrido: Vosk (turnos cortos) + NeMo ES (frases).

La captura usa ``sounddevice`` cuando está disponible (Linux, Windows y
macOS) y cae a ``arecord`` en Linux como respaldo. El VAD, el recorte y
la selección por duración se conservan del motor original ya validado.
"""

from __future__ import annotations

import json
import os
import queue
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

import numpy as np

from ...config import stt_model_paths

try:  # Vosk: turnos cortos.
    from vosk import KaldiRecognizer, Model, SetLogLevel
except Exception:  # pragma: no cover - entorno sin Vosk
    KaldiRecognizer = Model = None  # type: ignore[assignment]
    SetLogLevel = None  # type: ignore[assignment]

try:  # sherpa-onnx: frases largas.
    import sherpa_onnx
except Exception:  # pragma: no cover - entorno sin sherpa-onnx
    sherpa_onnx = None  # type: ignore[assignment]


def _env(*names: str, default: str = "") -> str:
    for name in names:
        value = os.getenv(name, "").strip()
        if value:
            return value
    return default


SAMPLE_RATE = 16000
CHUNK_SIZE = 2000  # 0.125 s
SILENCIO_MAX_SEG = float(
    _env("NIRVANA_STT_SILENCIO", "MADISON_STT_SILENCIO", default="0.5")
)
SILENCIO_INICIAL_SEG = float(
    _env("NIRVANA_STT_SILENCIO_INICIAL", "MADISON_STT_SILENCIO_INICIAL", default="3.0")
)
TIEMPO_MAX_SEG = float(
    _env("NIRVANA_STT_TIEMPO_MAX", "MADISON_STT_TIEMPO_MAX", default="10.0")
)
DESCARTE_INICIAL_SEG = float(
    _env("NIRVANA_STT_CALIBRACION", "MADISON_STT_CALIBRACION", default="0.15")
)
UMBRAL_RMS_MIN = 0.02
UMBRAL_RMS_MAX = 0.20
FACTOR_UMBRAL = 2.5
CORTE_CORTO_SEG = float(
    _env("NIRVANA_STT_CORTO", "MADISON_STT_CORTO", default="1.2")
)
PAD_SEG = float(_env("NIRVANA_STT_PAD", "MADISON_STT_PAD", default="0.30"))
BACKEND_DEFAULT = _env(
    "NIRVANA_STT_BACKEND", "MADISON_STT_BACKEND", default="hibrido"
).lower()
DEBUG = _env("DEBUG_STT", default="0") == "1"

_REPETIDO = re.compile(r"\b(\w+)(?:\s+\1\b){2,}", re.IGNORECASE)

# Confusiones típicas en audio de menos de un segundo.
_CORRECCIONES_CORTAS = {
    "hulk": "hola",
    "talk": "hola",
    "tala": "hola",
    "cala": "hola",
    "tola": "hola",
    "tela": "hola",
    "tale": "hola",
    "dollar": "hola",
    "olea": "hola",
    "tolea": "hola",
    "toleda": "hola",
    "tolera": "hola",
    "nos": "no",
    "male": "vale",
}


def _log(*args) -> None:
    if DEBUG:
        print("[stt]", *args)


class LocalSTT:
    """Reconocimiento híbrido con carga perezosa y precarga en segundo plano."""

    def __init__(
        self,
        assistant_name: str = "Nirvana",
        *,
        vosk_model: Path | None = None,
        nemo_model: Path | None = None,
        backend: str | None = None,
        silence_seconds: float = SILENCIO_MAX_SEG,
        initial_silence_seconds: float = SILENCIO_INICIAL_SEG,
        timeout_seconds: float = TIEMPO_MAX_SEG,
    ) -> None:
        default_vosk, default_nemo = stt_model_paths()
        self._vosk_dir = Path(vosk_model) if vosk_model else default_vosk
        self._nemo_dir = Path(nemo_model) if nemo_model else default_nemo
        self._backend = (backend or BACKEND_DEFAULT).strip().lower()
        self._silence = silence_seconds
        self._initial_silence = initial_silence_seconds
        self._timeout = timeout_seconds
        self._assistant_name = assistant_name
        self._name_variants = self._build_name_variants(assistant_name)

        self.vosk = None
        self.sherpa = None
        self._loaded = False
        self._load_lock = threading.Lock()
        self._load_error = ""
        self._sherpa_lock = threading.Lock()
        self._preload_thread: threading.Thread | None = None
        self._shutdown = threading.Event()
        self._stop_listening = threading.Event()
        self._active_listen_thread: threading.Thread | None = None
        self._listen_lock = threading.Lock()

    # --- nombre --------------------------------------------------------

    @staticmethod
    def _build_name_variants(name: str) -> set[str]:
        base = (name or "").strip().lower()
        variants = {base} if base else set()
        if base == "nirvana":
            variants |= {"nirbana", "mirvana", "nirvanna", "nibana", "nirvaba"}
        elif base == "madison":
            variants |= {"mason", "marisol", "marison", "may son"}
        return variants

    def set_name(self, name: str) -> None:
        self._assistant_name = name
        self._name_variants = self._build_name_variants(name)

    # --- carga ---------------------------------------------------------

    def _ensure_loaded(self) -> None:
        if self._loaded:
            return
        with self._load_lock:
            if self._loaded:
                return
            errores: list[str] = []
            if self._backend in ("hibrido", "auto", "vosk"):
                try:
                    self.vosk = self._cargar_vosk()
                except Exception as exc:
                    errores.append(f"Vosk: {exc}")
            if self._backend in ("hibrido", "auto", "es", "parakeet"):
                try:
                    self.sherpa = self._cargar_sherpa(self._nemo_dir)
                except Exception as exc:
                    errores.append(f"sherpa: {exc}")
            if self.vosk is None and self.sherpa is None:
                self._load_error = " | ".join(errores) or "sin motores disponibles"
                raise RuntimeError(
                    "No hay ningún motor STT disponible. Instala Vosk y su "
                    f"modelo español, o sherpa-onnx. ({self._load_error})"
                )
            self._loaded = True
            motores = []
            if self.vosk is not None:
                motores.append("Vosk corto")
            if self.sherpa is not None:
                motores.append("NeMo ES largo")
            _log("Motores STT: " + " + ".join(motores))

    def preload(self) -> None:
        if self._shutdown.is_set():
            return
        if self._loaded:
            return
        if self._preload_thread is not None and self._preload_thread.is_alive():
            return

        def _cargar() -> None:
            try:
                self._ensure_loaded()
            except Exception as exc:
                _log(f"No se pudo precargar el STT: {type(exc).__name__}: {exc}")

        # No daemon: si se cierra la app durante la carga, se espera a que
        # termine en vez de destruir los modelos a medias.
        self._preload_thread = threading.Thread(target=_cargar, daemon=False)
        self._preload_thread.start()

    def stop_listening(self) -> None:
        self._stop_listening.set()

    def shutdown(self) -> None:
        self._shutdown.set()
        self._stop_listening.set()
        with self._listen_lock:
            listen_thread = self._active_listen_thread
        if listen_thread is not None and listen_thread is not threading.current_thread():
            listen_thread.join(timeout=3.0)
        if self._preload_thread is not None:
            self._preload_thread.join(timeout=10.0)
            self._preload_thread = None

    def _cargar_vosk(self):
        if Model is None:
            raise RuntimeError("Vosk no está instalado (pip install vosk).")
        if not self._vosk_dir.exists():
            raise RuntimeError(f"Modelo Vosk no encontrado en {self._vosk_dir}.")
        if SetLogLevel is not None:
            SetLogLevel(-1)
        t0 = time.time()
        modelo = Model(str(self._vosk_dir))
        _log(f"Vosk cargado en {time.time() - t0:.2f}s")
        return modelo

    def _cargar_sherpa(self, ruta: Path):
        if sherpa_onnx is None:
            raise RuntimeError("sherpa-onnx no está instalado.")
        if not ruta.exists():
            raise RuntimeError(f"Modelo sherpa-onnx no encontrado en {ruta}.")
        t0 = time.time()
        recognizer = sherpa_onnx.OfflineRecognizer.from_transducer(
            tokens=str(ruta / "tokens.txt"),
            encoder=str(_elegir_encoder(ruta)),
            decoder=str(ruta / "decoder.int8.onnx"),
            joiner=str(ruta / "joiner.int8.onnx"),
            model_type="nemo_transducer",
            feature_dim=80,
            num_threads=2,
            sample_rate=SAMPLE_RATE,
            provider="cpu",
        )
        _log(f"NeMo ES cargado en {time.time() - t0:.2f}s")
        return recognizer

    # --- captura -------------------------------------------------------

    def _capture_chunks(self):
        """Genera bloques de audio int16 de ``CHUNK_SIZE`` muestras."""
        try:
            import sounddevice as sd
        except Exception:
            sd = None

        if sd is not None:
            try:
                audio_queue: queue.Queue[bytes] = queue.Queue()

                def callback(indata, frames, time_info, status) -> None:
                    audio_queue.put(bytes(indata))

                kwargs = {
                    "samplerate": SAMPLE_RATE,
                    "channels": 1,
                    "dtype": "int16",
                    "blocksize": CHUNK_SIZE,
                    "callback": callback,
                }
                device = _env(
                    "NIRVANA_INPUT_DEVICE", "MADISON_INPUT_DEVICE"
                )
                if device:
                    kwargs["device"] = device
                with sd.RawInputStream(**kwargs):
                    while not self._stop_listening.is_set():
                        try:
                            yield audio_queue.get(timeout=0.1)
                        except queue.Empty:
                            continue
                return
            except Exception as exc:
                _log(f"sounddevice no disponible ({exc}); usando arecord.")

        yield from self._capture_arecord()

    def _capture_arecord(self):
        if shutil.which("arecord") is None:
            raise RuntimeError(
                "No hay captura de audio disponible. Instala PortAudio "
                "(sounddevice) o arecord."
            )
        proc = subprocess.Popen(
            [
                "arecord",
                "-f",
                "S16_LE",
                "-r",
                str(SAMPLE_RATE),
                "-c",
                "1",
                "-t",
                "raw",
                "-q",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
        try:
            assert proc.stdout is not None
            while not self._stop_listening.is_set():
                raw = proc.stdout.read(CHUNK_SIZE * 2)
                if not raw:
                    break
                yield raw
        finally:
            try:
                proc.terminate()
                proc.wait(timeout=1)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
            try:
                if proc.stdout is not None:
                    proc.stdout.close()
            except Exception:
                pass

    # --- API pública ---------------------------------------------------

    def listen(
        self,
        on_partial=None,
        on_speech_end=None,
        silence_seconds: float | None = None,
        timeout_seconds: float | None = None,
    ) -> str:
        if self._shutdown.is_set():
            return ""
        self._ensure_loaded()
        if self._shutdown.is_set():
            return ""
        with self._listen_lock:
            self._active_listen_thread = threading.current_thread()
        self._stop_listening.clear()
        try:
            return self._listen_impl(
                on_partial=on_partial,
                on_speech_end=on_speech_end,
                silence_seconds=silence_seconds,
                timeout_seconds=timeout_seconds,
            )
        finally:
            with self._listen_lock:
                if self._active_listen_thread is threading.current_thread():
                    self._active_listen_thread = None

    def _listen_impl(
        self,
        on_partial=None,
        on_speech_end=None,
        silence_seconds: float | None = None,
        timeout_seconds: float | None = None,
    ) -> str:
        silencio = self._silence if silence_seconds is None else silence_seconds
        tiempo_max = self._timeout if timeout_seconds is None else timeout_seconds

        reconocedor = (
            KaldiRecognizer(self.vosk, SAMPLE_RATE)
            if self.vosk is not None
            else None
        )

        fragmentos: list[np.ndarray] = []
        calibracion: list[float] = []
        calibrando = True
        ha_hablado = False
        ultimo_voz = time.time()
        inicio = time.time()
        umbral = UMBRAL_RMS_MIN
        bytes_por_chunk = CHUNK_SIZE * 2
        voz_seguida = 0
        ultimo_parcial = ""
        t_parcial = 0.0

        for raw in self._capture_chunks():
            if self._stop_listening.is_set():
                break
            if time.time() - inicio > tiempo_max:
                break
            if not raw or len(raw) < bytes_por_chunk:
                break

            chunk = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
            rms = float(np.sqrt(np.mean(chunk**2)))

            # Nunca descartar audio: los primeros 0.25 s importan para "hola".
            fragmentos.append(chunk)

            if reconocedor is not None:
                reconocedor.AcceptWaveform(raw)
                ahora = time.time()
                if on_partial is not None and ahora - t_parcial > 0.25:
                    t_parcial = ahora
                    try:
                        parcial = json.loads(
                            reconocedor.PartialResult()
                        ).get("partial", "").strip()
                    except Exception:
                        parcial = ""
                    if parcial and parcial != ultimo_parcial:
                        ultimo_parcial = parcial
                        try:
                            on_partial(parcial)
                        except Exception:
                            pass

            if calibrando:
                calibracion.append(rms)
                if time.time() - inicio >= DESCARTE_INICIAL_SEG:
                    ruido = float(np.percentile(calibracion, 10))
                    umbral = max(
                        UMBRAL_RMS_MIN,
                        min(UMBRAL_RMS_MAX, ruido * FACTOR_UMBRAL),
                    )
                    calibrando = False
                    _log(
                        f"Calibrado: ruido={ruido:.4f}, umbral={umbral:.4f} "
                        f"({len(calibracion)} muestras)"
                    )

            if len(fragmentos) > 1:
                umbral_actual = UMBRAL_RMS_MIN if calibrando else umbral
                if rms > umbral_actual:
                    voz_seguida += 1
                    if voz_seguida >= 2:
                        ha_hablado = True
                    ultimo_voz = time.time()
                else:
                    voz_seguida = 0

            if ha_hablado and (time.time() - ultimo_voz > silencio):
                _log(
                    f"Parada temprana: "
                    f"{len(fragmentos) * CHUNK_SIZE / SAMPLE_RATE:.2f}s"
                )
                break
            if not ha_hablado and (time.time() - inicio > self._initial_silence):
                _log("Sin voz inicial; abortando.")
                break

        if self._stop_listening.is_set():
            _log("Escucha cancelada.")
            return ""

        texto_vosk = ""
        if reconocedor is not None:
            try:
                texto_vosk = json.loads(
                    reconocedor.FinalResult()
                ).get("text", "").strip()
            except Exception:
                texto_vosk = ""

        if not ha_hablado or not fragmentos:
            _log("No se detectó voz.")
            return ""

        audio = np.concatenate(fragmentos).flatten().astype(np.float32)
        _log(f"Audio capturado: {len(audio) / SAMPLE_RATE:.2f}s")
        voz, duracion = _recortar_voz(audio, umbral, silencio)
        _log(f"Voz recortada: {duracion:.2f}s | Vosk: {texto_vosk!r}")

        if on_speech_end is not None:
            try:
                on_speech_end()
            except Exception:
                pass

        return self._resolver(texto_vosk, voz, duracion)

    def _resolver(self, texto_vosk: str, voz: np.ndarray, duracion: float) -> str:
        corto = duracion < CORTE_CORTO_SEG
        usar_vosk = corto and len(texto_vosk.split()) <= 2
        texto = texto_vosk

        if self.sherpa is not None and (not usar_vosk or not texto_vosk):
            if len(voz) > 0:
                t0 = time.time()
                try:
                    with self._sherpa_lock:
                        stream = self.sherpa.create_stream()
                        stream.accept_waveform(SAMPLE_RATE, voz)
                        self.sherpa.decode_stream(stream)
                        texto_es = stream.result.text.strip()
                    _log(f"NeMo ES: {texto_es!r} ({time.time() - t0:.2f}s)")
                    if texto_es:
                        texto = texto_es
                except Exception as exc:
                    _log(f"NeMo ES falló: {type(exc).__name__}: {exc}")

        return self._limpiar(texto, corto=corto)

    def _limpiar(self, texto: str, corto: bool) -> str:
        t = " ".join(texto.split())
        t = t.replace("[unk]", "").strip()
        t = _REPETIDO.sub(r"\1", t)
        if corto:
            clave = t.lower().strip(" ,.;:¿?¡!")
            t = _CORRECCIONES_CORTAS.get(clave, t)
        for variante in self._name_variants:
            if not variante:
                continue
            t = re.sub(
                r"\b" + re.escape(variante) + r"\b",
                self._assistant_name,
                t,
                flags=re.IGNORECASE,
            )
        return t.strip(" ,.;:")


def _elegir_encoder(ruta: Path) -> Path:
    for nombre in ("encoder.int8.onnx", "encoder.fp16.onnx", "encoder.onnx"):
        path = ruta / nombre
        if path.exists():
            return path
    raise RuntimeError(f"No hay encoder ONNX en {ruta}")


def _recortar_voz(
    audio: np.ndarray,
    umbral: float,
    silencio_max: float,
) -> tuple[np.ndarray, float]:
    """Recorta la voz conservando pre-roll y padding."""
    rms_chunks: list[float] = []
    for i in range(0, len(audio), CHUNK_SIZE):
        chunk = audio[i : i + CHUNK_SIZE]
        if len(chunk) < CHUNK_SIZE // 2:
            break
        rms_chunks.append(float(np.sqrt(np.mean(chunk**2))))
    if not rms_chunks:
        return np.zeros(0, dtype=np.float32), 0.0

    umbral = max(UMBRAL_RMS_MIN, min(umbral, UMBRAL_RMS_MAX))

    def primer_voz(u: float) -> int | None:
        for i in range(1, len(rms_chunks) - 1):
            if rms_chunks[i] > u and rms_chunks[i + 1] > u:
                return i
        return None

    primer = primer_voz(umbral)
    if primer is None:
        u2 = max(
            UMBRAL_RMS_MIN,
            min(
                UMBRAL_RMS_MAX,
                float(np.percentile(rms_chunks, 10)) * FACTOR_UMBRAL,
            ),
        )
        primer = primer_voz(u2)
        if primer is None:
            return np.zeros(0, dtype=np.float32), 0.0
        umbral = u2

    ultimo = primer
    hueco = 0
    for i in range(primer + 1, len(rms_chunks)):
        if rms_chunks[i] > umbral:
            ultimo = i
            hueco = 0
        else:
            hueco += 1
            if hueco * CHUNK_SIZE / SAMPLE_RATE > silencio_max:
                break

    inicio_i = max(0, (primer - 2) * CHUNK_SIZE)
    fin_i = min(len(audio), (ultimo + 2) * CHUNK_SIZE)
    voz = audio[inicio_i:fin_i]
    duracion = len(voz) / SAMPLE_RATE
    if len(voz) < SAMPLE_RATE * 0.12:
        return np.zeros(0, dtype=np.float32), 0.0

    pad = int(SAMPLE_RATE * PAD_SEG)
    voz_pad = np.concatenate(
        [
            np.zeros(pad, dtype=np.float32),
            voz,
            np.zeros(pad, dtype=np.float32),
        ]
    )
    return voz_pad, duracion


if __name__ == "__main__":
    stt = LocalSTT()
    print("Habla ahora...")
    t0 = time.time()
    print(f"Transcripción: {stt.listen()!r}")
    print(f"Tiempo total: {time.time() - t0:.2f}s")
