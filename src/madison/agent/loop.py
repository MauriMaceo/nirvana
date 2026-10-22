"""Bucle del agente: razonar -> herramienta -> responder.

Un solo turno del usuario puede requerir varias rondas de tool calls.
Se limita a max_rondas para evitar bucles infinitos.
"""

from __future__ import annotations

import json

from ..providers.groq import _get_client, DEFAULT_MODEL
from . import tools as _tools


MAX_RONDAS = 4
MAX_TOKENS_RESPUESTA = 500  # límite por llamada para no exceder el OTPM de Groq


def run(prompt: str, max_rondas: int = MAX_RONDAS) -> str:
    """Ejecuta el bucle del agente y devuelve la respuesta final."""
    client = _get_client()
    mensajes: list[dict] = [{"role": "user", "content": prompt}]
    schemas = _tools.schemas()

    for ronda in range(1, max_rondas + 1):
        resp = client.chat.completions.create(
            model=DEFAULT_MODEL,
            messages=mensajes,
            tools=schemas,
            tool_choice="auto",
            reasoning_effort="none",
            max_tokens=MAX_TOKENS_RESPUESTA,
        )
        msg = resp.choices[0].message

        if not getattr(msg, "tool_calls", None):
            return msg.content or ""

        mensajes.append({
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
            mensajes.append({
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
