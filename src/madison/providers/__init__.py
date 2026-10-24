"""Capa de enrutamiento de proveedores para Madison.

Expone una función única ask() que elige entre Groq (online) y Ollama
(local) según el parámetro provider. El resto de Madison no necesita
saber qué proveedor está detrás.
"""

from __future__ import annotations

from . import groq as _groq
from . import ollama as _ollama


def ask(
    prompt: str | None = None,
    messages: list[dict] | None = None,
    provider: str = "auto",
    thinking: bool = False,
) -> str:
    """Envía un prompt o un historial de mensajes al proveedor indicado.

    Args:
        prompt: texto del usuario (atajo para un solo mensaje).
        messages: lista de mensajes en formato OpenAI. Si se pasa,
                  tiene prioridad sobre `prompt`.
        provider: "groq", "local" o "auto".
        thinking: solo efecto en Groq. En local se fuerza a False.

    Returns:
        La respuesta del modelo como string.
    """
    if messages is None:
        if prompt is None:
            raise ValueError("Debes pasar 'prompt' o 'messages'")
        messages = [{"role": "user", "content": prompt}]

    if provider == "groq":
        return _groq.chat(messages=messages, thinking=thinking)

    if provider == "local":
        return _ollama.chat(messages=messages, thinking=False)

    if provider == "auto":
        try:
            return _groq.chat(messages=messages, thinking=thinking)
        except Exception as e:
            print(
                f"[aviso] Groq fallo ({type(e).__name__}: {e}). "
                f"Usando modelo local."
            )
            return _ollama.chat(messages=messages, thinking=False)

    raise ValueError(
        f"Proveedor desconocido: {provider!r}. "
        "Usa 'groq', 'local' o 'auto'."
    )
