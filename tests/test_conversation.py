from __future__ import annotations

import pytest

from nirvana.core.conversation import Conversation
from nirvana.core.models import AssistantProfile, LLMSettings, Message


class FakeChatModel:
    def __init__(self, tokens: list[str] | None = None, error: Exception | None = None):
        self.tokens = tokens or ["Hola", ", soy ", "Nirvana."]
        self.error = error
        self.llamadas: list[list[Message]] = []
        self.options = []

    def stream(self, messages, options=None):
        self.llamadas.append(list(messages))
        self.options.append(options)
        if self.error is not None:
            raise self.error
        for token in self.tokens:
            yield token

    def complete(self, messages, options=None) -> str:
        return "".join(self.stream(messages, options=options))


def test_stream_reply_uses_profile_and_records_history():
    model = FakeChatModel(["Hola, ", "¿qué tal?"])
    convo = Conversation(model, AssistantProfile(name="Aria"))
    salida = "".join(convo.stream_reply("  Hola  "))

    assert salida == "Hola, ¿qué tal?"
    assert [m.role for m in convo.history] == ["user", "assistant"]
    assert convo.history[0].content == "Hola"
    assert convo.history[1].content == "Hola, ¿qué tal?"
    assert "Eres Aria" in model.llamadas[0][0].content
    assert model.llamadas[0][1].content == "Hola"


def test_empty_prompt_does_nothing():
    model = FakeChatModel()
    convo = Conversation(model, AssistantProfile())
    assert list(convo.stream_reply("   ")) == []
    assert convo.history == []
    assert model.llamadas == []


def test_context_window_starts_with_user():
    model = FakeChatModel(["ok"])
    convo = Conversation(
        model, AssistantProfile(), max_history=20, max_context=5
    )
    for i in range(6):
        list(convo.stream_reply(f"pregunta {i}"))
    contexto = model.llamadas[-1]
    assert contexto[0].role == "system"
    assert contexto[1].role == "user"
    assert contexto[-1].role == "user"
    assert contexto[-1].content == "pregunta 5"
    assert len(contexto) <= 6


def test_error_before_tokens_rolls_back_user_message():
    model = FakeChatModel(error=RuntimeError("sin red"))
    convo = Conversation(model, AssistantProfile())
    with pytest.raises(RuntimeError):
        list(convo.stream_reply("hola"))
    assert convo.history == []


def test_partial_response_is_kept_when_stream_fails():
    class PartialModel(FakeChatModel):
        def stream(self, messages, options=None):
            yield "parte "
            raise RuntimeError("se cortó")

    convo = Conversation(PartialModel(), AssistantProfile())
    with pytest.raises(RuntimeError):
        list(convo.stream_reply("hola"))
    assert [m.role for m in convo.history] == ["user", "assistant"]
    assert convo.history[1].content == "parte "


def test_opinion_question_uses_quick_options_and_prompt():
    model = FakeChatModel(["Preferiría C, por su control."])
    convo = Conversation(
        model,
        AssistantProfile(),
        llm=LLMSettings(max_tokens=600, max_continuations=3),
    )
    list(
        convo.stream_reply(
            "¿Si pudieras elegir un lenguaje de programación cuál elegirías?"
        )
    )

    opciones = model.options[-1]
    assert opciones.max_tokens == 160
    assert opciones.max_continuations == 0
    prompt = model.llamadas[-1][0].content
    assert "respuesta rápida" in prompt
    assert "Opciones para profundizar" not in prompt


def test_detailed_request_keeps_full_limits():
    model = FakeChatModel(["Una explicación larga."])
    convo = Conversation(
        model,
        AssistantProfile(),
        llm=LLMSettings(max_tokens=600, max_continuations=3),
    )
    list(
        convo.stream_reply(
            "Explícame paso a paso cómo funciona un transistor bipolar."
        )
    )

    opciones = model.options[-1]
    assert opciones.max_tokens == 600
    assert opciones.max_continuations == 3
    prompt = model.llamadas[-1][0].content
    assert "respuesta detallada" in prompt
    assert "Opciones para profundizar" in prompt


def test_quick_reply_uses_shorter_context_window():
    model = FakeChatModel(["ok"])
    convo = Conversation(
        model, AssistantProfile(), max_history=20, max_context=10
    )
    for i in range(8):
        list(convo.stream_reply(f"pregunta {i}"))
    # La respuesta rápida no necesita todo el historial reciente.
    contexto = model.llamadas[-1]
    assert len(contexto) <= 7  # system + hasta 6 mensajes


def test_presupuesto_de_contexto_por_tokens_recorta_mas_antiguos():
    from nirvana.core.conversation import estimate_tokens

    model = FakeChatModel(["ok"])
    convo = Conversation(
        model,
        AssistantProfile(),
        max_history=20,
        max_context=10,
        max_context_tokens=450,
    )
    for i in range(8):
        list(convo.stream_reply(f"pregunta-{i} " + "x" * 180))

    contexto = model.llamadas[-1]
    mensajes = contexto[1:]
    assert mensajes, "el contexto no puede quedar vacío"
    assert mensajes[0].role == "user"
    assert mensajes[-1].content.startswith("pregunta-7 ")
    usuarios = [
        m.content.split()[0]
        for m in mensajes
        if m.role == "user"
    ]
    indices = [int(u.split("-")[1]) for u in usuarios]
    assert indices == sorted(indices)
    assert 0 not in indices
    total = estimate_tokens(contexto[0].content) + sum(
        estimate_tokens(m.content) for m in mensajes
    )
    assert total <= 450


def test_presupuesto_holgado_no_recorta_y_conserva_orden():
    model = FakeChatModel(["ok"])
    convo = Conversation(
        model,
        AssistantProfile(),
        max_history=20,
        max_context=10,
        max_context_tokens=6000,
    )
    for i in range(3):
        list(convo.stream_reply(f"pregunta-{i}"))

    contexto = model.llamadas[-1]
    assert [m.content for m in contexto[1:]] == [
        "pregunta-0",
        "ok",
        "pregunta-1",
        "ok",
        "pregunta-2",
    ]


def test_presupuesto_de_contexto_lee_variable_de_entorno(monkeypatch):
    monkeypatch.setenv("NIRVANA_LLM_CONTEXT_TOKENS", "1234")
    convo = Conversation(FakeChatModel(), AssistantProfile())
    assert convo._max_context_tokens == 1234


def test_config_context_tokens_default_y_override(monkeypatch):
    import nirvana.config as config

    monkeypatch.setattr(config, "load_environment", lambda: None)
    monkeypatch.delenv("NIRVANA_LLM_CONTEXT_TOKENS", raising=False)
    assert config.resolve_llm_context_tokens() == 6000
    monkeypatch.setenv("NIRVANA_LLM_CONTEXT_TOKENS", "900")
    assert config.resolve_llm_context_tokens() == 900
    monkeypatch.setenv("NIRVANA_LLM_CONTEXT_TOKENS", "-3")
    assert config.resolve_llm_context_tokens() == 6000
    monkeypatch.setenv("NIRVANA_LLM_CONTEXT_TOKENS", "muchos")
    assert config.resolve_llm_context_tokens() == 6000
