"""Cliente TTS de Madison.

Usa Piper si está disponible (voz natural, local, CPU). Si Piper falla
o no está instalado, cae a spd-say (speech-dispatcher del sistema).
Madison no carga motores de voz en memoria: invoca subprocesos.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path


# Ruta a la voz de Piper (relativa a la raíz del proyecto).
_PROJECT_ROOT = Path(__file__).resolve().parents[3]
# Voz de Piper: Daniela (Argentina, alta calidad).
_PIPER_MODEL = _PROJECT_ROOT / "voices" / "es_AR-daniela-high.onnx"

# Parámetros de prosodia (estilo pausado y controlado).
#   length_scale > 1.0  → habla más despacio (más pausado)
#   noise_scale < 0.667 → menos variación (más controlado/robótico sutil)
#   noise_w > 0.8       → más irregularidad en duración (textura)
_PIPER_LENGTH_SCALE = 1.1
_PIPER_NOISE_SCALE = 0.45
_PIPER_NOISE_W = 0.9


def _piper_disponible() -> bool:
    """Comprueba si piper y la voz están disponibles."""
    if shutil.which("piper") is None:
        return False
    return _PIPER_MODEL.exists()


def _reproducir(wav_path: Path, esperar: bool) -> bool:
    """Reproduce un WAV con el reproductor disponible en el sistema."""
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
                subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        except (subprocess.TimeoutExpired, OSError):
            continue
    return False


def _hablar_piper(texto: str, esperar: bool) -> bool:
    """Genera el WAV con Piper y lo reproduce."""
    try:
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            wav_path = Path(f.name)
        subprocess.run(
    [
        "piper",
        "--model", str(_PIPER_MODEL),
        "--length_scale", str(_PIPER_LENGTH_SCALE),
        "--noise_scale", str(_PIPER_NOISE_SCALE),
        "--noise_w", str(_PIPER_NOISE_W),
        "--output_file", str(wav_path),
    ],
    input=texto,
    text=True,
    timeout=120,
    capture_output=True,
)
        ok = _reproducir(wav_path, esperar)
        if esperar:
            wav_path.unlink(missing_ok=True)
        return ok
    except (subprocess.TimeoutExpired, OSError):
        return False


def _hablar_spd(texto: str, esperar: bool) -> bool:
    """Fallback: usa spd-say del sistema."""
    if shutil.which("spd-say") is None:
        raise RuntimeError(
            "Ni Piper ni spd-say están disponibles. "
            "Instala: sudo apt install speech-dispatcher-utils"
        )
    cmd = ["spd-say"]
    if esperar:
        cmd.append("-w")
    cmd.append(texto)
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        return result.returncode == 0
    except (subprocess.TimeoutExpired, OSError):
        return False


def hablar(texto: str, esperar: bool = False) -> bool:
    """Pronuncia el texto. Usa Piper si está disponible, si no spd-say.

    Args:
        texto: texto a pronunciar.
        esperar: si True, bloquea hasta que termine. Por defecto False.

    Returns:
        True si se reprodujo, False si falló.
    """
    if not texto or not texto.strip():
        return False

    if _piper_disponible():
        if _hablar_piper(texto, esperar):
            return True
        # Si Piper falla, cae a spd-say.

    return _hablar_spd(texto, esperar)


def detener() -> bool:
    """Interrumpe cualquier discurso en curso (solo spd-say)."""
    if shutil.which("spd-say") is None:
        return False
    try:
        subprocess.run(["spd-say", "-C"], capture_output=True, timeout=5)
        return True
    except (subprocess.TimeoutExpired, OSError):
        return False


if __name__ == "__main__":
    import sys

    texto = " ".join(sys.argv[1:]) or "Hola, soy Madison, tu asistente personal."
    print(f"Hablando: {texto}")
    ok = hablar(texto, esperar=True)
    print("OK" if ok else "FALLO")