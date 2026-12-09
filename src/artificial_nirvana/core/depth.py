"""Clasificación de la profundidad esperada de una respuesta.

Este módulo vive en el núcleo y no conoce ningún proveedor: decide, a
partir del texto del usuario, si conviene una respuesta rápida, normal o
detallada. El resultado se usa para dos cosas independientes del API:

- elegir el estilo del *system prompt* (``build_system_prompt``), y
- limitar los tokens y las continuaciones del turno (``generation_options``).
"""

from __future__ import annotations

import unicodedata
from enum import Enum

from .models import GenerationOptions


class ResponseDepth(str, Enum):
    """Profundidad de la respuesta para el turno actual."""

    QUICK = "quick"
    NORMAL = "normal"
    DEEP = "deep"


# Límites por turno. Son topes, no objetivos: si la configuración del
# usuario ya es más baja, se respeta la configuración.
QUICK_MAX_TOKENS = 160
NORMAL_MAX_TOKENS = 400
QUICK_CONTEXT_MESSAGES = 6

# Peticiones que piden explícitamente desarrollo.
_DEEP_MARKERS = (
    "explica ",
    "explicame",
    "explicar",
    "en detalle",
    "detallad",
    "paso a paso",
    "demuestra",
    "demostrar",
    "resuelve",
    "resolver",
    "calcula",
    "calcular",
    "disena",
    "disenar",
    "implementa",
    "implementar",
    "compara",
    "comparar",
    "comparacion",
    "ventajas y desventajas",
    "diferencias entre",
    "tutorial",
    "guia completa",
    "codigo completo",
    "haz un programa",
    "escribe un programa",
    "analiza",
    "analizar",
    "explain",
    "in detail",
    "step by step",
    "walk me through",
    "derive",
    "prove",
    "design",
    "implement",
    "compare",
    "differences between",
)

# Temas que, aunque la pregunta sea corta, se benefician de algo de
# contexto (2-5 frases) en lugar de una respuesta telegráfica.
_TECH_MARKERS = (
    "codigo",
    "programa",
    "programacion",
    "algoritmo",
    "circuito",
    "electronica",
    "integral",
    "derivada",
    "matriz",
    "ecuacion",
    "algebra",
    "fisica",
    "microcontrolador",
    "arduino",
    "fpga",
    "kicad",
    "transistor",
    "debug",
    "no funciona",
    "code",
    "algorithm",
    "circuit",
    "equation",
    "physics",
    "como funciona",
    "how does",
    "how do",
)

# Saludos, agradecimientos, opiniones, hipotéticos y preguntas de sí/no.
# Estas señales pueden mantener la respuesta corta aunque el tema sea
# técnico ("¿cuál es tu lenguaje favorito?").
_STRONG_QUICK_MARKERS = (
    "hola",
    "buenas",
    "buenos dias",
    "buenas tardes",
    "buenas noches",
    "que tal",
    "hello",
    "hi",
    "gracias",
    "thanks",
    "thank you",
    "cual elegirias",
    "cual prefieres",
    "que opinas",
    "que piensas",
    "que te parece",
    "te gusta",
    "te gustan",
    "prefieres",
    "favorito",
    "favorita",
    "si pudieras",
    "si tuvieras",
    "si pudiera",
    "si tuviera",
    "would you choose",
    "which do you prefer",
    "what do you think",
    "do you like",
    "your favorite",
    "como estas",
    "como te va",
    "que haces",
    "cuentame un chiste",
    "cuentame un cuento",
)

# Fórmulas de petición: por sí solas no implican una respuesta corta si
# el tema es técnico ("¿puedes ayudarme con este circuito?").
_WEAK_QUICK_MARKERS = (
    "puedes",
    "sabes",
    "tienes",
    "eres",
    "can you",
    "do you",
    "are you",
)


def _normalize(text: str) -> str:
    lowered = text.casefold()
    decomposed = unicodedata.normalize("NFD", lowered)
    return "".join(c for c in decomposed if unicodedata.category(c) != "Mn")


def _has_any(text: str, markers: tuple[str, ...]) -> bool:
    return any(marker in text for marker in markers)


def _at_least(depth: ResponseDepth, minimum: ResponseDepth) -> ResponseDepth:
    order = (ResponseDepth.QUICK, ResponseDepth.NORMAL, ResponseDepth.DEEP)
    return order[max(order.index(depth), order.index(minimum))]


def classify_depth(user_text: str) -> ResponseDepth:
    """Devuelve la profundidad adecuada para ``user_text``.

    La heurística es deliberadamente conservadora: ante la duda responde
    breve, porque es más fácil pedir "continúa" que interrumpir una
    respuesta larga que no hacía falta.
    """
    text = _normalize(user_text or "")
    words = text.split()
    count = len(words)
    questions = text.count("?")
    if questions == 0 and "¿" in text:
        questions = 1

    deep = _has_any(text, _DEEP_MARKERS)
    tech = _has_any(text, _TECH_MARKERS)
    strong_quick = _has_any(text, _STRONG_QUICK_MARKERS)
    weak_quick = _has_any(text, _WEAK_QUICK_MARKERS)

    if count <= 14:
        depth = ResponseDepth.QUICK
    elif count <= 34:
        depth = ResponseDepth.NORMAL
    else:
        depth = ResponseDepth.DEEP

    if questions >= 2:
        depth = _at_least(depth, ResponseDepth.NORMAL)
    if questions >= 3 or count >= 48:
        depth = ResponseDepth.DEEP

    # Un tema técnico corto merece algo de explicación, salvo que la
    # pregunta sea claramente una opinión o un saludo.
    if tech and not strong_quick:
        depth = _at_least(depth, ResponseDepth.NORMAL)

    # Preguntar "por qué" pide una razón, no solo un dato.
    if _has_any(text, ("por que", "why")) and not strong_quick:
        depth = _at_least(depth, ResponseDepth.NORMAL)

    # Una opinión o un saludo corto se responde breve aunque mencione
    # programación, electrónica, etc.
    if strong_quick and count <= 28 and not deep:
        depth = ResponseDepth.QUICK
    elif weak_quick and not tech and count <= 20 and not deep:
        depth = ResponseDepth.QUICK

    if deep:
        depth = ResponseDepth.DEEP

    return depth


def context_limit(depth: ResponseDepth, max_context: int) -> int:
    """Ventana de historial para el turno: más corta si la respuesta es rápida."""
    if depth is ResponseDepth.QUICK:
        return max(2, min(max_context, QUICK_CONTEXT_MESSAGES))
    return max(2, max_context)


def generation_options(
    depth: ResponseDepth,
    *,
    max_tokens: int,
    max_continuations: int,
) -> GenerationOptions:
    """Opciones de generación coherentes con la profundidad elegida."""
    if depth is ResponseDepth.QUICK:
        return GenerationOptions(
            max_tokens=min(max_tokens, QUICK_MAX_TOKENS),
            max_continuations=0,
        )
    if depth is ResponseDepth.NORMAL:
        return GenerationOptions(
            max_tokens=min(max_tokens, NORMAL_MAX_TOKENS),
            max_continuations=min(max_continuations, 1),
        )
    return GenerationOptions(
        max_tokens=max_tokens,
        max_continuations=max_continuations,
    )
