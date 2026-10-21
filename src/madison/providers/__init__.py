"""Capa de enrutamiento de proveedores para Madison.

Expone una función única ask() que elige entre Groq (online) y Ollama
(local) según el parámetro provider. El resto de Madison no necesita
saber qué proveedor está detrás.
"""

from __future__ import annotations

from . import groq as _groq
from . import ollama as _ollama


def ask(
    prompt: str,
    provider: str = "auto",
    thinking: bool = False,
) -> str:
    """Envía un prompt al proveedor indicado y devuelve la respuesta.

    Args:
        prompt: texto del usuario.
        provider:
            "groq"  -> solo Groq (Qwen3.8 27B online).
            "local" -> solo Ollama (Qwen3 1.7B local).
            "auto"  -> intenta Groq; si falla, cae a local.
        thinking: solo tiene efecto en Groq. En local se fuerza a False
                  porque Qwen3 1.7B no completa el razonamiento en tiempo
                  razonable en este hardware.

    Returns:
        La respuesta del modelo como string.

    Raises:
        ValueError: si provider no es uno de los valores permitidos.
    """
    if provider == "groq":
        return _groq.chat(prompt, thinking=thinking)

    if provider == "local":
        return _ollama.chat(prompt, thinking=False)

    if provider == "auto":
        try:
            return _groq.chat(prompt, thinking=thinking)
        except Exception as e:
            print(
                f"[aviso] Groq fallo ({type(e).__name__}: {e}). "
                f"Usando modelo local."
            )
            return _ollama.chat(prompt, thinking=False)

    raise ValueError(
        f"Proveedor desconocido: {provider!r}. "
        "Usa 'groq', 'local' o 'auto'."
    )


if __name__ == "__main__":
    import sys

    pregunta = " ".join(sys.argv[1:]) or "Explica en una frase qué es un transistor"
    print(ask(pregunta))
