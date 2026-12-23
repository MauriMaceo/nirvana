"""Caso de uso: conversación con memoria corta, streaming y profundidad.

La profundidad se decide en el núcleo (``depth.py``) y se traduce en dos
cosas independientes del proveedor: el estilo del *system prompt* y un
tope de tokens/continuaciones para el turno.
"""

from __future__ import annotations

import threading
from collections.abc import Iterator

from ..config import resolve_llm_context_tokens
from .depth import classify_depth, context_limit, generation_options
from .models import AssistantProfile, LLMSettings, Message
from .ports import ChatModel
from .prompt import build_system_prompt


def estimate_tokens(text: str) -> int:
    """Estimación aproximada de tokens sin tokenizer (4 chars/token + rol)."""
    return len(text) // 4 + 4


class Conversation:
    """Mantiene el historial y construye el contexto que ve el modelo.

    El historial visual puede ser largo; al modelo solo se le envía una
    ventana corta (``max_context``) para reducir el prefill y el tiempo
    hasta el primer token. En respuestas rápidas la ventana se recorta
    aún más.
    """

    def __init__(
        self,
        chat_model: ChatModel,
        profile: AssistantProfile,
        max_history: int = 20,
        max_context: int = 10,
        llm: LLMSettings | None = None,
        max_context_tokens: int | None = None,
    ) -> None:
        self._chat_model = chat_model
        self._profile = profile
        self._max_history = max(2, max_history)
        self._max_context = max(2, min(max_context, self._max_history))
        self._llm = (llm or LLMSettings()).normalized()
        if max_context_tokens is None:
            self._max_context_tokens = resolve_llm_context_tokens()
        else:
            self._max_context_tokens = max(1, int(max_context_tokens))
        self._history: list[Message] = []
        self._lock = threading.Lock()

    @property
    def history(self) -> list[Message]:
        with self._lock:
            return list(self._history)

    @property
    def profile(self) -> AssistantProfile:
        return self._profile

    def set_model(self, chat_model: ChatModel) -> None:
        with self._lock:
            self._chat_model = chat_model

    def set_llm(self, llm: LLMSettings) -> None:
        with self._lock:
            self._llm = llm.normalized()

    def set_profile(self, profile: AssistantProfile) -> None:
        with self._lock:
            self._profile = profile.normalized()

    def configure_window(self, max_history: int, max_context: int) -> None:
        with self._lock:
            self._max_history = max(2, max_history)
            self._max_context = max(2, min(max_context, self._max_history))
            self._trim_locked()

    def reset(self) -> None:
        with self._lock:
            self._history.clear()

    def stream_reply(self, user_text: str) -> Iterator[str]:
        """Añade el mensaje del usuario y emite la respuesta por tokens."""
        user_text = user_text.strip()
        if not user_text:
            return

        depth = classify_depth(user_text)
        with self._lock:
            self._history.append(Message("user", user_text))
            profile = self._profile
            chat_model = self._chat_model
            llm = self._llm
            system_prompt = build_system_prompt(profile, depth)
            context = self._context_locked(
                context_limit(depth, self._max_context),
                system_prompt,
            )

        options = generation_options(
            depth,
            max_tokens=llm.max_tokens,
            max_continuations=llm.max_continuations,
        )
        messages = [
            Message("system", system_prompt),
            *context,
        ]

        parts: list[str] = []
        completed = False
        try:
            for token in chat_model.stream(messages, options=options):
                if not token:
                    continue
                parts.append(token)
                yield token
            completed = True
        finally:
            reply = "".join(parts)
            with self._lock:
                if reply.strip():
                    self._history.append(Message("assistant", reply))
                    self._trim_locked()
                elif not completed:
                    # Cancelado o fallido antes del primer token: no dejar
                    # un turno de usuario huérfano en el historial.
                    if (
                        self._history
                        and self._history[-1].role == "user"
                        and self._history[-1].content == user_text
                    ):
                        self._history.pop()

    def _context_locked(
        self, limit: int | None = None, system_prompt: str = ""
    ) -> list[Message]:
        limit = min(limit or self._max_context, self._max_history)
        msgs = list(self._history[-limit:])
        while msgs and msgs[0].role != "user":
            msgs.pop(0)
        if not msgs:
            return []

        budget = self._max_context_tokens
        used = estimate_tokens(system_prompt)
        kept: list[Message] = []
        for message in reversed(msgs):
            cost = estimate_tokens(message.content)
            if kept and used + cost > budget:
                break
            kept.append(message)
            used += cost
        kept.reverse()
        while kept and kept[0].role != "user":
            kept.pop(0)
        return kept

    def _trim_locked(self) -> None:
        if len(self._history) > self._max_history:
            self._history = self._history[-self._max_history:]
        while self._history and self._history[0].role != "user":
            self._history.pop(0)
