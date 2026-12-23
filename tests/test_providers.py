from __future__ import annotations

from pathlib import Path

import pytest

from nirvana.adapters.llm.groq import GroqChatModel
from nirvana.adapters.llm.openai_compat import OpenAICompatChatModel
from nirvana.bootstrap import PROVIDERS, build_llm
from nirvana.config import VoiceCatalog
from nirvana.core.assistant import Assistant
from nirvana.core.models import AppConfig, LLMSettings


class InMemoryStore:
    def __init__(self, config: AppConfig):
        self.config = config
        self.saved: list[AppConfig] = []

    @property
    def path(self) -> Path:
        return Path("/tmp/memoria-providers.toml")

    def load(self) -> AppConfig:
        return self.config

    def save(self, config: AppConfig) -> None:
        self.config = config
        self.saved.append(config)


class RecordingModel:
    def __init__(self, provider: str):
        self.provider = provider
        self.calls: list[list] = []

    def stream(self, messages, options=None):
        self.calls.append(list(messages))
        yield f"desde-{self.provider}"

    def complete(self, messages, options=None):
        return "".join(self.stream(messages, options=options))


class FakeSink:
    def feed(self, text):
        pass

    def close(self):
        pass

    def cancel(self):
        pass


class FakeTTS:
    def __init__(self, voice):
        self.voice = voice

    def preload(self):
        pass

    def speak(self, text, *, wait=False):
        return True

    def stop(self):
        return False

    def open_stream(self):
        return FakeSink()


def _catalog(tmp_path: Path) -> VoiceCatalog:
    path = tmp_path / "catalog.toml"
    path.write_text(
        """
[[voices]]
id = "voz-es"
label = "Voz ES"
language = "es"
gender = "female"
file = "voz-es.onnx"
""",
        encoding="utf-8",
    )
    return VoiceCatalog.from_file(path)


def test_registro_proveedores_soporta_groq_y_openai():
    assert set(PROVIDERS) == {"groq", "openai"}

    groq = build_llm(
        "groq",
        AppConfig(
            llm=LLMSettings(provider="groq", model="llama-3.1-8b-instant")
        ),
    )
    assert isinstance(groq, GroqChatModel)
    assert groq.model == "llama-3.1-8b-instant"

    openai = build_llm(
        "OPENAI",
        AppConfig(
            llm=LLMSettings(
                provider="openai",
                model="llama3.1",
                base_url="http://localhost:11434/v1",
            )
        ),
    )
    assert isinstance(openai, OpenAICompatChatModel)
    assert openai.model == "llama3.1"
    assert openai.base_url == "http://localhost:11434/v1"

    assert isinstance(
        build_llm(
            "openai",
            LLMSettings(model="local", base_url="http://localhost:8000/v1"),
        ),
        OpenAICompatChatModel,
    )


def test_registro_proveedor_desconocido_falla_claro():
    with pytest.raises(ValueError, match="no soportado") as excinfo:
        build_llm("gemini", AppConfig())
    assert "groq" in str(excinfo.value)
    assert "openai" in str(excinfo.value)


def test_groq_no_acepta_ya_base_url_como_hack():
    config = AppConfig(
        llm=LLMSettings(
            provider="groq",
            base_url="http://localhost:11434/v1",
        )
    )
    model = build_llm("groq", config)
    assert not hasattr(model, "base_url")


def test_cambiar_proveedor_en_caliente_conserva_conversacion_y_voz(
    tmp_path: Path,
):
    config = AppConfig()
    store = InMemoryStore(config)
    models: list[RecordingModel] = []
    ttss: list[FakeTTS] = []

    def model_factory(cfg: AppConfig):
        model = RecordingModel(cfg.llm.provider)
        models.append(model)
        return model

    def tts_factory(cfg: AppConfig, voice):
        tts = FakeTTS(voice)
        ttss.append(tts)
        return tts

    assistant = Assistant(
        config,
        store,
        _catalog(tmp_path),
        tmp_path,
        chat_model_factory=model_factory,
        tts_factory=tts_factory,
        stt=None,
    )
    assert len(models) == 1
    assert len(ttss) == 1
    assert "".join(assistant.stream_reply("hola")) == "desde-groq"
    assert [m.content for m in assistant.conversation.history] == [
        "hola",
        "desde-groq",
    ]

    nuevo = assistant.config
    nuevo.llm.provider = "openai"
    nuevo.llm.model = "llama3.1"
    nuevo.llm.base_url = "http://localhost:11434/v1"
    assistant.apply_config(nuevo)

    assert len(models) == 2
    assert models[-1].provider == "openai"
    assert len(ttss) == 1
    assert [m.content for m in assistant.conversation.history] == [
        "hola",
        "desde-groq",
    ]
    assert "".join(assistant.stream_reply("sigue")) == "desde-openai"
    assert len(assistant.conversation.history) == 4
    assert store.saved[-1].llm.provider == "openai"
