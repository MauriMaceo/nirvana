"""Puertos (protocolos) del núcleo hexagonal.

El núcleo solo conoce estas interfaces. Cualquier proveedor de LLM, motor
de voz, almacén de configuración o interfaz gráfica se conecta
implementándolas.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from typing import Protocol, runtime_checkable

from .models import AppConfig, GenerationOptions, Message, Voice

PartialCallback = Callable[[str], None]
SpeechEndCallback = Callable[[], None]


@runtime_checkable
class ChatModel(Protocol):
    """Modelo conversacional con streaming."""

    def stream(
        self,
        messages: Sequence[Message],
        options: GenerationOptions | None = None,
    ) -> Iterator[str]:
        """Emite fragmentos de la respuesta en orden.

        ``options`` permite limitar tokens o continuaciones para este
        turno sin reconstruir el adaptador.
        """
        ...

    def complete(
        self,
        messages: Sequence[Message],
        options: GenerationOptions | None = None,
    ) -> str:
        """Devuelve la respuesta completa."""
        ...


@runtime_checkable
class SpeechSink(Protocol):
    """Receptor de texto que se convierte en audio mientras llega.

    El controlador le entrega tokens según se reciben del LLM. El sink se
    encarga de trocear, sintetizar y reproducir sin bloquear.
    """

    def feed(self, text: str) -> None:
        ...

    def close(self) -> None:
        ...

    def cancel(self) -> None:
        ...


@runtime_checkable
class TextToSpeech(Protocol):
    """Motor de síntesis de voz."""

    voice: Voice

    def preload(self) -> None:
        ...

    def speak(self, text: str, *, wait: bool = False) -> bool:
        ...

    def stop(self) -> bool:
        """Interrumpe el audio en curso (barge-in)."""
        ...

    def open_stream(self) -> SpeechSink:
        ...


@runtime_checkable
class SpeechToText(Protocol):
    """Motor de reconocimiento de voz."""

    def preload(self) -> None:
        ...

    def listen(
        self,
        on_partial: PartialCallback | None = None,
        on_speech_end: SpeechEndCallback | None = None,
        silence_seconds: float | None = None,
        timeout_seconds: float | None = None,
    ) -> str:
        ...


@runtime_checkable
class ProfileStore(Protocol):
    """Persistencia de la configuración del asistente."""

    @property
    def path(self) -> Path:
        ...

    def load(self) -> AppConfig:
        ...

    def save(self, config: AppConfig) -> None:
        ...
