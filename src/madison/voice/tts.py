"""Cliente TTS de Madison.

Usa Piper si está disponible (voz natural, local, CPU). Si Piper falla
o no está instalado, cae a spd-say (speech-dispatcher del sistema).

Antes de pasar el texto al motor TTS, se limpia con `limpiar_para_tts`:
- Elimina bloques de ecuación $$...$$ (la descripción verbal ya está antes).
- Elimina marcadores de Markdown (**negrita**, *itálica*, `código`).
- Reemplaza símbolos comunes por palabras (= → "igual a", + → "más").
"""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[3]
_PIPER_MODEL = _PROJECT_ROOT / "voices" / "es_AR-daniela-high.onnx"

_PIPER_LENGTH_SCALE = 1.1
_PIPER_NOISE_SCALE = 0.8
_PIPER_NOISE_W = 0.9

# Reemplazos simbólicos comunes en texto verbal.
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


def limpiar_para_tts(texto: str) -> str:
    """Prepara texto para el motor TTS.

    Elimina ecuaciones visuales, marcadores de Markdown y reemplaza
    símbolos comunes por palabras. El resultado es lo que se lee en voz
    alta: solo la descripción verbal, sin símbolos raros.
    """
    # Eliminar bloques de ecuación $$...$$ (multilínea)
    texto = re.sub(r"\$\$.*?\$\$", "", texto, flags=re.DOTALL)
    # Eliminar marcadores de markdown
    texto = texto.replace("**", "").replace("*", "").replace("`", "")
    # Reemplazos simbólicos
    for simbolo, palabra in _REEMPLAZOS.items():
        texto = texto.replace(simbolo, palabra)
    # Colapsar espacios múltiples y saltos
    texto = re.sub(r"[ \t]+", " ", texto)
    texto = re.sub(r"\n{3,}", "\n\n", texto)
    return texto.strip()


def _piper_disponible() -> bool:
    if shutil.which("piper") is None:
        return False
    return _PIPER_MODEL.exists()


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
                subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        except (subprocess.TimeoutExpired, OSError):
            continue
    return False


def _hablar_piper(texto: str, esperar: bool) -> bool:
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

    El texto se limpia con `limpiar_para_tts` antes de pasarlo al motor:
    se eliminan ecuaciones visuales y símbolos que no se leen bien.
    """
    if not texto or not texto.strip():
        return False

    limpio = limpiar_para_tts(texto)
    if not limpio:
        # Todo el texto era una ecuación o markdown vacío: nada que leer.
        return False

    if _piper_disponible():
        if _hablar_piper(limpio, esperar):
            return True

    return _hablar_spd(limpio, esperar)


def detener() -> bool:
    if shutil.which("spd-say") is None:
        return False
    try:
        subprocess.run(["spd-say", "-C"], capture_output=True, timeout=5)
        return True
    except (subprocess.TimeoutExpired, OSError):
        return False


if __name__ == "__main__":
    import sys

    texto = " ".join(sys.argv[1:]) or (
        "La integral triple de x es igual a la integral doble de x cuadrada "
        "sobre dos. $$∭ x dx dy dz = ∬ (x²/2) dy dz$$ ¿Quieres profundizar?"
    )
    print(f"Original: {texto}")
    print(f"Limpio:   {limpiar_para_tts(texto)}")
    print("---")
    ok = hablar(texto, esperar=True)
    print("OK" if ok else "FALLO")
