"""Cliente TTS de Madison.

Habla con speech-dispatcher del sistema mediante `spd-say`, que ya
está activo por socket activation. Madison no carga ningún motor de
voz: solo envía texto y el servicio del sistema se encarga del resto.

Ventaja: cualquier app del sistema usa el mismo servicio, y cambiar
de motor (espeak-ng, piper, etc.) es transparente para Madison.
"""

from __future__ import annotations

import shutil
import subprocess


def hablar(texto: str, esperar: bool = False) -> bool:
    """Envía texto a speech-dispatcher para que lo pronuncie.

    Args:
        texto: texto a pronunciar.
        esperar: si True, bloquea hasta que termine de hablar.
                 si False (por defecto), regresa inmediatamente y el
                 sistema habla en segundo plano. Útil para UI.

    Returns:
        True si el comando se ejecutó sin error, False si el texto
        estaba vacío o spd-say falló.

    Raises:
        RuntimeError: si `spd-say` no está instalado en el sistema.
    """
    if not texto or not texto.strip():
        return False

    if shutil.which("spd-say") is None:
        raise RuntimeError(
            "spd-say no está instalado. Instala el paquete:\n"
            "  sudo apt install speech-dispatcher-utils"
        )

    cmd = ["spd-say"]
    if esperar:
        cmd.append("-w")  # wait until finished
    cmd.append(texto)

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        return result.returncode == 0
    except (subprocess.TimeoutExpired, OSError):
        return False


def detener() -> bool:
    """Interrumpe cualquier discurso en curso."""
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
