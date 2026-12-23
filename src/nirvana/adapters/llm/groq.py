"""Adaptador de Groq para el puerto ``ChatModel``.

Mantiene el cliente HTTP caliente (pool de conexiones reutilizado) y la
auto-continuación cuando la respuesta se corta por el límite de tokens.
No inyecta ningún system prompt: eso es responsabilidad del núcleo.
"""

from __future__ import annotations

import threading
from collections.abc import Iterator, Sequence

from ...config import (
    resolve_api_key,
    resolve_llm_connect_timeout,
    resolve_llm_timeout,
)
from ...core.models import GenerationOptions, LLMSettings, Message
from ...core.prompt import CONTINUATION_PROMPT
from .retry import (
    close_quietly,
    has_content,
    retry_after_seconds,
    retry_delays_for,
    stream_with_retries,
)
from .timeouts import sdk_timeout

KNOWN_MODELS = (
    "qwen/qwen3.8-27b",
    "llama-3.3-70b-versatile",
    "llama-3.1-8b-instant",
    "openai/gpt-oss-120b",
    "openai/gpt-oss-20b",
)


class GroqChatModel:
    """Cliente Groq con streaming y continuaciones automáticas."""

    def __init__(
        self,
        model: str = "qwen/qwen3.8-27b",
        *,
        api_key: str = "",
        max_tokens: int = 600,
        max_continuations: int = 3,
        thinking: bool = False,
        timeout: float | None = None,
        connect_timeout: float | None = None,
    ) -> None:
        self.model = model
        self.api_key = api_key
        self.max_tokens = max_tokens
        self.max_continuations = max_continuations
        self.thinking = thinking
        self.timeout = float(timeout) if timeout is not None else resolve_llm_timeout()
        self.connect_timeout = (
            float(connect_timeout)
            if connect_timeout is not None
            else resolve_llm_connect_timeout(self.timeout)
        )
        self._client = None
        self._client_lock = threading.Lock()
        self._cancel_event = threading.Event()
        self._stream_lock = threading.Lock()
        self._active_stream = None

    def request_cancel(self) -> None:
        """Marca cancelación y cierra el stream activo para desbloquear read."""
        self._cancel_event.set()
        with self._stream_lock:
            stream = self._active_stream
        close_quietly(stream)

    def _register_stream(self, stream) -> None:
        with self._stream_lock:
            self._active_stream = stream
        if self._cancel_event.is_set():
            close_quietly(stream)

    def _unregister_stream(self, stream) -> None:
        with self._stream_lock:
            if self._active_stream is stream:
                self._active_stream = None

    def _get_client(self):
        if self._client is not None:
            return self._client
        with self._client_lock:
            if self._client is not None:
                return self._client
            key = resolve_api_key(
                LLMSettings(provider="groq", api_key=self.api_key)
            )
            if not key:
                raise RuntimeError(
                    "No hay clave de Groq. Configúrala en Ajustes ⚙ o define "
                    "GROQ_API_KEY en el entorno o en el archivo .env."
                )
            from groq import Groq

            kwargs = {
                "api_key": key,
                "timeout": sdk_timeout(self.timeout, self.connect_timeout),
                "max_retries": 0,
            }
            self._client = Groq(**kwargs)
            return self._client

    def stream(
        self,
        messages: Sequence[Message],
        options: GenerationOptions | None = None,
    ) -> Iterator[str]:
        max_tokens, max_continuations = self._limits(options)
        msgs = [self._as_dict(m) for m in messages]
        client = self._get_client()

        texto_completo = ""
        self._cancel_event.clear()
        for intento in range(max_continuations + 1):
            if self._cancel_event.is_set():
                return
            fragmento = ""
            finish_reason = ""

            for chunk in stream_with_retries(
                lambda: self._create_stream(client, msgs, max_tokens),
                retry_after=retry_after_seconds,
                is_token=has_content,
                cancelled=self._cancel_event.is_set,
                on_open=self._register_stream,
                on_close=self._unregister_stream,
            ):
                if self._cancel_event.is_set():
                    return
                if not chunk.choices:
                    continue
                delta = chunk.choices[0].delta.content
                if delta:
                    fragmento += delta
                    texto_completo += delta
                    yield delta
                if chunk.choices[0].finish_reason:
                    finish_reason = chunk.choices[0].finish_reason

            if finish_reason != "length":
                return

            if intento >= max_continuations:
                if max_continuations > 0:
                    yield (
                        f"\n\n[La respuesta se cortó tras "
                        f"{max_continuations + 1} llamadas de "
                        f"{max_tokens} tokens. Pide «continúa» para seguir.]"
                    )
                return

            msgs.append({"role": "assistant", "content": fragmento})
            msgs.append({"role": "user", "content": CONTINUATION_PROMPT})

    def complete(
        self,
        messages: Sequence[Message],
        options: GenerationOptions | None = None,
    ) -> str:
        return "".join(self.stream(messages, options=options))

    def _limits(self, options: GenerationOptions | None) -> tuple[int, int]:
        max_tokens = self.max_tokens
        max_continuations = self.max_continuations
        if options is not None:
            if options.max_tokens is not None:
                max_tokens = max(1, int(options.max_tokens))
            if options.max_continuations is not None:
                max_continuations = max(0, int(options.max_continuations))
        return max_tokens, max_continuations

    def _create_stream(self, client, messages: list[dict], max_tokens: int):
        kwargs = {
            "model": self.model,
            "messages": messages,
            "max_tokens": max_tokens,
            "stream": True,
        }
        if not self.thinking:
            kwargs["reasoning_effort"] = "none"
        try:
            return client.chat.completions.create(**kwargs)
        except Exception as exc:
            #//Algunos modelos no aceptan reasoning_effort. Reintentar sin//
            #//él mantiene el adaptador útil para más modelos//
            if (
                "reasoning_effort" in str(exc).lower()
                and retry_delays_for(exc) is None
            ):
                kwargs.pop("reasoning_effort", None)
                return client.chat.completions.create(**kwargs)
            raise

    @staticmethod
    def _as_dict(message: Message | dict) -> dict:
        if isinstance(message, Message):
            return message.as_dict()
        return dict(message)
