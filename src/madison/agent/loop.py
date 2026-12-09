"""Bucle del agente: razonar -> herramienta -> responder.

Un solo turno del usuario puede requerir varias rondas de tool calls.
Se limita a max_rondas para evitar bucles infinitos.
"""

from __future__ import annotations

import json
import os

from ..providers.groq import _get_client, _preparar_mensajes, DEFAULT_MODEL
from . import tools as _tools


MAX_RONDAS = 4
MAX_TOKENS_RESPUESTA = int(os.getenv("MADISON_MAX_TOKENS", "600"))


def run(
    prompt: str | None = None,
    messages: list[dict] | None = None,
    max_rondas: int = MAX_RONDAS,
) -> str:
    """Ejecuta el bucle del agente y devuelve la respuesta final.

    Args:
        prompt: texto del usuario (atajo para un solo mensaje).
        messages: historial en formato OpenAI. Si se pasa, tiene
                  prioridad sobre `prompt`. El historial se respeta
                  pero NO se modifica (se trabaja sobre una copia).
        max_rondas: límite de iteraciones del bucle.

    Returns:
        Respuesta final del modelo como texto.
    """
    if messages is None:
        if prompt is None:
            raise ValueError("Debes pasar 'prompt' o 'messages'")
        messages = [{"role": "user", "content": prompt}]
    else:
        messages = [dict(m) for m in messages]

    # El agente también necesita el SYSTEM_PROMPT (persona, formato en
    # cascada y reglas de ecuaciones). Antes no se añadía y el modelo
    # respondía sin contexto de rol, lo que hacía que el agente
    # "no funcionara bien".
    messages = _preparar_mensajes(None, messages)

    client = _get_client()
    schemas = _tools.schemas()

    for ronda in range(1, max_rondas + 1):
        resp = client.chat.completions.create(
            model=DEFAULT_MODEL,
            messages=messages,
            tools=schemas,
            tool_choice="auto",
            reasoning_effort="none",
            max_tokens=MAX_TOKENS_RESPUESTA,
        )
        msg = resp.choices[0].message

        if not getattr(msg, "tool_calls", None):
            texto = msg.content or ""
            if resp.choices[0].finish_reason == "length":
                texto += (
            "\n\n[⚠️ Respuesta cortada por el límite de tokens. "
            "Pide 'continúa' para seguir.]")
            return texto

        messages.append({
            "role": "assistant",
            "content": msg.content or "",
            "tool_calls": [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": tc.function.name,
                        "arguments": tc.function.arguments,
                    },
                }
                for tc in msg.tool_calls
            ],
        })

        for tc in msg.tool_calls:
            nombre = tc.function.name
            try:
                args = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {}
            resultado = _tools.ejecutar(nombre, args)
            print(f"[ronda {ronda}] {nombre}({args}) -> {str(resultado)[:80]!r}")
            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": str(resultado),
            })

    return (
        f"[LIMITE DE RONDAS ALCANZADO] No se obtuvo respuesta final tras "
        f"{max_rondas} iteraciones."
    )


if __name__ == "__main__":
    import sys

    pregunta = (
        " ".join(sys.argv[1:])
        or "Lee el archivo prueba.txt y dime que contiene"
    )
    print("\n=== Pregunta ===")
    print(pregunta)
    print("\n=== Respuesta ===")
    print(run(pregunta))
