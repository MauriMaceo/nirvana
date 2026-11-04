"""STT con Parakeet TDT 0.6B v3 + arecord con parada temprana."""

from __future__ import annotations

import os
import subprocess
import tempfile
import time
from pathlib import Path

import numpy as np
import sherpa_onnx
import soundfile as sf


_PROJECT_ROOT = Path(__file__).resolve().parents[3]
_MODEL_DIR = _PROJECT_ROOT / "models" / "parakeet-sherpa"

SAMPLE_RATE = 16000
CHUNK_SIZE = 2000            # 0.125 s
SILENCIO_MAX_SEG = 0.8       # antes 1.0 → para un poco antes
TIEMPO_MAX_SEG = 10.0
DESCARTE_INICIAL_SEG = 0.3   # descartar click de wakeup
UMBRAL_RMS_MIN = 0.02
UMBRAL_RMS_MAX = 0.20        # techo: nunca más alto que esto
FACTOR_UMBRAL = 2.5

_DEBUG = os.getenv("DEBUG_STT", "0") == "1"


def _log(*args):
    if _DEBUG:
        print("[stt]", *args)


class STT:
    def __init__(self, modelo_dir: Path | None = None) -> None:
        ruta = Path(modelo_dir) if modelo_dir else _MODEL_DIR
        if not ruta.exists():
            raise RuntimeError(f"Modelo Parakeet no encontrado en {ruta}.")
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
        tiempo_max: float = TIEMPO_MAX_SEG,
    ) -> str:
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            wav_path = Path(f.name)

        try:
            proc = subprocess.Popen(
                ["arecord", "-f", "S16_LE", "-r", str(SAMPLE_RATE), "-c", "1",
                 "-t", "raw", "-q"],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )

            fragmentos: list[np.ndarray] = []
            calibracion: list[float] = []
            calibrando = True
            ha_hablado = False
            ultimo_voz = time.time()
            inicio = time.time()
            umbral = UMBRAL_RMS_MIN
            bytes_por_chunk = CHUNK_SIZE * 2
            chunks_calibrados = 0

            try:
                while True:
                    if time.time() - inicio > tiempo_max:
                        break

                    raw = proc.stdout.read(bytes_por_chunk)
                    if not raw or len(raw) < bytes_por_chunk:
                        break

                    chunk = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
                    rms = float(np.sqrt(np.mean(chunk ** 2)))

                    # Calibración robusta:
                    # - Descartar el primer chunk (click de wakeup).
                    # - Usar mediana (más robusta que media).
                    # - Aplicar techo (UMBRAL_RMS_MAX) para que nunca ignore voz.
                    if calibrando:
                        chunks_calibrados += 1
                        if chunks_calibrados <= 2:
                            # Descartar los primeros 2 chunks (click de wakeup)
                            continue
                        calibracion.append(rms)
                        if time.time() - inicio >= DESCARTE_INICIAL_SEG:
                            ruido_fondo = float(np.median(calibracion))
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
                        continue

                    if rms > umbral:
                        ha_hablado = True
                        ultimo_voz = time.time()

                    fragmentos.append(chunk)

                    if ha_hablado and (time.time() - ultimo_voz > silencio_max):
                        _log(f"Parada temprana: {len(fragmentos)*CHUNK_SIZE/SAMPLE_RATE:.2f}s")
                        break
            finally:
                proc.terminate()
                proc.wait(timeout=2)
                proc.stdout.close()

            if not ha_hablado or not fragmentos:
                _log("No se detectó voz.")
                return ""

            audio = np.concatenate(fragmentos).flatten().astype(np.float32)
            _log(f"Audio final: {len(audio)/SAMPLE_RATE:.2f}s")

            # Recorte: primer chunk con voz → último chunk con voz (sin cola de silencio)
            chunks_recorte = []
            for i in range(0, len(audio), CHUNK_SIZE):
                c = audio[i:i+CHUNK_SIZE]
                if len(c) < CHUNK_SIZE // 2:
                    break
                r = float(np.sqrt(np.mean(c ** 2)))
                chunks_recorte.append((r, c))

            primer_voz = None
            for i, (r, _) in enumerate(chunks_recorte):
                if r > umbral:
                    primer_voz = i
                    break

            if primer_voz is None:
                return ""

            ultimo_voz_idx = primer_voz
            for i in range(primer_voz, len(chunks_recorte)):
                r, _ = chunks_recorte[i]
                if r > umbral:
                    ultimo_voz_idx = i
                elif (i - ultimo_voz_idx) * (CHUNK_SIZE / SAMPLE_RATE) > silencio_max:
                    break

            inicio_i = primer_voz * CHUNK_SIZE
            fin_i = min((ultimo_voz_idx + 1) * CHUNK_SIZE, len(audio))
            audio_recortado = audio[inicio_i:fin_i]
            _log(f"Recorte final: {len(audio_recortado)/SAMPLE_RATE:.2f}s")

            if len(audio_recortado) < SAMPLE_RATE * 0.3:
                return ""

            _log("Transcribiendo...")
            stream = self.recognizer.create_stream()
            stream.accept_waveform(SAMPLE_RATE, audio_recortado)
            self.recognizer.decode_stream(stream)
            texto = stream.result.text.strip()
            _log(f"Parakeet: {texto!r}")
            return texto

        finally:
            try:
                wav_path.unlink(missing_ok=True)
            except Exception:
                pass


if __name__ == "__main__":
    stt = STT()
    print("Habla ahora... (para sola al detectar 0.8s de silencio)")
    t0 = time.time()
    texto = stt.escuchar()
    print(f"Transcripción: {texto!r}")
    print(f"Tiempo total: {time.time()-t0:.2f}s")
