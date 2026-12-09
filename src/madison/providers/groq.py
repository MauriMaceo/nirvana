"""Cliente de Groq para Madison.

Provee una función `chat()` que envía un prompt o un historial de mensajes
a Groq y devuelve la respuesta como texto. La API key se carga desde el
archivo `.env` del proyecto (nunca desde el código).

Si la respuesta se corta por el límite de tokens de salida (el plan
gratuito de Groq permite 1000 OTPM), la función pide automáticamente al
modelo que continúe, hasta `max_continuaciones` veces, y concatena los
fragmentos en una sola respuesta.

Aplica un system prompt que estructura las respuestas en cascada:
primero lo esencial, luego opciones para profundizar.
"""

from __future__ import annotations

import os
import threading
from pathlib import Path

from dotenv import load_dotenv
from groq import Groq
from .prompts import SYSTEM_PROMPT, CONTINUATION_PROMPT

# Cargar variables desde el .env que vive en la raíz del proyecto.
# __file__ es src/madison/providers/groq.py
# parents[3] sube hasta ~/madison
_PROJECT_ROOT = Path(__file__).resolve().parents[3]
_ENV_PATH = _PROJECT_ROOT / ".env"
load_dotenv(dotenv_path=_ENV_PATH)

# Modelo por defecto para tareas técnicas.
DEFAULT_MODEL = "qwen/qwen3.8-27b"

# Configurables por variable de entorno.
# Default: 600 × 3 = hasta 1800 tokens por respuesta.
DEFAULT_MAX_TOKENS = int(os.getenv("MADISON_MAX_TOKENS", "600"))
DEFAULT_MAX_CONTINUACIONES = int(os.getenv("MADISON_MAX_CONT", "3"))

# System prompt que estructura las respuestas en cascada:
# 1. Explicación breve (idea fundamental)
# 2. Opciones concretas para profundizar
# 3. El usuario elige qué quiere detallar

# Instrucción para pedir continuación cuando la respuesta se corta.
# Se usa en el bucle de auto-continuación de `chat()`.


# Cliente único por proceso. Crear un Groq() en cada llamada abre un
# pool de conexiones nuevo (handshake TLS incluido), lo que añade cientos
# de ms al primer token en cada pregunta. Reutilizarlo mantiene la
# conexión caliente y es la mayor mejora de latencia en la capa online.
_client: Groq | None = None
_client_lock = threading.Lock()


def _get_client() -> Groq:
    """Devuelve el cliente de Groq cacheado (thread-safe)."""
    global _client
    if _client is None:
        with _client_lock:
            if _client is None:
                api_key = os.getenv("GROQ_API_KEY")
                if not api_key:
                    raise RuntimeError(
                        f"GROQ_API_KEY no está definida. "
                        f"Revisa el archivo {_ENV_PATH}."
                    )
                _client = Groq(api_key=api_key, timeout=60.0, max_retries=0)
    return _client


def _preparar_mensajes(
    prompt: str | None,
    messages: list[dict] | None,
) -> list[dict]:
    """Normaliza la entrada a una lista de mensajes OpenAI.

    Añade el SYSTEM_PROMPT al principio si no hay uno ya. Eso permite
    que el usuario (o el agente) inyecte su propio system prompt si lo
    necesita.
    """
    if messages is None:
        if prompt is None:
            raise ValueError("Debes pasar 'prompt' o 'messages'")
        msgs = [{"role": "user", "content": prompt}]
    else:
        # Copia defensiva: no mutamos la lista del llamador.
        msgs = [dict(m) for m in messages]

    if not any(m.get("role") == "system" for m in msgs):
        msgs.insert(0, {"role": "system", "content": SYSTEM_PROMPT})

    return msgs


def _llamar_groq(
    client: Groq,
    model: str,
    messages: list[dict],
    thinking: bool,
    max_tokens: int,
) -> tuple[str, str]:
    """Hace una sola llamada a Groq y devuelve (texto, finish_reason)."""
    kwargs = {
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
    }
    if not thinking:
        kwargs["reasoning_effort"] = "none"

    completion = client.chat.completions.create(**kwargs)
    choice = completion.choices[0]
    return (choice.message.content or "", choice.finish_reason or "")


def chat(
    prompt: str | None = None,
    messages: list[dict] | None = None,
    model: str = DEFAULT_MODEL,
    thinking: bool = False,
    max_tokens: int = DEFAULT_MAX_TOKENS,
    max_continuaciones: int = DEFAULT_MAX_CONTINUACIONES,
) -> str:
    """Envía un prompt o un historial y devuelve la respuesta completa.

    Args:
        prompt: texto del usuario (atajo para un solo mensaje).
        messages: lista de mensajes en formato OpenAI. Si se pasa,
                  tiene prioridad sobre `prompt`.
        model: identificador del modelo en Groq.
        thinking: si True, deja que el modelo razone (más lento).
        max_tokens: límite de tokens por llamada individual.
        max_continuaciones: cuántas veces pedir "continúa" si la
                            respuesta se corta por límite de tokens.

    Returns:
        La respuesta del modelo como string. Si tras agotar las
        continuaciones sigue cortada, incluye un aviso al final.
    """
    mensajes = _preparar_mensajes(prompt, messages)
    client = _get_client()

    texto_completo = ""
    finish_reason = ""

    for intento in range(max_continuaciones + 1):
        fragmento, finish_reason = _llamar_groq(
            client=client,
            model=model,
            messages=mensajes,
            thinking=thinking,
            max_tokens=max_tokens,
        )
        texto_completo += fragmento

        if finish_reason != "length":
            # Respuesta completa, no hay nada que continuar.
            return texto_completo

        if intento >= max_continuaciones:
            # Se agotaron las continuaciones y sigue cortada.
            break

        # Preparar la siguiente llamada: añadir el fragmento como
        # assistant y pedir continuación explícita.
        mensajes.append({"role": "assistant", "content": fragmento})
        mensajes.append({"role": "user", "content": CONTINUATION_PROMPT})

    texto_completo += (
        f"\n\n[⚠️ Respuesta cortada tras {max_continuaciones + 1} "
        f"llamadas de {max_tokens} tokens. "
        "Pide 'continúa' para seguir desde donde quedó.]"
    )
    return texto_completo

from collections.abc import Iterator


def chat_stream(
    prompt: str | None = None,
    messages: list[dict] | None = None,
    model: str = DEFAULT_MODEL,
    thinking: bool = False,
    max_tokens: int = DEFAULT_MAX_TOKENS,
    max_continuaciones: int = DEFAULT_MAX_CONTINUACIONES,
) -> Iterator[str]:
    """Como chat(), pero devuelve tokens a medida que llegan.

    Útil para mostrar la respuesta en la UI en tiempo real. Mantiene la
    auto-continuación: si la respuesta se corta, pide "continúa" y sigue
    emitiendo tokens del siguiente fragmento.

    Args:
        prompt, messages, model, thinking, max_tokens, max_continuaciones:
            mismos parámetros que chat().

    Yields:
        Fragmentos de texto (tokens o grupos de tokens) en orden.
    """
    mensajes = _preparar_mensajes(prompt, messages)
    client = _get_client()

    for intento in range(max_continuaciones + 1):
        kwargs = {
            "model": model,
            "messages": mensajes,
            "max_tokens": max_tokens,
            "stream": True,
        }
        if not thinking:
            kwargs["reasoning_effort"] = "none"

        stream = client.chat.completions.create(**kwargs)
        fragmento_actual = ""
        finish_reason = ""

        for chunk in stream:
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta.content
            if delta:
                fragmento_actual += delta
                yield delta
            if chunk.choices[0].finish_reason:
                finish_reason = chunk.choices[0].finish_reason

        if finish_reason != "length":
            return

        if intento >= max_continuaciones:
            yield (
                f"\n\n[⚠️ Respuesta cortada tras {max_continuaciones + 1} "
                f"llamadas de {max_tokens} tokens. Pide 'continúa' para seguir.]"
            )
            return

        mensajes.append({"role": "assistant", "content": fragmento_actual})
        mensajes.append({"role": "user", "content": CONTINUATION_PROMPT})

if __name__ == "__main__":
    import sys

    pregunta = " ".join(sys.argv[1:]) or "Explica en una frase qué es un transistor"
    print(chat(pregunta))
