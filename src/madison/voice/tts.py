"""Cliente TTS de Madison: Piper persistente con reproducción en streaming.

- Piper como motor principal (voz Daniela es_AR).
- El modelo se carga UNA sola vez y se reutiliza (antes se recargaba en
  cada respuesta, añadiendo ~0.5–1.5 s de latencia en CPU).
- La síntesis se reproduce por chunks a medida que se genera, así el
  primer audio llega mucho antes que sintetizando la respuesta completa.
- `hablar(..., esperar=False)` ya no bloquea el hilo que lo llama: lanza
  un worker en segundo plano (la UI GTK deja de congelarse).
- spd-say como fallback.
"""

from __future__ import annotations

import queue
import re
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path


_PROJECT_ROOT = Path(__file__).resolve().parents[3]
_PIPER_MODEL = _PROJECT_ROOT / "voices" / "es_AR-daniela-high.onnx"

# Prosodia
_PIPER_LENGTH_SCALE = 1.2
_PIPER_NOISE_SCALE = 0.35
_PIPER_NOISE_W = 0.85

_REEMPLAZOS = {
    "=": " igual a ",
    "+": " más ",
    "→": " produce ",
    "≈": " aproximadamente ",
    "≠": " distinto de ",
    "≤": " menor o igual a ",
    "≥": " mayor o igual a ",
    "×": " por ",
    "÷": " dividido por ",
    "±": " más menos ",
    "∞": " infinito ",
}

# Una sola voz por proceso, cargada de forma perezosa y segura entre hilos.
_voz = None
_voz_lock = threading.Lock()

# Evita que dos respuestas se solapen / se pisen en el altavoz.
_tts_lock = threading.Lock()

# Troceado de frases para el habla en streaming.
_MIN_FRASE = 18
_MAX_FRASE = 220
_RE_CORTE = re.compile(r"[.!?…](?:[\"'”’)\]]*)(?=\s)|\n+")
# Cláusulas largas: si no hay punto pero sí una coma, empezar a hablar antes.
_MIN_COMA = 40
_MAX_COMA = 180
_RE_COMA = re.compile(r"[,;:](?=\s)")
_MARCADORES_FIN = (
    "¿Quieres profundizar",
    "Opciones para profundizar",
    "¿Te gustaría profundizar",
    "¿Quieres que profundice",
)

# Interrupción: detener() pone _stop y aborta el stream de audio activo.
_stop = threading.Event()
_salida_actual = None
_salida_lock = threading.Lock()
# Generación de TTS: al cancelar/nueva respuesta se invalida lo anterior.
_generacion = 0


def limpiar_para_tts(texto: str) -> str:
    texto = re.sub(r"\$\$.*?\$\$", "", texto, flags=re.DOTALL)
    texto = texto.replace("**", "").replace("*", "").replace("`", "")
    for simbolo, palabra in _REEMPLAZOS.items():
        texto = texto.replace(simbolo, palabra)
    texto = re.sub(r"[ \t]+", " ", texto)
    texto = re.sub(r"\n{3,}", "\n\n", texto)
    return texto.strip()


def _piper_disponible() -> bool:
    # Basta con que exista el modelo: la vía rápida usa la API Python de
    # Piper (no necesita el binario `piper` en PATH). El fallback por
    # subprocess comprueba el binario por su cuenta y falla con elegancia.
    return _PIPER_MODEL.exists()


def _cargar_voz():
    """Carga y cachea el modelo Piper. Thread-safe."""
    global _voz
    if _voz is not None:
        return _voz
    with _voz_lock:
        if _voz is None:
            from piper import PiperVoice
            _voz = PiperVoice.load(str(_PIPER_MODEL))
    return _voz


def precargar() -> None:
    """Carga el modelo Piper en segundo plano (útil al arrancar la UI).

    Así la primera respuesta por voz no paga el coste de carga.
    """
    if not _piper_disponible():
        return
    threading.Thread(target=_cargar_voz, daemon=True).start()


def _config_sintesis():
    from piper.config import SynthesisConfig
    return SynthesisConfig(
        length_scale=_PIPER_LENGTH_SCALE,
        noise_scale=_PIPER_NOISE_SCALE,
        noise_w_scale=_PIPER_NOISE_W,
    )


# --- Piper con reproducción en streaming (vía preferente) ---

def _hablar_piper_streaming(texto: str) -> bool:
    """Sintetiza y reproduce chunk a chunk, sin recargar el modelo."""
    global _salida_actual
    try:
        import sounddevice as sd
        voz = _cargar_voz()
        generador = voz.synthesize(texto, syn_config=_config_sintesis())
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
            with _salida_lock:
                _salida_actual = stream
            try:
                stream.write(primero.audio_int16_bytes)
                for chunk in generador:
                    if _stop.is_set():
                        try:
                            stream.abort()
                        except Exception:
                            pass
                        return False
                    stream.write(chunk.audio_int16_bytes)
            finally:
                with _salida_lock:
                    if _salida_actual is stream:
                        _salida_actual = None
        return not _stop.is_set()
    except Exception:
        return False


# --- Piper por subprocess (fallback) ---

def _reproducir(wav_path: Path, esperar: bool) -> bool:
    for player in ("paplay", "aplay", "ffplay"):
        if shutil.which(player) is None:
            continue
        cmd = [player]
        if player == "ffplay":
            cmd += ["-nodisp", "-autoexit", "-loglevel", "quiet"]
        cmd.append(str(wav_path))
        try:
            if esperar:
                subprocess.run(cmd, timeout=120, capture_output=True)
            else:
                subprocess.Popen(
                    cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
            return True
        except (subprocess.TimeoutExpired, OSError):
            continue
    return False


def _sintetizar_a_wav(texto: str) -> Path | None:
    if not _piper_disponible():
        return None
    try:
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            wav_path = Path(f.name)
        subprocess.run(
            [
                "piper", "--model", str(_PIPER_MODEL),
                "--length_scale", str(_PIPER_LENGTH_SCALE),
                "--noise_scale", str(_PIPER_NOISE_SCALE),
                "--noise_w", str(_PIPER_NOISE_W),
                "--output_file", str(wav_path),
            ],
            input=texto, text=True, timeout=120, capture_output=True,
        )
        return wav_path
    except (subprocess.TimeoutExpired, OSError):
        return None


def _hablar_piper(texto: str, esperar: bool) -> bool:
    if not _piper_disponible():
        return False
    wav_path = _sintetizar_a_wav(texto)
    if wav_path is None:
        return False
    ok = _reproducir(wav_path, esperar)
    if esperar:
        wav_path.unlink(missing_ok=True)
    return ok


# --- spd-say (último recurso) ---

def _hablar_spd(texto: str, esperar: bool) -> bool:
    if shutil.which("spd-say") is None:
        return False
    cmd = ["spd-say"]
    if esperar:
        cmd.append("-w")
    cmd.append(texto)
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        return result.returncode == 0
    except (subprocess.TimeoutExpired, OSError):
        return False


def _hablar_impl(limpio: str) -> bool:
    """Cadena de motores: Piper streaming → Piper wav → spd-say."""
    if _stop.is_set():
        return False
    with _tts_lock:
        if _stop.is_set():
            return False
        if _piper_disponible():
            if _hablar_piper_streaming(limpio):
                return True
            if _stop.is_set():
                return False
            if _hablar_piper(limpio, esperar=True):
                return True
        return _hablar_spd(limpio, esperar=True)


def hablar(texto: str, esperar: bool = False) -> bool:
    """Pronuncia el texto.

    Args:
        texto: texto a pronunciar (se limpia de Markdown/LaTeX).
        esperar: si True, bloquea hasta terminar. Si False (por defecto),
                 lanza un hilo y devuelve de inmediato. Esto es lo que usa
                 la UI para no congelarse.
    """
    if not texto or not texto.strip():
        return False
    limpio = limpiar_para_tts(texto)
    if not limpio:
        return False

    _stop.clear()
    if esperar:
        return _hablar_impl(limpio)

    threading.Thread(
        target=_hablar_impl, args=(limpio,), daemon=True,
    ).start()
    return True


def detener() -> bool:
    """Interrumpe el audio en curso (barge-in)."""
    global _generacion, _salida_actual
    _generacion += 1
    _stop.set()

    with _salida_lock:
        stream = _salida_actual
        _salida_actual = None
    if stream is not None:
        try:
            stream.abort()
        except Exception:
            pass

    detenido = stream is not None
    if shutil.which("spd-say") is not None:
        try:
            subprocess.run(["spd-say", "-C"], capture_output=True, timeout=5)
            detenido = True
        except (subprocess.TimeoutExpired, OSError):
            pass
    return detenido


class TTSStream:
    """Convierte texto que llega por tokens en frases habladas en orden.

    Ventajas frente a esperar la respuesta completa:
    - El primer audio empieza con la primera frase (reduce 1–3 s).
    - Las ecuaciones ``$$...$$`` se descartan sin partirlas a la mitad.
    - Corta las "opciones para profundizar", que en voz solo estorban.
    """

    def __init__(self) -> None:
        global _generacion
        _generacion += 1
        self._gen = _generacion
        _stop.clear()
        self._buf = ""
        self._lock = threading.Lock()
        self._cola: queue.Queue[str | None] = queue.Queue()
        self._cerrado = False
        self._cancelado = False
        self._worker = threading.Thread(target=self._trabajar, daemon=True)
        self._worker.start()

    # --- API pública ---
    def alimentar(self, token: str) -> None:
        """Añade un fragmento de texto y habla las frases ya completas."""
        with self._lock:
            if self._cerrado or self._cancelado:
                return
            self._buf += token
            self._extraer()

    def cerrar(self) -> None:
        """Habla lo pendiente y termina el worker (no bloquea)."""
        with self._lock:
            if self._cerrado:
                return
            self._cerrado = True
            resto = self._buf
            self._buf = ""
        self._encolar(resto)
        self._cola.put(None)

    def cancelar(self) -> None:
        """Descarta lo pendiente (p. ej. si el LLM falló)."""
        with self._lock:
            self._cancelado = True
            self._cerrado = True
            self._buf = ""
        while True:
            try:
                self._cola.get_nowait()
            except queue.Empty:
                break
        self._cola.put(None)

    # --- Interno ---
    def _extraer(self) -> None:
        # Si empiezan las opciones de profundización, hablamos solo lo
        # anterior y dejamos de aceptar texto.
        for marca in _MARCADORES_FIN:
            idx = self._buf.find(marca)
            if idx != -1:
                sobrante = self._buf[:idx]
                self._buf = ""
                self._cerrado = True
                self._encolar(sobrante)
                self._cola.put(None)
                return

        # Quitar ecuaciones completas: no se hablan y sus puntos internos
        # no deben confundirse con finales de frase.
        while True:
            a = self._buf.find("$$")
            if a == -1:
                break
            b = self._buf.find("$$", a + 2)
            if b == -1:
                break
            self._buf = self._buf[:a] + " " + self._buf[b + 2:]

        # Ecuación aún sin cerrar: esperar, no cortar a la mitad.
        if self._buf.count("$$") % 2 == 1:
            return

        while True:
            corte = self._buscar_corte()
            if corte is None:
                return
            frase, self._buf = self._buf[:corte], self._buf[corte:]
            self._encolar(frase)

    def _buscar_corte(self) -> int | None:
        pos = 0
        while True:
            m = _RE_CORTE.search(self._buf, pos)
            if m is None:
                break
            if m.end() >= _MIN_FRASE:
                return m.end()
            pos = m.end()
        # Cláusula larga sin punto: cortar en la última coma para empezar
        # a hablar antes (si ya hay 90+ caracteres acumulados).
        if len(self._buf) >= 90:
            ultimo = None
            for m in _RE_COMA.finditer(self._buf, 0, _MAX_COMA):
                if m.end() >= _MIN_COMA:
                    ultimo = m.end()
            if ultimo is not None and ultimo < len(self._buf):
                return ultimo
        # Frase demasiado larga sin puntuación: cortar por espacio.
        if len(self._buf) >= _MAX_FRASE:
            espacio = self._buf.rfind(" ", 0, _MAX_FRASE)
            if espacio > _MIN_FRASE:
                return espacio
        return None

    def _encolar(self, frase: str) -> None:
        limpio = limpiar_para_tts(frase)
        if limpio:
            self._cola.put(limpio)

    def _trabajar(self) -> None:
        while True:
            frase = self._cola.get()
            if frase is None:
                return
            if self._cancelado or self._gen != _generacion:
                continue
            try:
                _hablar_impl(frase)
            except Exception:
                pass


class TTSCola:
    """Compatibilidad con la UI. Acumula frases y las reproduce juntas."""

    def __init__(self) -> None:
        self._frases: list[str] = []
        self._lock = threading.Lock()

    def encolar(self, texto: str) -> None:
        if texto and texto.strip():
            with self._lock:
                self._frases.append(texto.strip())

    def terminar(self) -> None:
        with self._lock:
            texto = " ".join(self._frases)
            self._frases = []
        if texto:
            hablar(texto, esperar=False)


if __name__ == "__main__":
    import sys
    import time

    texto = " ".join(sys.argv[1:]) or (
        "La integral triple de x es igual a la integral doble de x cuadrada "
        "sobre dos. ¿Quieres profundizar?"
    )
    print(f"Original: {texto}")
    print(f"Limpio:   {limpiar_para_tts(texto)}")
    print("---")
    t0 = time.time()
    ok = hablar(texto, esperar=True)
    print(f"{'OK' if ok else 'FALLO'} en {time.time() - t0:.2f}s")
