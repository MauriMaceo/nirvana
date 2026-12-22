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
import sys
import threading
import time
from pathlib import Path

import numpy as np

from ...adapters.state import pause_store
from ...config import stt_model_paths
from ...core.pause import PauseCalibrator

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
    _env("NIRVANA_STT_SILENCIO", default="0.8")
)
SILENCIO_PAUSA_SEG = float(
    _env("NIRVANA_STT_PAUSA", default="1.5")
)
SILENCIO_INICIAL_SEG = float(
    _env("NIRVANA_STT_SILENCIO_INICIAL", default="4.0")
)
TIEMPO_MAX_SEG = float(
    _env("NIRVANA_STT_TIEMPO_MAX", default="10.0")
)
DESCARTE_INICIAL_SEG = float(
    _env("NIRVANA_STT_CALIBRACION", default="0.15")
)
UMBRAL_RMS_MIN = 0.02
UMBRAL_RMS_MAX = 0.20
FACTOR_UMBRAL = 2.5
CORTE_CORTO_SEG = float(
    _env("NIRVANA_STT_CORTO", default="1.2")
)
VOSK_MAX_SEG = float(
    _env("NIRVANA_STT_VOSK_MAX", default="2.0")
)
PAD_SEG = float(_env("NIRVANA_STT_PAD", default="0.30"))
#//Sonda y filtro de muestras para la autocalibracion de la pausa//
PROBE_MIN_EXTRA_SEG = float(
    _env("NIRVANA_STT_PROBE_MIN_EXTRA", default="0.05")
)
PAUSA_MUESTRA_MIN = float(_env("NIRVANA_STT_PAUSA_MIN", default="0.5"))
PAUSA_MUESTRA_MAX = float(_env("NIRVANA_STT_PAUSA_MAX", default="3.0"))
PERSIST_EVERY_DEFAULT = 5
DEBUG = _env("DEBUG_STT", default="0") == "1"


def _default_backend() -> str:
    #//Override por entorno; en Windows Vosk por defecto (D14)//
    override = _env("NIRVANA_STT_BACKEND")
    if override:
        return override.lower()
    return "vosk" if sys.platform.startswith("win") else "hibrido"

# Si el usuario se queda a medias (conectores, muletillas o texto aún
# escaso), se le da una pausa más larga antes de cerrar el turno. Así puede
# pensar sin perder latencia cuando la frase ya está completa.
_PALABRAS_CONTINUACION = frozenset(
    {
        "y", "e", "o", "u", "pero", "porque", "que", "de", "del", "a", "al",
        "en", "con", "sin", "para", "por", "como", "cómo", "cuando",
        "cuándo", "donde", "dónde", "si", "aunque", "mientras", "sobre",
        "entre", "hasta", "desde", "el", "la", "los", "las", "un", "una",
        "unos", "unas", "mi", "tu", "su", "mis", "tus", "sus", "es", "son",
        "está", "están", "este", "esta", "esto", "estos", "estas", "me",
        "te", "se", "nos", "le", "les", "lo", "más", "muy", "tan",
        "también", "tampoco", "ni", "sino", "entonces", "además", "quiero",
        "quisiera", "puedes", "podrías", "ayúdame", "dime", "explica",
        "explícame", "cuéntame", "necesito", "tengo", "hay", "eh", "em",
        "mmm", "este", "bueno", "pues", "digamos", "verdad", "o sea",
    }
)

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


def _normalizar_texto(texto: str) -> str:
    """Minúsculas y sin puntuación, para comparar palabras clave."""
    limpio = re.sub(r"[^\wáéíóúüñ ]+", " ", (texto or "").lower())
    return " ".join(limpio.split())


def _frase_incompleta(texto: str) -> bool:
    """True si la última palabra es un conector: probable pausa al pensar."""
    palabras = _normalizar_texto(texto).split()
    return bool(palabras) and palabras[-1] in _PALABRAS_CONTINUACION


def _unir_texto(segmentos: list[str], parcial: str = "") -> str:
    """Une los segmentos ya finalizados de Vosk con el parcial actual."""
    partes = [s.strip() for s in segmentos if s and s.strip()]
    if parcial and parcial.strip():
        partes.append(parcial.strip())
    return " ".join(partes).strip()


def _espera_turno(
    texto: str,
    *,
    habla_seg: float,
    silencio_base: float,
    silencio_pausa: float,
    desde_ultimo_cambio: float | None,
) -> float:
    """Silencio que hay que exigir antes de cerrar el turno.

    La idea es no cortar una idea a medias: si el texto termina en un
    conector, es muy corto para el audio capturado, aún no hay texto o el
    reconocedor sigue cambiando, se concede la pausa larga. Si la frase
    parece completa, se responde con la pausa base para no perder fluidez.
    """
    espera = silencio_base
    palabras = _normalizar_texto(texto).split()

    if _frase_incompleta(texto):
        espera = max(espera, silencio_pausa)

    # El usuario habló pero el reconocedor aún no devolvió nada, o devolvió
    # una sola palabra tras más de un segundo: probablemente sigue hablando.
    if not palabras:
        espera = max(espera, silencio_pausa)
    elif habla_seg >= 1.0 and len(palabras) <= 1:
        espera = max(espera, silencio_pausa)

    # El parcial cambió hace muy poco: el reconocedor va por detrás del
    # audio y conviene darle margen.
    if texto and desde_ultimo_cambio is not None and desde_ultimo_cambio < 0.45:
        espera = max(espera, min(silencio_pausa, silencio_base + 0.5))

    return espera


def _texto_sospechoso(texto: str, duracion: float) -> bool:
    """True si el texto de Vosk parece demasiado pobre para el audio.

    En ese caso conviene pagar el coste de NeMo para no entender mal.
    """
    if "[unk]" in (texto or "").lower():
        return True
    palabras = _normalizar_texto(texto).split()
    if not palabras:
        return True
    if duracion >= 1.0 and len(palabras) <= 1:
        return True
    if duracion >= 1.2 and len(palabras) <= 2:
        return True
    if duracion >= 1.6 and len(palabras) / duracion < 0.9:
        return True
    return False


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
        pause_seconds: float = SILENCIO_PAUSA_SEG,
        initial_silence_seconds: float = SILENCIO_INICIAL_SEG,
        timeout_seconds: float = TIEMPO_MAX_SEG,
        vosk_max_seconds: float = VOSK_MAX_SEG,
        state_path: Path | str | None = None,
        pause_calibrator: PauseCalibrator | None = None,
        persist_every: int = PERSIST_EVERY_DEFAULT,
    ) -> None:
        default_vosk, default_nemo = stt_model_paths()
        self._vosk_dir = Path(vosk_model) if vosk_model else default_vosk
        self._nemo_dir = Path(nemo_model) if nemo_model else default_nemo
        self._backend = (backend or _default_backend()).strip().lower()
        self._silence = silence_seconds
        self._pause_silence = pause_seconds
        self._initial_silence = initial_silence_seconds
        self._timeout = timeout_seconds
        self._vosk_max = vosk_max_seconds
        self._pause_store_path = Path(state_path) if state_path else None
        self._pause_override = bool(_env("NIRVANA_STT_PAUSA"))
        if self._pause_override:
            #//Override manual: la pausa fija manda sobre el calibrado//
            self._pause_silence = float(
                _env("NIRVANA_STT_PAUSA", default=str(pause_seconds))
            )
        self._persist_every = max(1, int(persist_every))
        self._pending_samples = 0
        if pause_calibrator is None:
            #//Sin archivo o corrupto: calibrador nuevo con valor inicial//
            calibrador = PauseCalibrator(
                language="es", initial=self._pause_silence
            )
            muestras = pause_store.load_pause_samples(
                path=self._pause_store_path
            )
            if muestras:
                calibrador.extend(muestras)
            pause_calibrator = calibrador
        self._calibrator = pause_calibrator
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
        self._wake_stop = threading.Event()
        self._wake_lock = threading.Lock()
        self._wake_thread: threading.Thread | None = None
        self._wake_on = None
        self._wake_targets: set[str] = set()

    # --- nombre --------------------------------------------------------

    @staticmethod
    def _build_name_variants(name: str) -> set[str]:
        base = (name or "").strip().lower()
        variants = {base} if base else set()
        if base == "nirvana":
            variants |= {"nirbana", "mirvana", "nirvanna", "nibana", "nirvaba"}
        return variants

    def set_name(self, name: str) -> None:
        self._assistant_name = name
        self._name_variants = self._build_name_variants(name)

    # --- calibracion de la pausa --------------------------------------

    def doubt_seconds(self) -> float:
        #//Valor calibrado expuesto para la UI de Ajustes (solo lectura)//
        return self._doubt_seconds()

    def _doubt_seconds(self) -> float:
        #//Override manual gana; sin el, manda el calibrador puro//
        if self._pause_override:
            return self._pause_silence
        return self._calibrator.doubt_seconds()

    def register_pause(self, seconds: float) -> float:
        #//Muestra de pausa reanudada: filtra anomalias y persiste por lote//
        try:
            valor = float(seconds)
        except (TypeError, ValueError):
            return self._doubt_seconds()
        if not (PAUSA_MUESTRA_MIN <= valor <= PAUSA_MUESTRA_MAX):
            return self._doubt_seconds()
        self._calibrator.add_sample(valor)
        self._pending_samples += 1
        if self._pending_samples >= self._persist_every:
            self._persist_samples()
        return self._doubt_seconds()

    def _persist_samples(self) -> None:
        #//Best-effort: la escritura no debe romper la sesion de voz//
        try:
            pause_store.save_pause_samples(
                list(self._calibrator.samples),
                path=self._pause_store_path,
            )
            self._pending_samples = 0
        except OSError:
            _log("No se pudo guardar stt_pause.json")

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
            if self._backend in ("hibrido", "auto", "es"):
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

    # --- conversación automática --------------------------------------

    @property
    def wake_supported(self) -> bool:
        """La detección por nombre necesita el modelo Vosk cargado."""
        return self.vosk is not None

    @property
    def wake_running(self) -> bool:
        with self._wake_lock:
            return (
                self._wake_thread is not None
                and self._wake_thread.is_alive()
            )

    def _build_wake_targets(self, words: list[str] | tuple[str, ...]) -> set[str]:
        targets: set[str] = set()
        nombre = _normalizar_texto(self._assistant_name)
        for word in words:
            norm = _normalizar_texto(word)
            if not norm:
                continue
            targets.add(norm)
            if norm == nombre:
                targets |= self._name_variants
        return targets

    def start_wake_listener(self, on_wake, words) -> bool:
        """Escucha en segundo plano hasta oír el nombre del asistente.

        Usa Vosk sin gramática restringida: forzar la gramática hacía que
        cualquier frase se transcribiera como la palabra clave. Solo se
        aceptan segmentos cortos (1–3 palabras) para reducir falsos
        positivos. Devuelve False si Vosk no está disponible.
        """
        if self._shutdown.is_set():
            return False
        try:
            self._ensure_loaded()
        except Exception as exc:
            _log(f"Wake word no disponible: {type(exc).__name__}: {exc}")
            return False
        if self.vosk is None:
            return False

        with self._wake_lock:
            if self._wake_thread is not None and self._wake_thread.is_alive():
                return True
            self._wake_stop.clear()
            self._wake_on = on_wake
            self._wake_targets = self._build_wake_targets(list(words or []))
            if not self._wake_targets:
                return False
            self._wake_thread = threading.Thread(
                target=self._wake_loop,
                name="nirvana-wake",
                daemon=True,
            )
            self._wake_thread.start()
        _log("Escucha automática activada")
        return True

    def stop_wake_listener(self, wait: bool = True) -> None:
        with self._wake_lock:
            thread = self._wake_thread
        self._wake_stop.set()
        if (
            wait
            and thread is not None
            and thread is not threading.current_thread()
        ):
            thread.join(timeout=3.0)
        with self._wake_lock:
            if self._wake_thread is thread and (
                thread is None or not thread.is_alive()
            ):
                self._wake_thread = None

    def _wake_match(self, texto: str) -> bool:
        norm = _normalizar_texto(texto)
        tokens = norm.split()
        if not tokens or len(tokens) > 3:
            return False
        for i in range(len(tokens)):
            for j in range(i + 1, min(i + 3, len(tokens)) + 1):
                if " ".join(tokens[i:j]) in self._wake_targets:
                    return True
        return False

    def _wake_loop(self) -> None:
        try:
            reconocedor = KaldiRecognizer(self.vosk, SAMPLE_RATE)
        except Exception as exc:
            _log(f"No se pudo crear el reconocedor de activación: {exc}")
            return

        chunks = self._capture_chunks(self._wake_stop)
        try:
            for raw in chunks:
                if self._wake_stop.is_set():
                    return
                if not raw or len(raw) < CHUNK_SIZE * 2:
                    continue
                if reconocedor.AcceptWaveform(raw):
                    texto = ""
                    try:
                        texto = json.loads(reconocedor.Result()).get("text", "")
                    except Exception:
                        texto = ""
                    if self._wake_match(texto):
                        self._trigger_wake()
                        return
                else:
                    try:
                        parcial = json.loads(
                            reconocedor.PartialResult()
                        ).get("partial", "")
                    except Exception:
                        parcial = ""
                    if self._wake_match(parcial):
                        self._trigger_wake()
                        return
        except Exception as exc:
            _log(f"Falló la escucha automática: {type(exc).__name__}: {exc}")
        finally:
            try:
                chunks.close()
            except Exception:
                pass
            _log("Escucha automática detenida")

    def _trigger_wake(self) -> None:
        callback = self._wake_on
        if callback is None:
            return
        try:
            callback()
        except Exception as exc:
            _log(f"Error al activar por nombre: {type(exc).__name__}: {exc}")

    def shutdown(self) -> None:
        #//Persistencia final: el cierre guarda el resto de las muestras//
        try:
            self._persist_samples()
        except Exception:
            pass
        self._shutdown.set()
        self._stop_listening.set()
        self._wake_stop.set()
        with self._wake_lock:
            wake_thread = self._wake_thread
        if wake_thread is not None and wake_thread is not threading.current_thread():
            wake_thread.join(timeout=3.0)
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

    def _capture_chunks(self, stop_event: threading.Event | None = None):
        """Genera bloques de audio int16 de ``CHUNK_SIZE`` muestras."""
        stop = stop_event or self._stop_listening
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
                device = _env("NIRVANA_INPUT_DEVICE")
                if device:
                    kwargs["device"] = device
                with sd.RawInputStream(**kwargs):
                    while not stop.is_set():
                        try:
                            yield audio_queue.get(timeout=0.1)
                        except queue.Empty:
                            continue
                return
            except Exception as exc:
                _log(f"sounddevice no disponible ({exc}); usando arecord.")

        yield from self._capture_arecord(stop)

    def _capture_arecord(self, stop: threading.Event):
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
            while not stop.is_set():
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
        inicio = time.monotonic()
        ultimo_voz = inicio
        habla_inicio: float | None = None
        pausa_desde: float | None = None
        umbral = UMBRAL_RMS_MIN
        bytes_por_chunk = CHUNK_SIZE * 2
        voz_seguida = 0
        ultimo_parcial = ""
        ultimo_parcial_visible = ""
        ultimo_cambio_parcial: float | None = None
        t_parcial = 0.0
        # Vosk puede cerrar un segmento a mitad de frase (una pausa natural).
        # Guardamos todos los segmentos para no perder lo ya reconocido.
        segmentos_vosk: list[str] = []

        for raw in self._capture_chunks():
            if self._stop_listening.is_set():
                break
            ahora = time.monotonic()
            if ahora - inicio > tiempo_max:
                break
            if not raw or len(raw) < bytes_por_chunk:
                break

            chunk = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
            rms = float(np.sqrt(np.mean(chunk**2)))

            # Nunca descartar audio: los primeros 0.25 s importan para "hola".
            fragmentos.append(chunk)

            if reconocedor is not None:
                try:
                    terminado = bool(reconocedor.AcceptWaveform(raw))
                except Exception:
                    terminado = False
                if terminado:
                    try:
                        segmento = json.loads(
                            reconocedor.Result()
                        ).get("text", "").strip()
                    except Exception:
                        segmento = ""
                    if segmento:
                        segmentos_vosk.append(segmento)
                    ultimo_parcial = ""
                    ultimo_cambio_parcial = ahora
                elif ahora - t_parcial > 0.2:
                    t_parcial = ahora
                    try:
                        parcial = json.loads(
                            reconocedor.PartialResult()
                        ).get("partial", "").strip()
                    except Exception:
                        parcial = ""
                    if parcial != ultimo_parcial:
                        ultimo_parcial = parcial
                        ultimo_cambio_parcial = ahora

                texto_visible = _unir_texto(segmentos_vosk, ultimo_parcial)
                if texto_visible and texto_visible != ultimo_parcial_visible:
                    ultimo_parcial_visible = texto_visible
                    if on_partial is not None:
                        try:
                            on_partial(texto_visible)
                        except Exception:
                            pass

            if calibrando:
                calibracion.append(rms)
                if ahora - inicio >= DESCARTE_INICIAL_SEG:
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
                        if not ha_hablado:
                            ha_hablado = True
                            # Aproximación: la voz empezó dos bloques atrás.
                            habla_inicio = ahora - 0.25
                        if pausa_desde is not None:
                            #//Reanudacion tras silencio: muestra valida//
                            duracion = ahora - pausa_desde
                            pausa_desde = None
                            if duracion >= silencio + PROBE_MIN_EXTRA_SEG:
                                self.register_pause(duracion)
                    ultimo_voz = ahora
                else:
                    voz_seguida = 0

            if ha_hablado:
                desde_voz = ahora - ultimo_voz
                if desde_voz > silencio:
                    if pausa_desde is None:
                        #//Arranca la sonda: posible pausa de duda del usuario//
                        pausa_desde = ultimo_voz
                    texto_actual = _unir_texto(segmentos_vosk, ultimo_parcial)
                    habla_seg = max(
                        0.0, ultimo_voz - (habla_inicio or ultimo_voz)
                    )
                    espera = _espera_turno(
                        texto_actual,
                        habla_seg=habla_seg,
                        silencio_base=silencio,
                        silencio_pausa=max(silencio, self._doubt_seconds()),
                        desde_ultimo_cambio=(
                            None
                            if ultimo_cambio_parcial is None
                            else ahora - ultimo_cambio_parcial
                        ),
                    )
                    if desde_voz > espera:
                        _log(
                            f"Parada: {desde_voz:.2f}s de silencio "
                            f"(espera {espera:.2f}s) | "
                            f"{len(fragmentos) * CHUNK_SIZE / SAMPLE_RATE:.2f}s"
                        )
                        break
            elif ahora - inicio > self._initial_silence:
                _log("Sin voz inicial; abortando.")
                break

        if self._stop_listening.is_set():
            _log("Escucha cancelada.")
            return ""

        if reconocedor is not None:
            try:
                final = json.loads(
                    reconocedor.FinalResult()
                ).get("text", "").strip()
            except Exception:
                final = ""
            if final:
                # Evitar duplicar el último segmento si Vosk repite el
                # resultado final tras haberlo entregado con Result().
                if not segmentos_vosk or final != segmentos_vosk[-1]:
                    segmentos_vosk.append(final)

        texto_vosk = _unir_texto(segmentos_vosk)

        if not ha_hablado or not fragmentos:
            _log("No se detectó voz.")
            return ""

        audio = np.concatenate(fragmentos).flatten().astype(np.float32)
        _log(f"Audio capturado: {len(audio) / SAMPLE_RATE:.2f}s")
        voz, duracion = _recortar_voz(audio, umbral, silencio)
        _log(
            f"Voz recortada: {duracion:.2f}s | "
            f"segmentos={len(segmentos_vosk)} | Vosk: {texto_vosk!r}"
        )

        if on_speech_end is not None:
            try:
                on_speech_end()
            except Exception:
                pass

        return self._resolver(texto_vosk, voz, duracion)

    def _resolver(self, texto_vosk: str, voz: np.ndarray, duracion: float) -> str:
        corto = duracion < CORTE_CORTO_SEG
        # Para turnos cortos/medios se confía en Vosk y se evita el coste de
        # NeMo (cientos de ms). NeMo se usa para frases largas, cuando Vosk
        # no devolvió texto o cuando su texto parece demasiado pobre para el
        # audio capturado (posible mala transcripción).
        sospechoso = _texto_sospechoso(texto_vosk, duracion)
        usar_vosk = (
            bool(texto_vosk)
            and duracion < self._vosk_max
            and not sospechoso
        )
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
    """Recorta el silencio de los extremos, conservando pausas internas.

    Antes se cortaba en el primer hueco mayor que ``silencio_max``. Eso
    truncaba la frase cuando el usuario hacía una pausa natural a mitad y
    empeoraba la transcripción. Ahora se busca el primer y el último bloque
    con voz y se conserva todo lo que hay entre ellos.
    """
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
        for i in range(len(rms_chunks)):
            if rms_chunks[i] > u:
                return i
        return None

    def ultimo_voz(u: float) -> int | None:
        # Incluir el último bloque con voz aunque sea corto (una fricativa
        # final puede durar menos de dos bloques y antes se perdía).
        for i in range(len(rms_chunks) - 1, -1, -1):
            if rms_chunks[i] > u:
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

    ultimo = ultimo_voz(umbral)
    if ultimo is None or ultimo < primer:
        ultimo = primer

    # Conservar un pequeño pre-roll y la cola justa para que el modelo no
    # pierda la primera ni la última sílaba.
    inicio_i = max(0, (primer - 2) * CHUNK_SIZE)
    cola = int(SAMPLE_RATE * min(max(silencio_max, 0.15), 0.45))
    fin_i = min(len(audio), (ultimo + 1) * CHUNK_SIZE + cola)
    voz = audio[inicio_i:fin_i]
    duracion = (ultimo + 1 - primer) * CHUNK_SIZE / SAMPLE_RATE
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
