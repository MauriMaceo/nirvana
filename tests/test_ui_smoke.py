from __future__ import annotations

import os
import time
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication

from artificial_nirvana.adapters.ui.qt.app import MainWindow
from artificial_nirvana.adapters.ui.qt.settings import SettingsDialog
from artificial_nirvana.config import VoiceCatalog
from artificial_nirvana.core.assistant import Assistant
from artificial_nirvana.core.models import AppConfig, AssistantProfile


class FakeModel:
    def stream(self, messages):
        yield "Hola, "
        yield "soy Nirvana."

    def complete(self, messages):
        return "".join(self.stream(messages))


class SlowModel:
    def stream(self, messages):
        user = messages[-1].content
        for index in range(60):
            time.sleep(0.005)
            yield f"{user}-{index} "

    def complete(self, messages):
        return "".join(self.stream(messages))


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


class MemoryStore:
    def __init__(self, config):
        self.config = config

    @property
    def path(self):
        return Path("/tmp/memoria-ui.toml")

    def load(self):
        return self.config

    def save(self, config):
        self.config = config


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


def make_assistant(tmp_path: Path) -> Assistant:
    catalog = VoiceCatalog.from_file(
        Path(__file__).parent.parent / "voices" / "catalog.toml"
    )
    config = AppConfig()
    return Assistant(
        config,
        MemoryStore(config),
        catalog,
        Path(__file__).parent.parent / "voices",
        chat_model_factory=lambda cfg: FakeModel(),
        tts_factory=lambda cfg, voice: FakeTTS(voice),
        stt=None,
    )


def test_main_window_builds_and_streams(qapp, tmp_path: Path):
    assistant = make_assistant(tmp_path)
    window = MainWindow(assistant)
    window.show()
    qapp.processEvents()

    assert "Artificial Nirvana" in window.windowTitle()
    assert "Nirvana" in window._subtitle.text()
    assert window._chat._empty_title is not None

    window._input.setText("hola")
    window._send()
    for _ in range(200):
        qapp.processEvents()
        if not window._busy:
            break
        time.sleep(0.005)

    assert window._busy is False
    assert [(m.role, m.content) for m in assistant.conversation.history] == [
        ("user", "hola"),
        ("assistant", "Hola, soy Nirvana."),
    ]
    assert len(window._chat._bubbles) == 2
    assert window._mic_btn.isEnabled() is False  # sin STT
    window.close()


def test_new_message_interrupts_current_turn(qapp, tmp_path: Path):
    catalog = VoiceCatalog.from_file(
        Path(__file__).parent.parent / "voices" / "catalog.toml"
    )
    config = AppConfig()
    assistant = Assistant(
        config,
        MemoryStore(config),
        catalog,
        Path(__file__).parent.parent / "voices",
        chat_model_factory=lambda cfg: SlowModel(),
        tts_factory=lambda cfg, voice: FakeTTS(voice),
        stt=None,
    )
    window = MainWindow(assistant)
    window.show()
    qapp.processEvents()

    window._input.setText("primero")
    window._send()
    for _ in range(100):
        qapp.processEvents()
        if window._stream_text:
            break
        time.sleep(0.005)

    window._input.setText("segundo")
    window._send()
    assert window._pending_text == "segundo"

    for _ in range(1000):
        qapp.processEvents()
        if not window._busy and not window._pending_text:
            break
        time.sleep(0.005)

    assert window._busy is False
    assert window._pending_text == ""
    roles = [m.role for m in assistant.conversation.history]
    assert roles == ["user", "assistant", "user", "assistant"]
    assert assistant.conversation.history[2].content == "segundo"
    assert assistant.conversation.history[-1].content.startswith("segundo-")
    window.close()


def test_settings_dialog_filters_voices_by_gender(qapp):
    catalog = VoiceCatalog.from_file(
        Path(__file__).parent.parent / "voices" / "catalog.toml"
    )
    dialog = SettingsDialog(
        AppConfig(profile=AssistantProfile(gender="male")), catalog
    )
    assert dialog.voice_combo.currentData() == "es_ES-davefx-medium"

    dialog.gender_combo.setCurrentIndex(
        dialog.gender_combo.findData("female")
    )
    voices = [
        dialog.voice_combo.itemData(i)
        for i in range(dialog.voice_combo.count())
    ]
    assert "es_AR-daniela-high" in voices
    assert "es_ES-davefx-medium" not in voices
