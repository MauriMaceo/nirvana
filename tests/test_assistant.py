from __future__ import annotations

from pathlib import Path

from artificial_nirvana.config import VoiceCatalog
from artificial_nirvana.core.assistant import Assistant, NullSpeechSink
from artificial_nirvana.core.models import (
    AppConfig,
    AssistantProfile,
    LLMSettings,
    TTSSettings,
)


class InMemoryStore:
    def __init__(self, config: AppConfig):
        self.config = config
        self.saved: list[AppConfig] = []

    @property
    def path(self) -> Path:
        return Path("/tmp/memoria.toml")

    def load(self) -> AppConfig:
        return self.config

    def save(self, config: AppConfig) -> None:
        self.config = config
        self.saved.append(config)


class FakeModel:
    def __init__(self):
        self.calls = []

    def stream(self, messages):
        self.calls.append(list(messages))
        yield "respuesta"

    def complete(self, messages):
        return "".join(self.stream(messages))


class FakeSink:
    def __init__(self):
        self.fed: list[str] = []
        self.closed = False
        self.cancelled = False

    def feed(self, text):
        self.fed.append(text)

    def close(self):
        self.closed = True

    def cancel(self):
        self.cancelled = True


class FakeTTS:
    def __init__(self, voice):
        self.voice = voice
        self.stopped = 0
        self.sinks: list[FakeSink] = []
        self.spoken: list[str] = []
        self.preloaded = False

    def preload(self):
        self.preloaded = True

    def speak(self, text, *, wait=False):
        self.spoken.append(text)
        return True

    def stop(self):
        self.stopped += 1
        return True

    def open_stream(self):
        sink = FakeSink()
        self.sinks.append(sink)
        return sink


class FakeSTT:
    def __init__(self):
        self.name = ""
        self.preloaded = False
        self.stopped = 0

    def set_name(self, name):
        self.name = name

    def preload(self):
        self.preloaded = True

    def listen(self, **kwargs):
        return ""

    def stop_listening(self):
        self.stopped += 1


def make_catalog(tmp_path: Path) -> VoiceCatalog:
    path = tmp_path / "catalog.toml"
    path.write_text(
        """
[[voices]]
id = "f-es"
label = "Femenina"
language = "es"
gender = "female"
file = "f-es.onnx"

[[voices]]
id = "m-es"
label = "Masculina"
language = "es"
gender = "male"
file = "m-es.onnx"
""",
        encoding="utf-8",
    )
    return VoiceCatalog.from_file(path)


def build(tmp_path: Path):
    config = AppConfig()
    store = InMemoryStore(config)
    catalog = make_catalog(tmp_path)
    models: list[FakeModel] = []
    ttss: list[FakeTTS] = []

    def model_factory(cfg):
        model = FakeModel()
        models.append(model)
        return model

    def tts_factory(cfg, voice):
        tts = FakeTTS(voice)
        ttss.append(tts)
        return tts

    assistant = Assistant(
        config,
        store,
        catalog,
        tmp_path,
        chat_model_factory=model_factory,
        tts_factory=tts_factory,
        stt=None,
    )
    return assistant, store, models, ttss


def test_assistant_builds_default_voice_and_conversation(tmp_path: Path):
    assistant, store, models, ttss = build(tmp_path)
    assert assistant.voice.id == "f-es"
    assert len(models) == 1
    assert len(ttss) == 1
    assert assistant.conversation.profile.name == "Nirvana"
    assert store.saved == []


def test_apply_config_rebuilds_voice_and_persists(tmp_path: Path):
    assistant, store, models, ttss = build(tmp_path)
    new = assistant.config
    new.profile.name = "Aria"
    new.profile.gender = "male"
    new.llm = LLMSettings(model="otro-modelo")

    voice = assistant.apply_config(new)

    assert voice.id == "m-es"
    assert assistant.voice.id == "m-es"
    assert assistant.conversation.profile.name == "Aria"
    assert store.saved[-1].profile.name == "Aria"
    assert len(models) == 2
    assert len(ttss) == 2
    assert ttss[0].stopped >= 1

    list(assistant.stream_reply("hola"))
    prompt = models[-1].calls[-1][0].content
    assert "Eres Aria" in prompt


def test_disabled_tts_returns_null_sink(tmp_path: Path):
    assistant, _, _, _ = build(tmp_path)
    config = assistant.config
    config.tts = TTSSettings(enabled=False)
    assistant.apply_config(config)
    sink = assistant.open_speech_sink()
    assert isinstance(sink, NullSpeechSink)
    assert assistant.speak("hola") is False


def test_stream_reply_and_reset(tmp_path: Path):
    assistant, _, _, _ = build(tmp_path)
    assert "".join(assistant.stream_reply("hola")) == "respuesta"
    assert len(assistant.conversation.history) == 2
    assistant.reset_conversation()
    assert assistant.conversation.history == []


def test_stt_name_and_stop_listening(tmp_path: Path):
    config = AppConfig()
    store = InMemoryStore(config)
    stt = FakeSTT()
    assistant = Assistant(
        config,
        store,
        make_catalog(tmp_path),
        tmp_path,
        chat_model_factory=lambda cfg: FakeModel(),
        tts_factory=lambda cfg, voice: FakeTTS(voice),
        stt=stt,
    )
    assert assistant.has_stt is True
    assert stt.name == "Nirvana"

    new = assistant.config
    new.profile.name = "Aria"
    assistant.apply_config(new)
    assert stt.name == "Aria"

    assistant.stop_listening()
    assert stt.stopped == 1

    assistant.preload()
    assert stt.preloaded is True


def test_assistant_without_stt_reports_it(tmp_path: Path):
    assistant, _, _, _ = build(tmp_path)
    assert assistant.has_stt is False
    assistant.stop_listening()  # no debe lanzar
