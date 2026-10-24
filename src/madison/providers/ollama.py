"""Cliente de Ollama para Madison.

Provee una función chat() que envía un prompt al modelo local en Ollama
y devuelve la respuesta como texto. Misma interfaz que providers/groq.py
para que el resto de Madison no sepa qué proveedor está usando.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
from ollama import Client

_PROJECT_ROOT = Path(__file__).resolve().parents[3]
_ENV_PATH = _PROJECT_ROOT / ".env"
load_dotenv(dotenv_path=_ENV_PATH)

DEFAULT_MODEL = "qwen3:1.7b"
DEFAULT_HOST = os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434")


def _get_client() -> Client:
    """Crea el cliente de Ollama apuntando al host configurado."""
    return Client(host=DEFAULT_HOST)


def chat(
    prompt: str | None = None,
    messages: list[dict] | None = None,
    model: str = DEFAULT_MODEL,
    thinking: bool = False,
    max_tokens: int = 1024,
) -> str:
    """Envía un prompt o una lista de mensajes al modelo local.

    Args:
        prompt: texto del usuario (atajo para un solo mensaje).
        messages: lista de mensajes en formato OpenAI. Si se pasa,
                  tiene prioridad sobre `prompt`.
        model: identificador del modelo en Ollama.
        thinking: si True, activa el razonamiento (no viable en este HW).
        max_tokens: límite de tokens de la respuesta.

    Returns:
        La respuesta del modelo como string.
    """
    if messages is None:
        if prompt is None:
            raise ValueError("Debes pasar 'prompt' o 'messages'")
        messages = [{"role": "user", "content": prompt}]

    client = _get_client()

    try:
        response = client.chat(
            model=model,
            messages=messages,
            think=thinking,
            options={"num_predict": max_tokens},
        )
    except TypeError:
        # Fallback para versiones sin soporte nativo de `think`.
        if not thinking:
            messages = [dict(m) for m in messages]
            for m in reversed(messages):
                if m.get("role") == "user":
                    m["content"] = f"/no_think {m['content']}"
                    break
        response = client.chat(
            model=model,
            messages=messages,
            options={"num_predict": max_tokens},
        )

    return response["message"]["content"] or ""


if __name__ == "__main__":
    import sys

    pregunta = " ".join(sys.argv[1:]) or "Explica en una frase qué es un transistor"
    print(chat(pregunta))
