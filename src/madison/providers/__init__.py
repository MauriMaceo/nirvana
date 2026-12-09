"""Capa de enrutamiento de proveedores para Madison.

Expone una función única ask() (respuesta completa) y ask_stream() (tokens
en vivo). El resto de Madison no necesita saber qué proveedor está detrás:
Groq (online), Ollama (local) o auto (Groq con caída a local).

Para añadir un proveedor nuevo basta con que ofrezca `chat` y, si puede,
`chat_stream` con la misma interfaz.
"""

from __future__ import annotations

from collections.abc import Iterator

from . import groq as _groq
from . import ollama as _ollama


def _normalizar_mensajes(
    prompt: str | None,
    messages: list[dict] | None,
) -> list[dict]:
    if messages is not None:
        return messages
    if prompt is None:
        raise ValueError("Debes pasar 'prompt' o 'messages'")
    return [{"role": "user", "content": prompt}]


def _avisar_fallo(exc: Exception) -> None:
    print(
        f"[aviso] Groq falló ({type(exc).__name__}: {exc}). "
        f"Usando modelo local."
    )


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
    messages = _normalizar_mensajes(prompt, messages)

    if provider == "groq":
        return _groq.chat(messages=messages, thinking=thinking)

    if provider == "local":
        return _ollama.chat(messages=messages, thinking=False)

    if provider == "auto":
        try:
            return _groq.chat(messages=messages, thinking=thinking)
        except Exception as e:
            _avisar_fallo(e)
            return _ollama.chat(messages=messages, thinking=False)

    raise ValueError(
        f"Proveedor desconocido: {provider!r}. "
        "Usa 'groq', 'local' o 'auto'."
    )


def ask_stream(
    prompt: str | None = None,
    messages: list[dict] | None = None,
    provider: str = "auto",
    thinking: bool = False,
) -> Iterator[str]:
    """Como ask(), pero emite tokens/chunks a medida que llegan.

    En "auto" intenta Groq en streaming y, si falla antes de emitir el
    primer token, cae a Ollama local (también en streaming). Si falla a
    mitad del stream, propaga el error: ya no se puede reiniciar limpio.
    """
    messages = _normalizar_mensajes(prompt, messages)

    if provider == "groq":
        yield from _groq.chat_stream(messages=messages, thinking=thinking)
        return

    if provider == "local":
        yield from _ollama.chat_stream(messages=messages, thinking=False)
        return

    if provider == "auto":
        emitido = False
        try:
            for token in _groq.chat_stream(messages=messages, thinking=thinking):
                emitido = True
                yield token
            return
        except Exception as e:
            if emitido:
                raise
            _avisar_fallo(e)
            yield from _ollama.chat_stream(messages=messages, thinking=False)
            return

    raise ValueError(
        f"Proveedor desconocido: {provider!r}. "
        "Usa 'groq', 'local' o 'auto'."
    )
