"""Caso de uso: conversación con memoria corta y streaming."""

from __future__ import annotations

import threading
from collections.abc import Iterator

from .models import AssistantProfile, Message
from .ports import ChatModel
from .prompt import build_system_prompt


class Conversation:
    """Mantiene el historial y construye el contexto que ve el modelo.

    El historial visual puede ser largo; al modelo solo se le envía una
    ventana corta (``max_context``) para reducir el prefill y el tiempo
    hasta el primer token.
    """

    def __init__(
        self,
        chat_model: ChatModel,
        profile: AssistantProfile,
        max_history: int = 20,
        max_context: int = 10,
    ) -> None:
        self._chat_model = chat_model
        self._profile = profile
        self._max_history = max(2, max_history)
        self._max_context = max(2, min(max_context, self._max_history))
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

        with self._lock:
            self._history.append(Message("user", user_text))
            profile = self._profile
            chat_model = self._chat_model
            context = self._context_locked()

        messages = [
            Message("system", build_system_prompt(profile)),
            *context,
        ]

        parts: list[str] = []
        completed = False
        try:
            for token in chat_model.stream(messages):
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

    def _context_locked(self) -> list[Message]:
        msgs = list(self._history[-self._max_context:])
        while msgs and msgs[0].role != "user":
            msgs.pop(0)
        return msgs

    def _trim_locked(self) -> None:
        if len(self._history) > self._max_history:
            self._history = self._history[-self._max_history:]
        while self._history and self._history[0].role != "user":
            self._history.pop(0)
