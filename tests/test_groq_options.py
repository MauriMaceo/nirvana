from __future__ import annotations

from artificial_nirvana.adapters.llm.groq import GroqChatModel
from artificial_nirvana.core.models import GenerationOptions, Message


class _Delta:
    def __init__(self, content: str) -> None:
        self.content = content


class _Choice:
    def __init__(self, content: str, finish_reason: str | None) -> None:
        self.delta = _Delta(content)
        self.finish_reason = finish_reason


class _Chunk:
    def __init__(self, content: str, finish_reason: str | None) -> None:
        self.choices = [_Choice(content, finish_reason)]


def _model(monkeypatch, respuestas):
    model = GroqChatModel(max_tokens=600, max_continuations=3)
    model._client = object()  # evita red y clave API real
    llamadas: list[int] = []

    def fake_create_stream(client, messages, max_tokens):
        llamadas.append(max_tokens)
        return respuestas.pop(0)

    monkeypatch.setattr(model, "_create_stream", fake_create_stream)
    return model, llamadas


def test_stream_honors_per_turn_options(monkeypatch):
    model, llamadas = _model(monkeypatch, [[_Chunk("hola", "stop")]])

    salida = "".join(
        model.stream(
            [Message("user", "hola")],
            options=GenerationOptions(max_tokens=120, max_continuations=0),
        )
    )

    assert salida == "hola"
    assert llamadas == [120]


def test_zero_continuations_stops_without_cut_note(monkeypatch):
    model, llamadas = _model(monkeypatch, [[_Chunk("corto", "length")]])

    salida = "".join(
        model.stream(
            [Message("user", "hola")],
            options=GenerationOptions(max_tokens=64, max_continuations=0),
        )
    )

    assert salida == "corto"
    assert len(llamadas) == 1
    assert "[La respuesta se cortó" not in salida


def test_without_options_uses_adapter_defaults(monkeypatch):
    model, llamadas = _model(monkeypatch, [[_Chunk("ok", "stop")]])

    assert "".join(model.stream([Message("user", "hola")])) == "ok"
    assert llamadas == [600]


def test_complete_forwards_options(monkeypatch):
    model, llamadas = _model(monkeypatch, [[_Chunk("ok", "stop")]])

    assert (
        model.complete(
            [Message("user", "hola")],
            options=GenerationOptions(max_tokens=90, max_continuations=0),
        )
        == "ok"
    )
    assert llamadas == [90]
