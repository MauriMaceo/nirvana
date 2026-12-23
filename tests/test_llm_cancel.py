from __future__ import annotations

import threading
import time
import types

import pytest

from nirvana.adapters.llm.groq import GroqChatModel
from nirvana.adapters.llm.openai_compat import OpenAICompatChatModel
from nirvana.core.models import Message


class BlockingStream:
    def __init__(self):
        self.released = threading.Event()
        self.started = threading.Event()
        self.closed = False

    def __iter__(self):
        return self

    def __next__(self):
        self.started.set()
        self.released.wait(timeout=10)
        raise RuntimeError("stream cerrado")

    def close(self):
        self.closed = True
        self.released.set()


class FakeClient:
    def __init__(self, stream):
        self.stream = stream
        self.chat = types.SimpleNamespace(
            completions=types.SimpleNamespace(create=lambda **kw: stream)
        )


@pytest.mark.parametrize("adapter", [GroqChatModel, OpenAICompatChatModel])
def test_cancel_desbloquea_read_aunque_no_lleguen_tokens(adapter):
    stream = BlockingStream()
    model = adapter(model="m")
    model._client = FakeClient(stream)
    resultado: list[str] = []
    errors: list[BaseException] = []

    def run():
        try:
            resultado.extend(model.stream([Message("user", "hola")]))
        except BaseException as exc:  # pragma: no cover - diagnóstico
            errors.append(exc)

    worker = threading.Thread(target=run)
    worker.start()
    assert stream.started.wait(timeout=2)
    time.sleep(0.1)
    assert worker.is_alive()
    inicio = time.monotonic()
    model.request_cancel()
    worker.join(timeout=2)
    transcurrido = time.monotonic() - inicio

    assert not worker.is_alive()
    assert transcurrido < 2.0
    assert errors == []
    assert resultado == []
    assert stream.closed is True


class FastStream:
    def __init__(self):
        self.closed = False

    def __iter__(self):
        yield types.SimpleNamespace(
            choices=[
                types.SimpleNamespace(
                    delta=types.SimpleNamespace(content="ok"),
                    finish_reason="stop",
                )
            ],
            closed=False,
        )

    def close(self):
        self.closed = True


@pytest.mark.parametrize("adapter", [GroqChatModel, OpenAICompatChatModel])
def test_tras_cancelar_el_siguiente_turno_funciona(adapter):
    blocking = BlockingStream()
    model = adapter(model="m")
    model._client = FakeClient(blocking)
    worker = threading.Thread(
        target=lambda: list(model.stream([Message("user", "hola")]))
    )
    worker.start()
    assert blocking.started.wait(timeout=2)
    model.request_cancel()
    worker.join(timeout=2)
    assert not worker.is_alive()

    fast = FastStream()
    model._client = FakeClient(fast)
    assert "".join(model.stream([Message("user", "hola")])) == "ok"
    assert fast.closed is True
