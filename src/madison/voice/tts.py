"""Cliente TTS de Madison: síntesis completa continua con prosodia rápida.

- Piper como motor principal (voz Daniela es_AR).
- spd-say como fallback.
- Prosodia: length_scale=0.9 (20% más rápido que 1.1), noise_scale=0.4,
  noise_w=0.85. Suena natural y ágil, sin sentirse apurado.
- TTSCola sigue existiendo para compatibilidad con el código de la UI,
  pero el flujo principal es síntesis completa (sin chunking).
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

# Prosodia rápida y natural
_PIPER_LENGTH_SCALE = 0.9
_PIPER_NOISE_SCALE = 0.4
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


def limpiar_para_tts(texto: str) -> str:
    texto = re.sub(r"\$\$.*?\$\$", "", texto, flags=re.DOTALL)
    texto = texto.replace("**", "").replace("*", "").replace("`", "")
    for simbolo, palabra in _REEMPLAZOS.items():
        texto = texto.replace(simbolo, palabra)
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
    """Pronuncia el texto completo. Síntesis única, audio continuo."""
    if not texto or not texto.strip():
        return False
    limpio = limpiar_para_tts(texto)
    if not limpio:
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


class TTSCola:
    """Compatibilidad: la UI aún puede instanciarla, pero `hablar()` ya
    no usa chunking. Esta clase acumula frases y las reproduce al terminar,
    igual que un `hablar()` completo. Mantiene la interfaz para no romper
    `_consultar()` en `ui/main.py`.
    """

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
            threading.Thread(
                target=lambda: hablar(texto, esperar=True),
                daemon=True,
            ).start()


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
