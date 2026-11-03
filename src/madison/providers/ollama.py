"""Cliente de Ollama para Madison.

Provee una función chat() que envía un prompt o un historial de mensajes
al modelo local en Ollama y devuelve la respuesta como texto. Misma
interfaz que providers/groq.py para que el resto de Madison no sepa qué
proveedor está usando.

Aplica el mismo SYSTEM_PROMPT que Groq (respuestas en cascada: breve +
opciones para profundizar) y auto-continuación si la respuesta se corta
por num_predict.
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
DEFAULT_MAX_TOKENS = 1024
DEFAULT_MAX_CONTINUACIONES = 2

# System prompt que estructura las respuestas en cascada.
# Duplicado de groq.py por ahora; considerar extraer a providers/prompts.py
# en el futuro para no mantener dos copias.
SYSTEM_PROMPT = """Eres Madison, un asistente técnico para estudiantes.

Cuando el usuario pregunte sobre un concepto complejo o técnico, responde
SIEMPRE en este formato:

1. **Explicación breve** (máximo 3-4 frases): la idea fundamental, sin
   fórmulas ni detalles innecesarios.
2. **Opciones para profundizar**: 2-3 preguntas cortas, numeradas, que el
   usuario pueda elegir para ir a lo específico.

NO des una respuesta exhaustiva en el primer mensaje. El objetivo es que el
usuario entienda lo esencial y luego elija qué profundizar.

Ejemplo para "¿qué es una serie de Fourier?":

"Una serie de Fourier es una forma de representar funciones periódicas
complejas como suma de senos y cosenos simples. Es la base del análisis
de señales.

¿Quieres profundizar en:
1. La fórmula matemática y qué significa cada término
2. Cómo se usa en electrónica (filtros, espectro)
3. Un ejemplo paso a paso con una onda cuadrada"
"""

# Instrucción para pedir continuación cuando la respuesta se corta.
CONTINUATION_PROMPT = (
    "Continúa exactamente donde te quedaste, "
    "sin repetir nada de lo anterior y sin añadir preámbulos."
)


def _get_client() -> Client:
    """Crea el cliente de Ollama apuntando al host configurado."""
    return Client(host=DEFAULT_HOST)


def _preparar_mensajes(
    prompt: str | None,
    messages: list[dict] | None,
) -> list[dict]:
    """Normaliza la entrada y añade el SYSTEM_PROMPT si no existe.

    Si el llamador ya inyectó un system prompt propio, se respeta.
    """
    if messages is None:
        if prompt is None:
            raise ValueError("Debes pasar 'prompt' o 'messages'")
        msgs = [{"role": "user", "content": prompt}]
    else:
        msgs = [dict(m) for m in messages]

    if not any(m.get("role") == "system" for m in msgs):
        msgs.insert(0, {"role": "system", "content": SYSTEM_PROMPT})

    return msgs


def _llamar_ollama(
    client: Client,
    model: str,
    messages: list[dict],
    thinking: bool,
    max_tokens: int,
) -> tuple[str, str]:
    """Hace una llamada a Ollama y devuelve (texto, done_reason)."""
    try:
        response = client.chat(
            model=model,
            messages=messages,
            think=thinking,
            options={"num_predict": max_tokens},
        )
    except TypeError:
        # Fallback para versiones sin soporte nativo de `think`.
        msgs = [dict(m) for m in messages]
        if not thinking:
            for m in reversed(msgs):
                if m.get("role") == "user":
                    m["content"] = f"/no_think {m['content']}"
                    break
        response = client.chat(
            model=model,
            messages=msgs,
            options={"num_predict": max_tokens},
        )

    texto = response["message"]["content"] or ""
    done_reason = getattr(response, "done_reason", "stop") or "stop"
    return (texto, done_reason)


def chat(
    prompt: str | None = None,
    messages: list[dict] | None = None,
    model: str = DEFAULT_MODEL,
    thinking: bool = False,
    max_tokens: int = DEFAULT_MAX_TOKENS,
    max_continuaciones: int = DEFAULT_MAX_CONTINUACIONES,
) -> str:
    """Envía un prompt o historial al modelo local.

    Args:
        prompt: texto del usuario (atajo para un solo mensaje).
        messages: lista de mensajes en formato OpenAI. Si se pasa,
                  tiene prioridad sobre `prompt`.
        model: identificador del modelo en Ollama.
        thinking: si True, activa el razonamiento (no viable en este HW).
        max_tokens: límite de tokens por llamada individual.
        max_continuaciones: cuántas veces pedir "continúa" si la
                            respuesta se corta por num_predict.

    Returns:
        La respuesta del modelo como string. Si tras agotar las
        continuaciones sigue cortada, incluye un aviso al final.
    """
    msgs = _preparar_mensajes(prompt, messages)
    client = _get_client()

    texto_completo = ""
    done_reason = ""

    for intento in range(max_continuaciones + 1):
        fragmento, done_reason = _llamar_ollama(
            client=client,
            model=model,
            messages=msgs,
            thinking=thinking,
            max_tokens=max_tokens,
        )
        texto_completo += fragmento

        if done_reason != "length":
            # Respuesta completa.
            return texto_completo

        if intento >= max_continuaciones:
            # Se agotaron las continuaciones y sigue cortada.
            break

        # Preparar la siguiente llamada.
        msgs.append({"role": "assistant", "content": fragmento})
        msgs.append({"role": "user", "content": CONTINUATION_PROMPT})

    texto_completo += (
        f"\n\n[⚠️ Respuesta cortada tras {max_continuaciones + 1} "
        f"llamadas de {max_tokens} tokens. Pide 'continúa' para seguir.]"
    )
    return texto_completo


if __name__ == "__main__":
    import sys

    pregunta = " ".join(sys.argv[1:]) or "Explica en una frase qué es un transistor"
    print(chat(pregunta))
