from __future__ import annotations

import pytest

from artificial_nirvana.core.conversation import Conversation
from artificial_nirvana.core.models import AssistantProfile, Message


class FakeChatModel:
    def __init__(self, tokens: list[str] | None = None, error: Exception | None = None):
        self.tokens = tokens or ["Hola", ", soy ", "Nirvana."]
        self.error = error
        self.llamadas: list[list[Message]] = []

    def stream(self, messages):
        self.llamadas.append(list(messages))
        if self.error is not None:
            raise self.error
        for token in self.tokens:
            yield token

    def complete(self, messages) -> str:
        return "".join(self.stream(messages))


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
        def stream(self, messages):
            yield "parte "
            raise RuntimeError("se cortó")

    convo = Conversation(PartialModel(), AssistantProfile())
    with pytest.raises(RuntimeError):
        list(convo.stream_reply("hola"))
    assert [m.role for m in convo.history] == ["user", "assistant"]
    assert convo.history[1].content == "parte "
