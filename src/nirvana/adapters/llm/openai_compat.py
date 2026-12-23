"""Adaptador OpenAI-compatible para el puerto ``ChatModel``.

Usa el SDK oficial ``openai`` con ``base_url`` configurable para cubrir
OpenAI, OpenRouter, DeepSeek, Mistral, Together, Ollama, vLLM y LM Studio.
Mantiene el streaming real, la auto-continuación al cortar por tokens y el
reintento sin ``reasoning_effort`` cuando el backend no lo acepta.
"""

from __future__ import annotations

import threading
from collections.abc import Iterator, Sequence

from ...config import resolve_api_key, resolve_base_url
from ...core.models import GenerationOptions, LLMSettings, Message
from ...core.prompt import CONTINUATION_PROMPT


class OpenAICompatChatModel:
    """Cliente OpenAI-compatible con streaming y continuaciones automáticas."""

    def __init__(
        self,
        model: str = "gpt-4o-mini",
        *,
        api_key: str = "",
        base_url: str = "",
        max_tokens: int = 600,
        max_continuations: int = 3,
        thinking: bool = False,
        timeout: float = 60.0,
    ) -> None:
        self.model = model
        self.api_key = api_key
        self.base_url = base_url
        self.max_tokens = max_tokens
        self.max_continuations = max_continuations
        self.thinking = thinking
        self.timeout = timeout
        self._client = None
        self._client_lock = threading.Lock()
        self._cancel_event = threading.Event()

    def request_cancel(self) -> None:
        #//Hook de Fase 3: detiene el bucle en el siguiente punto de control//
        #//No sustituye a la cancelación de red independiente del token//
        self._cancel_event.set()

    def _get_client(self):
        if self._client is not None:
            return self._client
        with self._client_lock:
            if self._client is not None:
                return self._client
            key = resolve_api_key(
                LLMSettings(provider="openai", api_key=self.api_key)
            )
            base_url = resolve_base_url(
                LLMSettings(provider="openai", base_url=self.base_url)
            )
            if not key:
                if base_url:
                    #//Ollama/vLLM no exigen clave; el SDK pide una cadena no vacía//
                    key = "not-needed"
                else:
                    raise RuntimeError(
                        "No hay clave para OpenAI-compatible. Configúrala en "
                        "Ajustes ⚙ o define NIRVANA_OPENAI_API_KEY en el "
                        "entorno o en el archivo .env."
                    )
            from openai import OpenAI

            kwargs = {"api_key": key, "timeout": self.timeout, "max_retries": 0}
            if base_url:
                kwargs["base_url"] = base_url
            self._client = OpenAI(**kwargs)
            return self._client

    def stream(
        self,
        messages: Sequence[Message],
        options: GenerationOptions | None = None,
    ) -> Iterator[str]:
        max_tokens, max_continuations = self._limits(options)
        msgs = [self._as_dict(m) for m in messages]
        client = self._get_client()
        self._cancel_event.clear()

        for intento in range(max_continuations + 1):
            if self._cancel_event.is_set():
                return
            stream = self._create_stream(client, msgs, max_tokens)
            fragmento = ""
            finish_reason = ""
            try:
                for chunk in stream:
                    if self._cancel_event.is_set():
                        return
                    if not chunk.choices:
                        continue
                    delta = chunk.choices[0].delta.content
                    if delta:
                        fragmento += delta
                        yield delta
                    if chunk.choices[0].finish_reason:
                        finish_reason = chunk.choices[0].finish_reason
            finally:
                self._close_stream(stream)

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
            #//Algunos backends compatibles no aceptan reasoning_effort;//
            #//reintentar sin el mantiene el adaptador usable para todos//
            if "reasoning_effort" in str(exc).lower():
                kwargs.pop("reasoning_effort", None)
                return client.chat.completions.create(**kwargs)
            raise

    @staticmethod
    def _close_stream(stream) -> None:
        closer = getattr(stream, "close", None)
        if callable(closer):
            try:
                closer()
            except Exception:
                pass

    @staticmethod
    def _as_dict(message: Message | dict) -> dict:
        if isinstance(message, Message):
            return message.as_dict()
        return dict(message)
