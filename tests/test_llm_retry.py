from __future__ import annotations

import time
import types
from datetime import datetime, timezone

import pytest

from nirvana.adapters.llm.groq import GroqChatModel
from nirvana.adapters.llm.openai_compat import OpenAICompatChatModel
from nirvana.adapters.llm.retry import parse_retry_after
from nirvana.core.models import Message


class ApiError(Exception):
    def __init__(
        self,
        message: str,
        status_code: int | None = None,
        headers: dict | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.response = types.SimpleNamespace(
            status_code=status_code,
            headers=headers or {},
        )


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
    def __init__(self, items):
        self._items = list(items)
        self.closed = False

    def __iter__(self):
        for item in self._items:
            if isinstance(item, Exception):
                raise item
            yield item

    def close(self):
        self.closed = True


class FakeCompletions:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls: list[dict] = []

    def create(self, **kwargs):
        self.calls.append(dict(kwargs))
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class FakeClient:
    def __init__(self, responses):
        self.chat = types.SimpleNamespace(completions=FakeCompletions(responses))


@pytest.fixture
def sleeps(monkeypatch):
    delays: list[float] = []
    monkeypatch.setattr(time, "sleep", lambda seconds: delays.append(seconds))
    return delays


@pytest.mark.parametrize("adapter", [GroqChatModel, OpenAICompatChatModel])
def test_429_reintenta_con_backoff_1_2_4_y_max_tres(adapter, sleeps):
    model = adapter(model="m")
    client = FakeClient(
        [
            ApiError("rate", 429),
            ApiError("rate", 429),
            ApiError("rate", 429),
            ApiError("rate", 429),
        ]
    )
    model._client = client
    with pytest.raises(ApiError):
        list(model.stream([Message("user", "hola")]))
    assert sleeps == [1.0, 2.0, 4.0]
    assert len(client.chat.completions.calls) == 4


@pytest.mark.parametrize("adapter", [GroqChatModel, OpenAICompatChatModel])
def test_5xx_reintenta_1_2_y_max_dos(adapter, sleeps):
    model = adapter(model="m")
    client = FakeClient(
        [
            ApiError("server", 503),
            ApiError("server", 500),
            ApiError("server", 502),
        ]
    )
    model._client = client
    with pytest.raises(ApiError):
        list(model.stream([Message("user", "hola")]))
    assert sleeps == [1.0, 2.0]
    assert len(client.chat.completions.calls) == 3


@pytest.mark.parametrize("adapter", [GroqChatModel, OpenAICompatChatModel])
def test_respeta_retry_after_en_segundos(adapter, sleeps):
    model = adapter(model="m")
    client = FakeClient(
        [
            ApiError("rate", 429, {"Retry-After": "7"}),
            FakeStream([_chunk("ok", "stop")]),
        ]
    )
    model._client = client
    assert "".join(model.stream([Message("user", "hola")])) == "ok"
    assert sleeps == [7.0]


@pytest.mark.parametrize("adapter", [GroqChatModel, OpenAICompatChatModel])
def test_retry_after_invalido_usa_backoff(adapter, sleeps):
    model = adapter(model="m")
    client = FakeClient(
        [
            ApiError("rate", 429, {"retry-after": "mañana"}),
            FakeStream([_chunk("ok", "stop")]),
        ]
    )
    model._client = client
    assert "".join(model.stream([Message("user", "hola")])) == "ok"
    assert sleeps == [1.0]


def test_parse_retry_after_fecha_http():
    now = datetime(2026, 12, 23, 12, 0, 0, tzinfo=timezone.utc)
    value = "Wed, 23 Dec 2026 12:00:05 GMT"
    assert parse_retry_after(value, now=now) == 5.0
    assert parse_retry_after("0", now=now) == 0.0
    assert parse_retry_after("basura", now=now) is None


@pytest.mark.parametrize("adapter", [GroqChatModel, OpenAICompatChatModel])
def test_reintenta_antes_del_primer_token_si_falla_la_iteracion(
    adapter, sleeps
):
    model = adapter(model="m")
    client = FakeClient(
        [
            FakeStream([ApiError("rate", 429)]),
            FakeStream([_chunk("ok", "stop")]),
        ]
    )
    model._client = client
    assert "".join(model.stream([Message("user", "hola")])) == "ok"
    assert sleeps == [1.0]
    assert len(client.chat.completions.calls) == 2


@pytest.mark.parametrize("adapter", [GroqChatModel, OpenAICompatChatModel])
def test_no_reintenta_despues_del_primer_token(adapter, sleeps):
    model = adapter(model="m")
    client = FakeClient(
        [
            FakeStream(
                [
                    _chunk("hola"),
                    ApiError("rate", 429),
                ]
            )
        ]
    )
    model._client = client
    salida: list[str] = []
    with pytest.raises(ApiError):
        for token in model.stream([Message("user", "hola")]):
            salida.append(token)
    assert salida == ["hola"]
    assert sleeps == []
    assert len(client.chat.completions.calls) == 1


@pytest.mark.parametrize("adapter", [GroqChatModel, OpenAICompatChatModel])
def test_reasoning_effort_sigue_reintentando_sin_backoff(adapter, sleeps):
    model = adapter(model="m")
    client = FakeClient(
        [
            ValueError("unsupported reasoning_effort"),
            FakeStream([_chunk("ok", "stop")]),
        ]
    )
    model._client = client
    assert "".join(model.stream([Message("user", "hola")])) == "ok"
    assert sleeps == []
    assert "reasoning_effort" not in client.chat.completions.calls[1]
