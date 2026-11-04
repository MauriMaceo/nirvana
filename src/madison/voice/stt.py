"""STT con Parakeet TDT 0.6B v3 vía sherpa-onnx.

Reconocimiento de voz offline para Madison. Parakeet es un modelo
FastConformer entrenado por NVIDIA, exportado a ONNX por la comunidad
para `sherpa-onnx`.

Ventajas frente a Vosk:
- Entiende anglicismos técnicos (Python, LLM, commit, branch, Docker...).
- WER ~5.8% en español (vs ~15-25% de Vosk).
- ~6-7x tiempo real en CPU (10 s de audio → ~1.5 s de transcripción).
- No requiere internet ni API key.

Contrapartida frente a Vosk:
- No genera texto parcial en tiempo real (modelo offline).
- Modelo más pesado (~1.2 GB en disco).
"""

from __future__ import annotations

import queue
import time
from pathlib import Path

import numpy as np
import sherpa_onnx
import sounddevice as sd


_PROJECT_ROOT = Path(__file__).resolve().parents[3]
_MODEL_DIR = _PROJECT_ROOT / "models" / "parakeet-sherpa"

SAMPLE_RATE = 16000
CHUNK_SIZE = 2000            # 0.125 s a 16 kHz
SILENCIO_MAX_SEG = 1.0       # silencio tras hablar para parar
SILENCIO_INICIAL_SEG = 2.5   # tiempo sin hablar para abortar
TIEMPO_MAX_SEG = 30.0        # timeout total
UMBRAL_RMS = 0.01            # energía mínima para considerar "voz"


class STT:
    """Reconocimiento de voz con Parakeet TDT 0.6B v3."""

    def __init__(self, modelo_dir: Path | None = None) -> None:
        ruta = Path(modelo_dir) if modelo_dir else _MODEL_DIR
        if not ruta.exists():
            raise RuntimeError(
                f"Modelo Parakeet no encontrado en {ruta}. "
                "Descárgalo desde "
                "https://huggingface.co/ako101/parakeet-tdt-0.6b-v3-sherpa-onnx-fp16"
            )
        self.recognizer = sherpa_onnx.OfflineRecognizer.from_transducer(
            tokens=str(ruta / "tokens.txt"),
            encoder=str(ruta / "encoder.fp16.onnx"),
            decoder=str(ruta / "decoder.int8.onnx"),
            joiner=str(ruta / "joiner.int8.onnx"),
            model_type="nemo_transducer",
            feature_dim=80,
            num_threads=2,
            sample_rate=SAMPLE_RATE,
            provider="cpu",
        )

    def escuchar(
        self,
        on_parcial=None,
        silencio_max: float = SILENCIO_MAX_SEG,
        silencio_inicial: float = SILENCIO_INICIAL_SEG,
        tiempo_max: float = TIEMPO_MAX_SEG,
    ) -> str:
        """Graba del micrófono y transcribe con Parakeet.

        Args:
            on_parcial: callback opcional. Parakeet no genera parciales
                        en tiempo real; se llama con mensajes de estado.
            silencio_max: segundos de silencio tras hablar para parar.
            silencio_inicial: segundos sin hablar para abortar.
            tiempo_max: timeout máximo total de grabación.

        Returns:
            Texto transcrito (cadena vacía si no se detectó voz).
        """
        cola: queue.Queue[np.ndarray] = queue.Queue()

        def callback(indata, frames, time_info, status):
            if indata is not None:
                cola.put(indata.copy())

        fragmentos: list[np.ndarray] = []
        ha_hablado = False
        ultimo_cambio = time.time()
        inicio = time.time()

        with sd.InputStream(
            samplerate=SAMPLE_RATE,
            blocksize=CHUNK_SIZE,
            dtype="float32",
            channels=1,
            callback=callback,
        ):
            while True:
                if time.time() - inicio > tiempo_max:
                    break

                try:
                    chunk = cola.get(timeout=0.15)
                except queue.Empty:
                    if not ha_hablado:
                        if time.time() - ultimo_cambio > silencio_inicial:
                            break
                    else:
                        if time.time() - ultimo_cambio > silencio_max:
                            break
                    continue

                rms = float(np.sqrt(np.mean(chunk ** 2)))
                if rms > UMBRAL_RMS:
                    ha_hablado = True
                    ultimo_cambio = time.time()

                fragmentos.append(chunk)

                if not ha_hablado:
                    if time.time() - ultimo_cambio > silencio_inicial:
                        break
                else:
                    if time.time() - ultimo_cambio > silencio_max:
                        break

        if not ha_hablado or not fragmentos:
            return ""

        audio = np.concatenate(fragmentos, axis=0).flatten().astype(np.float32)

        stream = self.recognizer.create_stream()
        stream.accept_waveform(SAMPLE_RATE, audio)
        self.recognizer.decode_stream(stream)
        return stream.result.text.strip()


if __name__ == "__main__":
    stt = STT()
    print("Habla ahora...")
    texto = stt.escuchar()
    print(f"Transcripción: {texto!r}")
