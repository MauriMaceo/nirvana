from __future__ import annotations

import pytest

from artificial_nirvana.core.depth import (
    ResponseDepth,
    classify_depth,
    context_limit,
    generation_options,
)
from artificial_nirvana.core.models import AssistantProfile
from artificial_nirvana.core.prompt import build_system_prompt


@pytest.mark.parametrize(
    "texto",
    [
        "¿Si pudieras elegir un lenguaje de programación cuál elegirías?",
        "¿Cuál es tu lenguaje de programación favorito?",
        "¿Qué prefieres, Python o C?",
        "Hola, ¿cómo estás?",
        "Cuéntame un chiste",
        "Gracias, muy amable",
        "What do you think about Rust?",
    ],
)
def test_quick_questions(texto: str):
    assert classify_depth(texto) is ResponseDepth.QUICK


@pytest.mark.parametrize(
    "texto",
    [
        "¿Qué es una derivada?",
        "¿Cómo funciona un transistor?",
        "¿Puedes ayudarme con este circuito que no funciona?",
        "¿Por qué el cielo es azul?",
        "Necesito una explicación sencilla de qué es un FPGA",
    ],
)
def test_normal_questions(texto: str):
    assert classify_depth(texto) is ResponseDepth.NORMAL


@pytest.mark.parametrize(
    "texto",
    [
        "Explícame paso a paso cómo funciona un transistor bipolar.",
        "¿Puedes explicarme en detalle la diferencia entre un MOSFET y un BJT?",
        "Diseña un programa completo en Python para leer un sensor por UART.",
        "Resuelve la integral de x al cuadrado entre cero y uno.",
        (
            "Quiero entender bien cómo se calcula la transformada de Fourier, "
            "qué significa cada término, cómo se interpreta el espectro y "
            "cuáles son sus aplicaciones prácticas en el procesamiento de "
            "señales de audio y en telecomunicaciones."
        ),
    ],
)
def test_deep_questions(texto: str):
    assert classify_depth(texto) is ResponseDepth.DEEP


def test_quick_options_are_tight():
    opciones = generation_options(
        ResponseDepth.QUICK, max_tokens=600, max_continuations=3
    )
    assert opciones.max_tokens == 160
    assert opciones.max_continuations == 0


def test_normal_options_are_middle_ground():
    opciones = generation_options(
        ResponseDepth.NORMAL, max_tokens=600, max_continuations=3
    )
    assert opciones.max_tokens == 400
    assert opciones.max_continuations == 1


def test_deep_options_respect_configuration():
    opciones = generation_options(
        ResponseDepth.DEEP, max_tokens=600, max_continuations=3
    )
    assert opciones.max_tokens == 600
    assert opciones.max_continuations == 3


def test_options_never_exceed_configured_tokens():
    opciones = generation_options(
        ResponseDepth.QUICK, max_tokens=80, max_continuations=0
    )
    assert opciones.max_tokens == 80


def test_context_limit_shrinks_for_quick_replies():
    assert context_limit(ResponseDepth.QUICK, 10) == 6
    assert context_limit(ResponseDepth.NORMAL, 10) == 10
    assert context_limit(ResponseDepth.QUICK, 4) == 4


def test_prompt_style_matches_depth():
    profile = AssistantProfile(name="Aria")
    quick = build_system_prompt(profile, ResponseDepth.QUICK)
    normal = build_system_prompt(profile, ResponseDepth.NORMAL)
    deep = build_system_prompt(profile, ResponseDepth.DEEP)

    assert "respuesta rápida" in quick
    assert "respuesta normal" in normal
    assert "respuesta detallada" in deep

    assert "Opciones para profundizar" not in quick
    assert "Opciones para profundizar" not in normal
    assert "Opciones para profundizar" in deep

    # La versión rápida debe ser también más corta (menos prefill).
    assert len(quick) < len(deep)
