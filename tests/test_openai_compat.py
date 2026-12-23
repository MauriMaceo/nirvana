from __future__ import annotations

import sys
import types

import pytest

from nirvana.adapters.llm import openai_compat
from nirvana.adapters.llm.openai_compat import OpenAICompatChatModel
from nirvana.core.models import GenerationOptions, Message
from nirvana.core.prompt import CONTINUATION_PROMPT


def _chunk(content: str | None, finish_reason: str | None = None):
    return types.SimpleNamespace(
        choices=[
            types.SimpleNamespace(
                delta=types.SimpleNamespace(content=content),
                finish_reason=finish_reason,
            )
        ]
    )


class FakeStream:
    def __init__(self, chunks):
        self._iter = iter(chunks)
        self.closed = False

    def __iter__(self):
        return self

    def __next__(self):
        return next(self._iter)

    def close(self):
        self.closed = True


class FakeCompletions:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls: list[dict] = []

    def create(self, **kwargs):
        snapshot = dict(kwargs)
        snapshot["messages"] = [dict(m) for m in kwargs["messages"]]
        self.calls.append(snapshot)
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class FakeClient:
    def __init__(self, responses):
        self.chat = types.SimpleNamespace(
            completions=FakeCompletions(responses)
        )


def _model_with_responses(responses, **kwargs):
    model = OpenAICompatChatModel(**kwargs)
    client = FakeClient(responses)
    model._client = client
    return model, client


def test_get_client_usa_sdk_openai_con_base_url(monkeypatch):
    captured = {}

    class FakeOpenAI:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    fake_module = types.ModuleType("openai")
    fake_module.OpenAI = FakeOpenAI
    monkeypatch.setitem(sys.modules, "openai", fake_module)
    monkeypatch.setattr(openai_compat, "resolve_api_key", lambda s: "sk-test")
    monkeypatch.setattr(
        openai_compat,
        "resolve_base_url",
        lambda s: "http://localhost:11434/v1",
    )
    model = OpenAICompatChatModel(model="llama3.1", timeout=12)
    client = model._get_client()
    assert isinstance(client, FakeOpenAI)
    assert captured == {
        "api_key": "sk-test",
        "base_url": "http://localhost:11434/v1",
        "timeout": 12,
        "max_retries": 0,
    }
    assert model._get_client() is client


def test_get_client_local_sin_clave_usa_marcador(monkeypatch):
    captured = {}

    class FakeOpenAI:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    fake_module = types.ModuleType("openai")
    fake_module.OpenAI = FakeOpenAI
    monkeypatch.setitem(sys.modules, "openai", fake_module)
    monkeypatch.setattr(openai_compat, "resolve_api_key", lambda s: "")
    monkeypatch.setattr(
        openai_compat,
        "resolve_base_url",
        lambda s: "http://localhost:11434/v1",
    )
    model = OpenAICompatChatModel(model="llama3.1")
    model._get_client()
    assert captured["api_key"] == "not-needed"
    assert captured["base_url"] == "http://localhost:11434/v1"


def test_get_client_sin_clave_ni_base_url_falla(monkeypatch):
    monkeypatch.setattr(openai_compat, "resolve_api_key", lambda s: "")
    monkeypatch.setattr(openai_compat, "resolve_base_url", lambda s: "")
    model = OpenAICompatChatModel(model="gpt-4o-mini")
    with pytest.raises(RuntimeError, match="NIRVANA_OPENAI_API_KEY"):
        model._get_client()


def test_stream_emite_tokens_y_respeta_opciones():
    model, client = _model_with_responses(
        [FakeStream([_chunk("Hola "), _chunk("mundo", "stop")])],
        model="llama3.1",
        max_tokens=600,
        max_continuations=3,
    )
    salida = "".join(
        model.stream(
            [Message("user", "hola")],
            options=GenerationOptions(max_tokens=120, max_continuations=0),
        )
    )
    assert salida == "Hola mundo"
    call = client.chat.completions.calls[0]
    assert call["model"] == "llama3.1"
    assert call["messages"] == [{"role": "user", "content": "hola"}]
    assert call["max_tokens"] == 120
    assert call["stream"] is True
    assert call["reasoning_effort"] == "none"


def test_complete_devuelve_texto_completo():
    model, _ = _model_with_responses(
        [FakeStream([_chunk("uno "), _chunk("dos", "stop")])]
    )
    assert model.complete([Message("user", "hola")]) == "uno dos"


def test_autocontinuacion_al_cortar_por_length():
    model, client = _model_with_responses(
        [
            FakeStream([_chunk("parte1", "length")]),
            FakeStream([_chunk("parte2", "stop")]),
        ],
        max_tokens=100,
        max_continuations=2,
    )
    assert "".join(model.stream([Message("user", "hola")])) == "parte1parte2"
    assert len(client.chat.completions.calls) == 2
    segundo = client.chat.completions.calls[1]
    assert segundo["messages"][-2] == {"role": "assistant", "content": "parte1"}
    assert segundo["messages"][-1] == {
        "role": "user",
        "content": CONTINUATION_PROMPT,
    }


def test_limite_de_continuaciones_emite_aviso():
    model, client = _model_with_responses(
        [
            FakeStream([_chunk("corto", "length")]),
            FakeStream([_chunk("otro", "length")]),
        ],
        max_tokens=64,
        max_continuations=1,
    )
    salida = "".join(model.stream([Message("user", "hola")]))
    assert salida.startswith("cortootro")
    assert "[La respuesta se cortó" in salida
    assert len(client.chat.completions.calls) == 2


def test_reintenta_sin_reasoning_effort_si_el_modelo_no_lo_acepta():
    model, client = _model_with_responses(
        [
            ValueError("unsupported parameter: reasoning_effort"),
            FakeStream([_chunk("ok", "stop")]),
        ]
    )
    assert "".join(model.stream([Message("user", "hola")])) == "ok"
    calls = client.chat.completions.calls
    assert len(calls) == 2
    assert calls[0]["reasoning_effort"] == "none"
    assert "reasoning_effort" not in calls[1]


def test_error_de_api_se_propaga():
    model, _ = _model_with_responses([RuntimeError("api caída")])
    with pytest.raises(RuntimeError, match="api caída"):
        list(model.stream([Message("user", "hola")]))


def test_cancelacion_detiene_stream_y_lo_cierra():
    stream = FakeStream([_chunk("uno"), _chunk("dos", "stop")])
    model, _ = _model_with_responses([stream])
    generador = model.stream([Message("user", "hola")])
    assert next(generador) == "uno"
    model.request_cancel()
    assert list(generador) == []
    assert stream.closed is True
