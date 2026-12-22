"""Sonda mínima de motores congelados, sin modelos ni micrófono.

Fuerza la carga de las librerías nativas de sherpa-onnx, vosk, piper,
sounddevice y NumPy dentro del binario congelado, cubriendo el riesgo de
DLLs señalado en T5/T10 cuando los modelos aún no están descargados.
"""

from __future__ import annotations

import errno


def _espera_modelo_ausente(exc: BaseException) -> bool:
    #//Exito esperado: FileNotFoundError, ENOENT, o RuntimeError de
    #//sherpa/vosk por archivo de modelo inexistente; nunca un ImportError
    #//ni un OSError de carga de DLL nativa//
    if isinstance(exc, FileNotFoundError):
        return True
    if getattr(exc, "errno", None) == errno.ENOENT:
        return True
    mensaje = str(exc).lower()
    if isinstance(exc, RuntimeError) and (
        "doesn't exist" in mensaje
        or "no such file" in mensaje
        or "not found" in mensaje
    ):
        return True
    #//vosk envuelve el fallo de modelo ausente en Exception generica//
    if not isinstance(exc, OSError) and (
        "failed to create a model" in mensaje
        or "does not contain model files" in mensaje
    ):
        return True
    return False


def _sherpa_runtime_carga() -> None:
    #//Fuerza el enlace del runtime ONNX de sherpa-onnx en el proceso//
    import sherpa_onnx

    try:
        sherpa_onnx.OfflineRecognizer.from_transducer(
            tokens="/nonexistent",
            encoder="/nonexistent",
            decoder="/nonexistent",
            joiner="/nonexistent",
            model_type="nemo_transducer",
        )
    except Exception as exc:
        if _espera_modelo_ausente(exc):
            return
        raise
    raise RuntimeError("sherpa acepto rutas inexistentes: probe invalido")


def _vosk_runtime_carga() -> None:
    #//KaldiRecognizer accesible y Model fallando solo por archivo ausente//
    import vosk

    assert callable(vosk.KaldiRecognizer)
    try:
        vosk.Model("/nonexistent")
    except Exception as exc:
        if _espera_modelo_ausente(exc):
            return
        raise
    raise RuntimeError("vosk acepto un modelo inexistente: probe invalido")


def main() -> None:
    #//El probe falla si falta una DLL nativa; un FileNotFoundError de
    #//modelos es esperado y se considera exito//
    import numpy as np
    import sounddevice

    from piper import PiperVoice  # noqa: F401
    from piper.config import SynthesisConfig  # noqa: F401

    _sherpa_runtime_carga()
    _vosk_runtime_carga()
    print(
        "engines-ok sherpa-runtime-ok vosk-ok sounddevice",
        sounddevice.__version__,
        "numpy", np.__version__,
    )


if __name__ == "__main__":
    main()
