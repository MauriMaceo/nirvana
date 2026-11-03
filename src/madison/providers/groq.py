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

# Límite por llamada individual. 1000 es el máximo del plan gratuito.
DEFAULT_MAX_TOKENS = 1000

# Cuántas veces pedir "continúa" si la respuesta se corta.
# Con 2 continuaciones, la respuesta puede llegar a ~3000 tokens.
DEFAULT_MAX_CONTINUACIONES = 2

# System prompt que estructura las respuestas en cascada:
# 1. Explicación breve (idea fundamental)
# 2. Opciones concretas para profundizar
# 3. El usuario elige qué quiere detallar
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
# Se usa en el bucle de auto-continuación de `chat()`.
CONTINUATION_PROMPT = (
    "Continúa exactamente donde te quedaste, "
    "sin repetir nada de lo anterior y sin añadir preámbulos."
)


def _get_client() -> Groq:
    """Crea el cliente de Groq leyendo la clave del entorno."""
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise RuntimeError(
            f"GROQ_API_KEY no está definida. Revisa el archivo {_ENV_PATH}."
        )
    return Groq(api_key=api_key)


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


if __name__ == "__main__":
    import sys

    pregunta = " ".join(sys.argv[1:]) or "Explica en una frase qué es un transistor"
    print(chat(pregunta))
