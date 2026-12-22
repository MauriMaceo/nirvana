"""Fachada de aplicación: une configuración, conversación y voz.

La UI solo habla con esta clase. Cambiar de modelo, de voz o de nombre
implica reconstruir el adaptador correspondiente sin tocar el núcleo.
"""

from __future__ import annotations

import copy
import threading
from collections.abc import Callable, Iterator
from pathlib import Path

from .conversation import Conversation
from .models import AppConfig, Voice
from .ports import ChatModel, ProfileStore, SpeechSink, SpeechToText, TextToSpeech
from ..config import VoiceCatalog, resolve_api_key


class NullSpeechSink:
    """Sink vacío para cuando la voz está desactivada."""

    def feed(self, text: str) -> None:
        pass

    def close(self) -> None:
        pass

    def cancel(self) -> None:
        pass


class Assistant:
    """Composition root de la sesión: modelo + voz + conversación."""

    def __init__(
        self,
        config: AppConfig,
        store: ProfileStore,
        catalog: VoiceCatalog,
        voices_dir: Path,
        *,
        chat_model_factory: Callable[[AppConfig], ChatModel],
        tts_factory: Callable[[AppConfig, Voice], TextToSpeech],
        stt: SpeechToText | None = None,
    ) -> None:
        self._store = store
        self._catalog = catalog
        self._voices_dir = Path(voices_dir)
        self._chat_model_factory = chat_model_factory
        self._tts_factory = tts_factory
        self._stt = stt

        self._config = config.normalized()
        self._voice: Voice | None = None
        self._chat_model: ChatModel | None = None
        self._tts: TextToSpeech | None = None
        self._conversation: Conversation | None = None
        self._lock = threading.RLock()

        self.apply_config(self._config, persist=False)

    # --- estado --------------------------------------------------------

    @property
    def config(self) -> AppConfig:
        with self._lock:
            return copy.deepcopy(self._config)

    @property
    def voice(self) -> Voice | None:
        return self._voice

    @property
    def catalog(self) -> VoiceCatalog:
        return self._catalog

    @property
    def voices_dir(self) -> Path:
        return self._voices_dir

    @property
    def has_stt(self) -> bool:
        return self._stt is not None

    @property
    def supports_wake_word(self) -> bool:
        with self._lock:
            stt = self._stt
        if stt is None:
            return False
        starter = getattr(stt, "start_wake_listener", None)
        available = getattr(stt, "wake_supported", True)
        return callable(starter) and bool(available)

    @property
    def is_wake_running(self) -> bool:
        with self._lock:
            stt = self._stt
        if stt is None:
            return False
        return bool(getattr(stt, "wake_running", False))

    @property
    def is_speaking(self) -> bool:
        with self._lock:
            tts = self._tts
        if tts is None:
            return False
        value = getattr(tts, "is_speaking", False)
        return bool(value() if callable(value) else value)

    def wake_words(self) -> list[str]:
        with self._lock:
            return self._config.wake.wake_words(self._config.profile.name)

    def start_wake_listener(self, on_wake) -> bool:
        with self._lock:
            stt = self._stt
            words = self._config.wake.wake_words(self._config.profile.name)
        if stt is None:
            return False
        starter = getattr(stt, "start_wake_listener", None)
        if not callable(starter):
            return False
        return bool(starter(on_wake, words))

    def stop_wake_listener(self) -> None:
        with self._lock:
            stt = self._stt
        if stt is None:
            return
        stopper = getattr(stt, "stop_wake_listener", None)
        if callable(stopper):
            stopper()

    @property
    def conversation(self) -> Conversation:
        assert self._conversation is not None
        return self._conversation

    @property
    def store(self) -> ProfileStore:
        return self._store

    def has_api_key(self) -> bool:
        with self._lock:
            return bool(resolve_api_key(self._config.llm))

    # --- configuración -------------------------------------------------

    def apply_config(self, config: AppConfig, *, persist: bool = True) -> Voice:
        """Aplica una configuración y reconstruye solo lo que cambió.

        Primero construye los adaptadores nuevos y solo después modifica el
        estado. Si la construcción falla, la sesión anterior sigue intacta.
        """
        nuevo = config.normalized()
        with self._lock:
            voice = self._catalog.choose(
                nuevo.profile, voices_dir=self._voices_dir
            )
            if voice is None:
                raise RuntimeError(
                    "No hay voces en el catálogo. Revisa voices/catalog.toml."
                )

            rebuild_tts = (
                self._tts is None
                or self._voice is None
                or self._voice.id != voice.id
                or self._config.tts != nuevo.tts
                or not nuevo.tts.enabled
            )
            rebuild_model = (
                self._chat_model is None or self._config.llm != nuevo.llm
            )

            new_tts = self._tts
            if rebuild_tts:
                new_tts = (
                    self._tts_factory(nuevo, voice)
                    if nuevo.tts.enabled
                    else None
                )
            new_model = (
                self._chat_model_factory(nuevo)
                if rebuild_model
                else self._chat_model
            )

            # A partir de aquí los adaptadores nuevos ya están construidos.
            old_tts = self._tts
            if rebuild_tts and old_tts is not None:
                try:
                    old_tts.stop()
                except Exception:
                    pass
            self._tts = new_tts

            if self._conversation is None:
                self._conversation = Conversation(
                    new_model,
                    nuevo.profile,
                    max_history=nuevo.ui.max_history,
                    max_context=nuevo.ui.max_context,
                    llm=nuevo.llm,
                )
            else:
                if rebuild_model:
                    self._conversation.set_model(new_model)
                self._conversation.set_llm(nuevo.llm)
                self._conversation.set_profile(nuevo.profile)
                self._conversation.configure_window(
                    nuevo.ui.max_history, nuevo.ui.max_context
                )

            self._config = nuevo
            self._voice = voice
            self._chat_model = new_model

            if self._stt is not None:
                setter = getattr(self._stt, "set_name", None)
                if callable(setter):
                    setter(nuevo.profile.name)

            if persist:
                self._store.save(nuevo)
            return voice

    def save(self) -> None:
        with self._lock:
            self._store.save(self._config)

    def reset_conversation(self) -> None:
        self.conversation.reset()

    # --- conversación --------------------------------------------------

    def stream_reply(self, text: str) -> Iterator[str]:
        return self.conversation.stream_reply(text)

    # --- voz -----------------------------------------------------------

    def open_speech_sink(self) -> SpeechSink:
        with self._lock:
            tts = self._tts
        if tts is None:
            return NullSpeechSink()
        return tts.open_stream()

    def speak(self, text: str, *, wait: bool = False) -> bool:
        with self._lock:
            tts = self._tts
        if tts is None:
            return False
        return tts.speak(text, wait=wait)

    def stop_speaking(self) -> bool:
        with self._lock:
            tts = self._tts
        if tts is None:
            return False
        return tts.stop()

    def preload(self) -> None:
        with self._lock:
            tts = self._tts
            stt = self._stt
        if tts is not None:
            tts.preload()
        if stt is not None:
            stt.preload()

    # --- reconocimiento ------------------------------------------------

    def calibrated_pause_seconds(self) -> float | None:
        """Devuelve la pausa de duda calibrada del STT, si está disponible."""
        with self._lock:
            stt = self._stt
        if stt is None:
            return None
        getter = getattr(stt, "doubt_seconds", None)
        if not callable(getter):
            return None
        value = getter()
        if value is None:
            return None
        return float(value)

    def listen(self, **kwargs) -> str:
        if self._stt is None:
            raise RuntimeError("No hay motor de reconocimiento de voz.")
        return self._stt.listen(**kwargs)

    def stop_listening(self) -> None:
        """Cancela una escucha en curso sin apagar los modelos."""
        with self._lock:
            stt = self._stt
        if stt is None:
            return
        stopper = getattr(stt, "stop_listening", None)
        if callable(stopper):
            stopper()

    # --- ciclo de vida -------------------------------------------------

    def shutdown(self) -> None:
        with self._lock:
            adapters = (self._tts, self._stt)
        for adapter in adapters:
            if adapter is None:
                continue
            try:
                shutdown = getattr(adapter, "shutdown", None)
                if callable(shutdown):
                    shutdown()
                else:
                    stop = getattr(adapter, "stop", None)
                    if callable(stop):
                        stop()
            except Exception:
                pass
