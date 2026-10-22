"""Seguridad del agente: sandbox y confirmación humana.

El agente SOLO puede operar dentro de ~/madison/workspace/.
Cualquier ruta que intente salir (con .., con /ruta/absoluta, o con
un enlace simbólico) es rechazada con PermissionError.
"""

from __future__ import annotations

from pathlib import Path

# Raíz del sandbox: ~/madison/workspace/
WORKSPACE = (Path.home() / "madison" / "workspace").resolve()

# Patrones que nunca se leen ni escriben, ni siquiera dentro del sandbox.
# Defensa en profundidad por si alguien copia un .env o un .key ahí.
DENYLIST_PATTERNS = [
    ".env",
    ".env.*",
    "*.key",
    "*.pem",
    "*api_key*",
    "*Api Key*",
    "*.bak",
]

MAX_LINEAS_LECTURA = 500


def safe_path(ruta_usuario: str) -> Path:
    """Resuelve una ruta y verifica que esté dentro del workspace.

    Acepta rutas relativas al workspace o absolutas. Las absolutas que
    apunten fuera del workspace se rechazan; las relativas se resuelven
    contra el workspace.

    Args:
        ruta_usuario: ruta relativa o absoluta propuesta por el agente.

    Returns:
        La ruta resuelta, garantizada dentro del workspace.

    Raises:
        PermissionError: si la ruta escapa del sandbox o coincide con
            algún patrón de la denylist.
    """
    if not ruta_usuario or not str(ruta_usuario).strip():
        raise PermissionError("Ruta vacía")

    p = Path(ruta_usuario)
    if not p.is_absolute():
        p = WORKSPACE / p
    p = p.resolve()

    # Verificación 1: debe estar dentro del workspace.
    # relative_to lanza ValueError si p no es descendiente de WORKSPACE.
    try:
        rel = p.relative_to(WORKSPACE)
    except ValueError:
        raise PermissionError(
            f"Ruta fuera del sandbox: {p}\n"
            f"El workspace es: {WORKSPACE}"
        )

    # Verificación 2: ningún componente del path debe coincidir con la denylist.
    for part in rel.parts:
        for pat in DENYLIST_PATTERNS:
            if Path(part).match(pat):
                raise PermissionError(
                    f"Componente protegido por la denylist: {part!r} "
                    f"(patrón {pat!r})"
                )

    return p


def leer_texto(p: Path, max_lineas: int = MAX_LINEAS_LECTURA) -> str:
    """Lee un archivo del sandbox como texto, con límite de líneas.

    Args:
        p: ruta ya validada con safe_path().
        max_lineas: máximo de líneas devueltas.

    Returns:
        El texto del archivo, posiblemente truncado.
    """
    if not p.exists():
        raise FileNotFoundError(f"No existe: {p}")
    if not p.is_file():
        raise IsADirectoryError(f"No es un archivo: {p}")

    try:
        texto = p.read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        raise OSError(f"No se pudo leer {p}: {e}") from e

    lineas = texto.splitlines()
    if len(lineas) > max_lineas:
        return (
            "\n".join(lineas[:max_lineas])
            + f"\n... (truncado, {len(lineas) - max_lineas} líneas más)"
        )
    return texto


def confirmar_escritura(p: Path, contenido: str) -> bool:
    """Muestra una vista previa y pide confirmación por terminal.

    Args:
        p: ruta ya validada con safe_path().
        contenido: texto propuesto para escritura.

    Returns:
        True si el usuario confirma, False en caso contrario.
    """
    print(f"\n--- Propuesta de escritura: {p} ---")
    preview = contenido if len(contenido) <= 500 else contenido[:500] + "..."
    print(preview)
    print("--- Fin de la propuesta ---")
    try:
        respuesta = input("¿Aplicar? [s/N]: ").strip().lower()
    except EOFError:
        return False
    return respuesta in ("s", "si", "sí", "y", "yes")


if __name__ == "__main__":
    # Auto-prueba del sandbox. Ejecutar con:
    #   PYTHONPATH=src python -m madison.agent.safety
    print(f"Workspace: {WORKSPACE}\n")
    casos = [
        ("prueba.txt",          "debe funcionar"),
        ("subcarpeta/x.txt",    "debe funcionar (no existe aún)"),
        ("../.env",             "debe BLOQUEAR"),
        ("../../.groq_key",     "debe BLOQUEAR"),
        ("/etc/passwd",         "debe BLOQUEAR"),
        (".env",                "debe BLOQUEAR (denylist)"),
        ("clave.key",           "debe BLOQUEAR (denylist)"),
    ]
    for ruta, esperado in casos:
        try:
            r = safe_path(ruta)
            print(f"  OK    {ruta!r:22} -> {r}")
        except PermissionError as e:
            print(f"  BLOQ  {ruta!r:22} -> {e}")
