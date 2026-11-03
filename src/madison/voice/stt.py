"""Reconocimiento de voz (STT) con Vosk para Madison.

Captura audio del micrófono en tiempo real y transcribe con Vosk.
Detecta el final del habla usando el propio Vosk como VAD:

- Si en 2.5 s no se detecta texto parcial, se asume "no habló" y se para.
- Si ya se detectó texto, se espera 1.0 s de silencio para parar.
- Timeout máximo de 30 s para evitar bucles con ruido de fondo.

Optimización de latencia (v2):
- CHUNK_SIZE reducido a 2000 (0.125 s) para mayor responsividad del parcial.
- SILENCIO_MAX_SEG reducido a 1.0 s (antes 1.5).
- SILENCIO_INICIAL_SEG reducido a 2.5 s (antes 3.0).
"""

from __future__ import annotations

import json
import queue
import time
from pathlib import Path

import sounddevice as sd
from vosk import KaldiRecognizer, Model


_PROJECT_ROOT = Path(__file__).resolve().parents[3]
_MODEL_PATH = _PROJECT_ROOT / "models" / "vosk-model-small-es-0.42"

SAMPLE_RATE = 16000
CHUNK_SIZE = 2000            # 0.125 s a 16 kHz (antes 4000 = 0.25 s)
SILENCIO_MAX_SEG = 1.0       # silencio tras hablar para parar (antes 1.5)
SILENCIO_INICIAL_SEG = 2.5   # tiempo sin hablar para abortar (antes 3.0)
TIEMPO_MAX_SEG = 30.0        # timeout total


class STT:
    def __init__(self, modelo_path: Path | None = None) -> None:
        ruta = modelo_path or _MODEL_PATH
        if not ruta.exists():
            raise RuntimeError(
                f"Modelo Vosk no encontrado en {ruta}. "
                "Descárgalo desde https://alphacephei.com/vosk/models"
            )
        # Model es caro de inicializar (~1-2 s); se hace una sola vez
        # por instancia. La UI puede mantener una instancia global.
        self.modelo = Model(str(ruta))

    def escuchar(
        self,
        on_parcial=None,
        silencio_max: float = SILENCIO_MAX_SEG,
        silencio_inicial: float = SILENCIO_INICIAL_SEG,
        tiempo_max: float = TIEMPO_MAX_SEG,
    ) -> str:
        """Graba del micrófono y devuelve la transcripción.

        Args:
            on_parcial: callback opcional(texto) con el texto parcial
                        mientras se habla. Útil para mostrar en UI.
            silencio_max: segundos de silencio tras hablar para parar.
            silencio_inicial: segundos sin hablar para abortar.
            tiempo_max: timeout máximo total de grabación.

        Returns:
            Texto transcrito (cadena vacía si no se detectó voz).
        """
        rec = KaldiRecognizer(self.modelo, SAMPLE_RATE)

        cola: queue.Queue[bytes] = queue.Queue()

        def callback(indata, frames, time_info, status):
            if indata is not None:
                cola.put(bytes(indata))

        texto_acumulado = ""
        ha_hablado = False

        with sd.RawInputStream(
            samplerate=SAMPLE_RATE,
            blocksize=CHUNK_SIZE,
            dtype="int16",
            channels=1,
            callback=callback,
        ):
            inicio = time.time()
            ultimo_cambio = inicio

            while True:
                if time.time() - inicio > tiempo_max:
                    break

                try:
                    data = cola.get(timeout=0.15)
                except queue.Empty:
                    # Sin datos nuevos: revisar condiciones de parada.
                    if not ha_hablado:
                        if time.time() - ultimo_cambio > silencio_inicial:
                            break
                    else:
                        if time.time() - ultimo_cambio > silencio_max:
                            break
                    continue

                if rec.AcceptWaveform(data):
                    resultado = json.loads(rec.Result())
                    texto = resultado.get("text", "").strip()
                    if texto:
                        texto_acumulado += " " + texto
                        ultimo_cambio = time.time()
                        ha_hablado = True
                        if on_parcial:
                            try:
                                on_parcial(texto_acumulado.strip())
                            except Exception:
                                pass
                else:
                    parcial = json.loads(rec.PartialResult()).get(
                        "partial", "",
                    ).strip()
                    if parcial:
                        ultimo_cambio = time.time()
                        ha_hablado = True
                        if on_parcial:
                            try:
                                on_parcial(parcial)
                            except Exception:
                                pass

                # Revisar silencio tras cada chunk
                if not ha_hablado:
                    if time.time() - ultimo_cambio > silencio_inicial:
                        break
                else:
                    if time.time() - ultimo_cambio > silencio_max:
                        break

        final = json.loads(rec.FinalResult()).get("text", "").strip()
        if final:
            texto_acumulado += " " + final

        return texto_acumulado.strip()


if __name__ == "__main__":
    stt = STT()
    print("Habla ahora... (termina al callar)")
    texto = stt.escuchar(on_parcial=lambda t: print(f"  ...{t}"))
    print(f"Transcripción: {texto!r}")
