"""STT híbrido para español, optimizado para conversación.

Dos motores con fortalezas complementarias (medido en este equipo):

- **Vosk small-es**: reconoce muy bien palabras y turnos cortos ("hola",
  "no", "sí", "vale") y trabaja en streaming: mientras hablas ya está
  transcribiendo, así que al callar el resultado es inmediato.
- **NeMo FastConformer ES (sherpa-onnx)**: casi sin errores en frases
  largas ("la derivada de x al cuadrado es dos x"), pero falla en palabras
  aisladas muy cortas.

Por eso: audio corto → Vosk; audio largo → NeMo ES. Si falta uno de los
dos, se usa el otro. Todo se carga una sola vez (`obtener()`), y la UI
puede precargarlo en segundo plano (`precargar()`).
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import threading
import time
from pathlib import Path

import numpy as np

try:  # Vosk es el motor principal para turnos cortos.
    from vosk import KaldiRecognizer, Model, SetLogLevel
except Exception:  # pragma: no cover - entorno sin Vosk
    KaldiRecognizer = Model = None  # type: ignore[assignment]
    SetLogLevel = None  # type: ignore[assignment]

try:  # sherpa-onnx es el motor para frases largas.
    import sherpa_onnx
except Exception:  # pragma: no cover - entorno sin sherpa-onnx
    sherpa_onnx = None  # type: ignore[assignment]


_PROJECT_ROOT = Path(__file__).resolve().parents[3]
_MODEL_DIR = Path(
    os.getenv(
        "MADISON_STT_MODEL",
        _PROJECT_ROOT
        / "models"
        / "sherpa-onnx-nemo-fast-conformer-transducer-es-1424-int8",
    )
)
_VOSK_DIR = Path(
    os.getenv(
        "MADISON_VOSK_MODEL",
        _PROJECT_ROOT / "models" / "vosk-model-small-es-0.42",
    )
)

SAMPLE_RATE = 16000
CHUNK_SIZE = 2000            # 0.125 s
# 0.5 s se siente conversacional sin cortar frases normales.
# Ajustable: MADISON_STT_SILENCIO=0.6 (más tolerante) o 0.4 (más rápido).
SILENCIO_MAX_SEG = float(os.getenv("MADISON_STT_SILENCIO", "0.5"))
# Si no se detecta voz en este tiempo, abortar (no esperar 10 s).
SILENCIO_INICIAL_SEG = float(os.getenv("MADISON_STT_SILENCIO_INICIAL", "3.0"))
TIEMPO_MAX_SEG = 10.0
# Solo hace falta calibrar el ruido de fondo al inicio.
DESCARTE_INICIAL_SEG = float(os.getenv("MADISON_STT_CALIBRACION", "0.15"))
UMBRAL_RMS_MIN = 0.02
UMBRAL_RMS_MAX = 0.20        # techo: nunca más alto que esto
FACTOR_UMBRAL = 2.5

# Por debajo de esta duración manda Vosk (palabras y turnos cortos).
CORTE_CORTO_SEG = float(os.getenv("MADISON_STT_CORTO", "1.2"))
# Silencio sintético a cada lado para el modelo de frases.
PAD_SEG = float(os.getenv("MADISON_STT_PAD", "0.30"))
# "hibrido" (recomendado), "vosk", "es" o "parakeet".
_BACKEND = os.getenv("MADISON_STT_BACKEND", "hibrido").strip().lower()

_DEBUG = os.getenv("DEBUG_STT", "0") == "1"

_REPETIDO = re.compile(r"\b(\w+)(?:\s+\1\b){2,}", re.IGNORECASE)

# Correcciones solo para turnos cortos. Son confusiones típicas de modelos
# anglófonos (Parakeet) o de audio de menos de un segundo.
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
    "mason": "Madison",
    "marisol": "Madison",
    "marison": "Madison",
    "may son": "Madison",
}


def _log(*args):
    if _DEBUG:
        print("[stt]", *args)


def _elegir_encoder(ruta: Path) -> Path:
    """Prefiere int8: carga 3x más rápido y decodifica algo más rápido."""
    for nombre in ("encoder.int8.onnx", "encoder.fp16.onnx", "encoder.onnx"):
        p = ruta / nombre
        if p.exists():
            return p
    raise RuntimeError(f"No hay encoder ONNX en {ruta}")


def _cargar_vosk() -> "Model":
    if Model is None:
        raise RuntimeError("Vosk no está instalado (pip install vosk).")
    if not _VOSK_DIR.exists():
        raise RuntimeError(f"Modelo Vosk no encontrado en {_VOSK_DIR}.")
    # Vosk escribe logs de carga en stderr; silenciarlos.
    if SetLogLevel is not None:
        SetLogLevel(-1)
    t0 = time.time()
    modelo = Model(str(_VOSK_DIR))
    _log(f"Vosk cargado en {time.time()-t0:.2f}s")
    return modelo


def _cargar_sherpa(ruta: Path):
    if sherpa_onnx is None:
        raise RuntimeError("sherpa-onnx no está instalado.")
    if not ruta.exists():
        raise RuntimeError(f"Modelo sherpa-onnx no encontrado en {ruta}.")
    t0 = time.time()
    rec = sherpa_onnx.OfflineRecognizer.from_transducer(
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
    _log(f"NeMo ES cargado en {time.time()-t0:.2f}s")
    return rec


def _limpiar(texto: str, corto: bool) -> str:
    """Normaliza la salida sin destruir información útil."""
    t = " ".join(texto.split())
    t = t.replace("[unk]", "").strip()
    # Vosk a veces repite una palabra cuando duda: "sí sí sí".
    t = _REPETIDO.sub(r"\1", t)
    if corto:
        t = _CORRECCIONES_CORTAS.get(t.lower().strip(" ,.;:¿?¡!"), t)
    t = re.sub(r"\bmadison\b", "Madison", t, flags=re.IGNORECASE)
    return t.strip(" ,.;:")


def _recortar_voz(
    audio: np.ndarray,
    umbral: float,
    silencio_max: float,
) -> tuple[np.ndarray, float]:
    """Devuelve (audio recortado con padding, duración real de voz).

    Conserva dos chunks antes del primer sonido y dos después del último,
    para no cortar el ataque ni la cola de la palabra.
    """
    rms_chunks: list[float] = []
    for i in range(0, len(audio), CHUNK_SIZE):
        c = audio[i:i + CHUNK_SIZE]
        if len(c) < CHUNK_SIZE // 2:
            break
        rms_chunks.append(float(np.sqrt(np.mean(c ** 2))))
    if not rms_chunks:
        return np.zeros(0, dtype=np.float32), 0.0

    umbral = max(UMBRAL_RMS_MIN, min(umbral, UMBRAL_RMS_MAX))

    def primer_voz(u: float) -> int | None:
        # Exigir dos chunks seguidos evita confundir un click con voz.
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

    # Último chunk con voz, parando tras el silencio de fin de turno.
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
    voz_pad = np.concatenate([
        np.zeros(pad, dtype=np.float32),
        voz,
        np.zeros(pad, dtype=np.float32),
    ])
    return voz_pad, duracion


class STT:
    def __init__(self, modelo_dir: Path | None = None) -> None:
        self.vosk: "Model | None" = None
        self.sherpa = None
        self._sherpa_lock = threading.Lock()
        errores: list[str] = []

        if _BACKEND in ("hibrido", "auto", "vosk"):
            try:
                self.vosk = _cargar_vosk()
            except Exception as e:
                errores.append(f"Vosk: {e}")

        if _BACKEND in ("hibrido", "auto", "es", "parakeet"):
            ruta = Path(modelo_dir) if modelo_dir else _MODEL_DIR
            try:
                self.sherpa = _cargar_sherpa(ruta)
            except Exception as e:
                errores.append(f"sherpa: {e}")

        if self.vosk is None and self.sherpa is None:
            detalle = " | ".join(errores) or "sin motores disponibles"
            raise RuntimeError(
                "No hay ningún motor STT disponible. "
                f"Instala Vosk y su modelo español, o sherpa-onnx. ({detalle})"
            )

        motores = []
        if self.vosk is not None:
            motores.append("Vosk corto")
        if self.sherpa is not None:
            motores.append("NeMo ES largo")
        _log("Motores STT: " + " + ".join(motores))

    # --- captura -------------------------------------------------------

    def escuchar(
        self,
        on_parcial=None,
        on_fin_voz=None,
        silencio_max: float = SILENCIO_MAX_SEG,
        tiempo_max: float = TIEMPO_MAX_SEG,
    ) -> str:
        proc = subprocess.Popen(
            ["arecord", "-f", "S16_LE", "-r", str(SAMPLE_RATE), "-c", "1",
             "-t", "raw", "-q"],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )

        recognizer = (
            KaldiRecognizer(self.vosk, SAMPLE_RATE)
            if self.vosk is not None else None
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

        try:
            while True:
                if time.time() - inicio > tiempo_max:
                    break

                raw = proc.stdout.read(bytes_por_chunk)
                if not raw or len(raw) < bytes_por_chunk:
                    break

                chunk = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
                rms = float(np.sqrt(np.mean(chunk ** 2)))

                # NUNCA descartar audio: antes se tiraban los primeros
                # ~0.25 s y "hola" se oía como "la" (o "Hulk").
                fragmentos.append(chunk)

                # Vosk transcribe en streaming mientras hablas.
                if recognizer is not None:
                    recognizer.AcceptWaveform(raw)
                    ahora = time.time()
                    if on_parcial is not None and ahora - t_parcial > 0.25:
                        t_parcial = ahora
                        try:
                            parcial = json.loads(
                                recognizer.PartialResult()
                            ).get("partial", "").strip()
                        except Exception:
                            parcial = ""
                        if parcial and parcial != ultimo_parcial:
                            ultimo_parcial = parcial
                            try:
                                on_parcial(parcial)
                            except Exception:
                                pass

                if calibrando:
                    calibracion.append(rms)
                    if time.time() - inicio >= DESCARTE_INICIAL_SEG:
                        # Percentil 10: robusto aunque empieces a hablar ya.
                        ruido_fondo = float(np.percentile(calibracion, 10))
                        umbral = max(
                            UMBRAL_RMS_MIN,
                            min(UMBRAL_RMS_MAX, ruido_fondo * FACTOR_UMBRAL),
                        )
                        calibrando = False
                        _log(
                            f"Calibrado: ruido={ruido_fondo:.4f}, "
                            f"umbral={umbral:.4f} "
                            f"({len(calibracion)} muestras)"
                        )

                # El primer chunk puede ser el click del botón: no cuenta
                # como voz, pero tampoco se descarta del audio.
                if len(fragmentos) > 1:
                    umbral_actual = UMBRAL_RMS_MIN if calibrando else umbral
                    if rms > umbral_actual:
                        voz_seguida += 1
                        if voz_seguida >= 2:
                            ha_hablado = True
                        ultimo_voz = time.time()
                    else:
                        voz_seguida = 0

                if ha_hablado and (time.time() - ultimo_voz > silencio_max):
                    _log(
                        f"Parada temprana: "
                        f"{len(fragmentos)*CHUNK_SIZE/SAMPLE_RATE:.2f}s"
                    )
                    break
                if not ha_hablado and (time.time() - inicio > SILENCIO_INICIAL_SEG):
                    _log("Sin voz inicial; abortando.")
                    break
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
                proc.stdout.close()
            except Exception:
                pass

        # Resultado de Vosk: ya procesó el audio en streaming.
        texto_vosk = ""
        if recognizer is not None:
            try:
                texto_vosk = json.loads(
                    recognizer.FinalResult()
                ).get("text", "").strip()
            except Exception:
                texto_vosk = ""

        if not ha_hablado or not fragmentos:
            _log("No se detectó voz.")
            return ""

        audio = np.concatenate(fragmentos).flatten().astype(np.float32)
        _log(f"Audio capturado: {len(audio)/SAMPLE_RATE:.2f}s")
        voz, duracion = _recortar_voz(audio, umbral, silencio_max)
        _log(f"Voz recortada: {duracion:.2f}s | Vosk: {texto_vosk!r}")

        if on_fin_voz is not None:
            try:
                on_fin_voz()
            except Exception:
                pass

        return self._resolver(texto_vosk, voz, duracion)

    def _resolver(
        self,
        texto_vosk: str,
        voz: np.ndarray,
        duracion: float,
    ) -> str:
        """Elige el resultado del motor adecuado según la duración.

        - Turno corto (≤ 2 palabras): Vosk, más fiable en palabras sueltas
          y con el resultado ya calculado.
        - Frase (3+ palabras) o audio largo: NeMo ES.
        - Si el motor elegido no da texto, se usa el otro.
        """
        corto = duracion < CORTE_CORTO_SEG
        # "¿qué hora es?" dura ~1 s pero es una frase: que la resuelva NeMo.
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
                    _log(f"NeMo ES: {texto_es!r} ({time.time()-t0:.2f}s)")
                    if texto_es:
                        texto = texto_es
                except Exception as e:
                    _log(f"NeMo ES falló: {type(e).__name__}: {e}")

        texto = _limpiar(texto, corto=corto)
        _log(f"Final: {texto!r}")
        return texto


# --- Modelo singleton: cargar una vez, reutilizar siempre ---

_instancia: STT | None = None
_instancia_lock = threading.Lock()


def obtener() -> STT:
    """Devuelve el STT compartido, cargándolo la primera vez."""
    global _instancia
    if _instancia is None:
        with _instancia_lock:
            if _instancia is None:
                _instancia = STT()
    return _instancia


def precargar() -> None:
    """Carga los modelos en segundo plano (llamar al arrancar la UI)."""
    def _cargar():
        try:
            obtener()
        except Exception as e:
            _log(f"No se pudo precargar el STT: {type(e).__name__}: {e}")

    threading.Thread(target=_cargar, daemon=True).start()


if __name__ == "__main__":
    stt = obtener()
    print(f"Habla ahora... (para sola tras {SILENCIO_MAX_SEG:.1f}s de silencio)")
    t0 = time.time()
    texto = stt.escuchar()
    print(f"Transcripción: {texto!r}")
    print(f"Tiempo total: {time.time()-t0:.2f}s")
