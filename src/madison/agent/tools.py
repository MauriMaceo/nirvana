"""Herramientas del agente Madison.

Cada herramienta es una función Python + un schema JSON compatible con
la API de Groq (formato OpenAI). El agente solo puede usar las
herramientas registradas aquí, y todas pasan por safety.safe_path().
"""

from __future__ import annotations

from .safety import safe_path, leer_texto, MAX_LINEAS_LECTURA


def leer_archivo(ruta: str, max_lineas: int = 200) -> str:
    """Lee un archivo del workspace y devuelve su contenido.

    Args:
        ruta: ruta relativa dentro del workspace.
        max_lineas: máximo de líneas a devolver.

    Returns:
        Contenido del archivo, o un mensaje de error legible si falla.
    """
    try:
        p = safe_path(ruta)
        max_l = min(int(max_lineas), MAX_LINEAS_LECTURA)
        return leer_texto(p, max_lineas=max_l)
    except PermissionError as e:
        return f"[PERMISO DENEGADO] {e}"
    except FileNotFoundError as e:
        return f"[NO EXISTE] {e}"
    except IsADirectoryError as e:
        return f"[ES DIRECTORIO] {e}"
    except Exception as e:
        return f"[ERROR] {type(e).__name__}: {e}"


# Registro de herramientas disponibles para el agente.
TOOLS: dict[str, dict] = {
    "leer_archivo": {
        "function": leer_archivo,
        "schema": {
            "type": "function",
            "function": {
                "name": "leer_archivo",
                "description": (
                    "Lee un archivo de texto del workspace. La ruta debe ser "
                    "relativa al workspace (por ejemplo 'prueba.txt'). "
                    "Devuelve hasta max_lineas lineas del archivo."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "ruta": {
                            "type": "string",
                            "description": "Ruta relativa del archivo dentro del workspace.",
                        },
                        "max_lineas": {
                            "type": "integer",
                            "description": "Maximo de lineas a devolver. Por defecto 200.",
                        },
                    },
                    "required": ["ruta"],
                },
            },
        },
    },
}


def schemas() -> list[dict]:
    """Devuelve la lista de schemas para pasar a la API de Groq."""
    return [t["schema"] for t in TOOLS.values()]


def ejecutar(nombre: str, argumentos: dict) -> str:
    """Ejecuta una herramienta por nombre con argumentos validados.

    Atrapa cualquier excepcion y devuelve un mensaje de error legible
    para que el modelo pueda responder al usuario en lugar de romperse.
    """
    if nombre not in TOOLS:
        return f"[ERROR] Herramienta desconocida: {nombre}"
    try:
        return TOOLS[nombre]["function"](**argumentos)
    except TypeError as e:
        return f"[ARGUMENTOS INVALIDOS] {e}"
    except Exception as e:
        return f"[ERROR] {type(e).__name__}: {e}"


if __name__ == "__main__":
    print("=== Prueba directa de leer_archivo ===")
    print(leer_archivo("prueba.txt"))
    print("\n=== Prueba de sandbox (debe bloquear) ===")
    print(leer_archivo("../.env"))
    print("\n=== Prueba de archivo inexistente ===")
    print(leer_archivo("no_existe.txt"))
