"""Cliente de Groq para Madison.

Provee una función chat() que envía un prompt a Groq y devuelve la
respuesta como texto. La API key se carga desde el archivo .env del
proyecto (nunca desde el código).
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
from groq import Groq

# Cargar variables desde el .env que vive en la raíz del proyecto.
# __file__ es src/madison/providers/groq.py
# parents[3] sube hasta ~/madison
_PROJECT_ROOT = Path(__file__).resolve().parents[3]
_ENV_PATH = _PROJECT_ROOT / ".env"
load_dotenv(dotenv_path=_ENV_PATH)

# Modelo por defecto para tareas técnicas.
DEFAULT_MODEL = "qwen/qwen3.8-27b"


def _get_client() -> Groq:
    """Crea el cliente de Groq leyendo la clave del entorno."""
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise RuntimeError(
            f"GROQ_API_KEY no está definida. Revisa el archivo {_ENV_PATH}."
        )
    return Groq(api_key=api_key)


def chat(
    prompt: str | None = None,
    messages: list[dict] | None = None,
    model: str = DEFAULT_MODEL,
    thinking: bool = False,
    max_tokens: int = 500,
) -> str:
    """Envía un prompt o una lista de mensajes y devuelve la respuesta.

    Args:
        prompt: texto del usuario (atajo para un solo mensaje).
        messages: lista de mensajes en formato OpenAI. Si se pasa,
                  tiene prioridad sobre `prompt`.
        model: identificador del modelo en Groq.
        thinking: si True, deja que el modelo razone (más lento).
        max_tokens: límite de tokens de la respuesta.

    Returns:
        La respuesta del modelo como string.
    """
    if messages is None:
        if prompt is None:
            raise ValueError("Debes pasar 'prompt' o 'messages'")
        messages = [{"role": "user", "content": prompt}]

    client = _get_client()

    kwargs = {
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
    }
    if not thinking:
        kwargs["reasoning_effort"] = "none"

    completion = client.chat.completions.create(**kwargs)
    return completion.choices[0].message.content or ""


if __name__ == "__main__":
    # Prueba desde consola:
    #   PYTHONPATH=src python -m madison.providers.groq "tu pregunta"
    import sys

    pregunta = " ".join(sys.argv[1:]) or "Explica en una frase qué es un transistor"
    print(chat(pregunta))
