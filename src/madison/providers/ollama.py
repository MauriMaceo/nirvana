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
    prompt: str,
    model: str = DEFAULT_MODEL,
    thinking: bool = False,
    max_tokens: int = 1024,
) -> str:
    """Envía un prompt al modelo local y devuelve la respuesta."""
    client = _get_client()

    try:
        response = client.chat(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            think=thinking,
            options={"num_predict": max_tokens},
        )
    except TypeError:
        # Fallback para versiones sin soporte nativo de `think`.
        prompt_final = prompt if thinking else f"/no_think {prompt}"
        response = client.chat(
            model=model,
            messages=[{"role": "user", "content": prompt_final}],
            options={"num_predict": max_tokens},
        )

    return response["message"]["content"] or ""


if __name__ == "__main__":
    import sys

    pregunta = " ".join(sys.argv[1:]) or "Explica en una frase qué es un transistor"
    print(chat(pregunta))
