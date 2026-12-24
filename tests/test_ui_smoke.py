from __future__ import annotations

import os
import time
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication, QLabel

from nirvana.adapters.ui.qt.app import MainWindow
from nirvana.adapters.ui.qt.settings import SettingsDialog
from nirvana.config import VoiceCatalog
from nirvana.core.assistant import Assistant
from nirvana.core.models import AppConfig, AssistantProfile, WakeSettings


class FakeModel:
    def stream(self, messages, options=None):
        yield "Hola, "
        yield "soy Nirvana."

    def complete(self, messages, options=None):
        return "".join(self.stream(messages, options=options))


class SlowModel:
    def stream(self, messages, options=None):
        user = messages[-1].content
        for index in range(60):
            time.sleep(0.005)
            yield f"{user}-{index} "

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

    @property
    def is_speaking(self):
        return False


class FakeSTT:
    wake_supported = True

    def __init__(self):
        self.name = ""
        self.started: list[tuple] = []
        self.stopped = 0
        self.listen_calls = 0
        self.wake_running = False

    def set_name(self, name):
        self.name = name

    def preload(self):
        pass

    def listen(self, **kwargs):
        self.listen_calls += 1
        return ""

    def stop_listening(self):
        pass

    def start_wake_listener(self, on_wake, words):
        self.started.append((on_wake, tuple(words)))
        self.wake_running = True
        return True

    def stop_wake_listener(self):
        self.stopped += 1
        self.wake_running = False


class FakeTray:
    """Bandeja falsa para probar el cierre sin un escritorio real."""

    def __init__(self):
        self.visible = True
        self.messages: list[tuple] = []

    def isVisible(self):
        return self.visible

    def showMessage(self, *args, **kwargs):
        self.messages.append((args, kwargs))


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
        Path(__file__).parent.parent / "src" / "nirvana" / "data" / "catalog.toml"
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

    assert "Nirvana" in window.windowTitle()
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
        Path(__file__).parent.parent / "src" / "nirvana" / "data" / "catalog.toml"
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
        Path(__file__).parent.parent / "src" / "nirvana" / "data" / "catalog.toml"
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


def test_settings_dialog_shows_calibrated_pause(qapp, monkeypatch):
    monkeypatch.delenv("NIRVANA_STT_PAUSA", raising=False)
    catalog = VoiceCatalog.from_file(
        Path(__file__).parent.parent / "src" / "nirvana" / "data" / "catalog.toml"
    )
    dialog = SettingsDialog(
        AppConfig(), catalog, calibrated_pause_seconds=1.42
    )
    dialog.show()
    qapp.processEvents()

    labels = [label.text() for label in dialog.findChildren(QLabel)]
    assert "Pausa de duda: 1.42 s" in labels
    assert (
        "Se calcula automáticamente a partir de tus pausas al hablar."
        in labels
    )
    assert dialog.pause_override_label.isVisible() is False
    dialog.close()


def test_settings_dialog_shows_pause_placeholder(qapp, monkeypatch):
    monkeypatch.delenv("NIRVANA_STT_PAUSA", raising=False)
    catalog = VoiceCatalog.from_file(
        Path(__file__).parent.parent / "src" / "nirvana" / "data" / "catalog.toml"
    )
    dialog = SettingsDialog(AppConfig(), catalog)
    labels = [label.text() for label in dialog.findChildren(QLabel)]
    assert "Pausa de duda: —" in labels
    dialog.close()


def test_settings_dialog_shows_pause_override_note(qapp, monkeypatch):
    monkeypatch.setenv("NIRVANA_STT_PAUSA", "1.35")
    catalog = VoiceCatalog.from_file(
        Path(__file__).parent.parent / "src" / "nirvana" / "data" / "catalog.toml"
    )
    dialog = SettingsDialog(
        AppConfig(), catalog, calibrated_pause_seconds=1.35
    )
    dialog.show()
    qapp.processEvents()

    labels = [label.text() for label in dialog.findChildren(QLabel)]
    assert "Pausa de duda: 1.35 s" in labels
    assert "Fijado por variable de entorno" in labels
    assert dialog.pause_override_label.isVisible() is True
    dialog.close()


def test_settings_dialog_edits_auto_conversation(qapp):
    catalog = VoiceCatalog.from_file(
        Path(__file__).parent.parent / "src" / "nirvana" / "data" / "catalog.toml"
    )
    config = AppConfig(
        wake=WakeSettings(enabled=True, phrases="oye nirvana, hey")
    )
    dialog = SettingsDialog(config, catalog)
    assert dialog.wake_check.isChecked() is True
    assert dialog.wake_phrases.text() == "oye nirvana, hey"
    assert dialog.wake_phrases.isEnabled() is True

    dialog.wake_check.setChecked(False)
    assert dialog.wake_phrases.isEnabled() is False


def test_wake_detection_starts_listening(qapp, tmp_path: Path):
    catalog = VoiceCatalog.from_file(
        Path(__file__).parent.parent / "src" / "nirvana" / "data" / "catalog.toml"
    )
    config = AppConfig(wake=WakeSettings(enabled=True))
    stt = FakeSTT()
    assistant = Assistant(
        config,
        MemoryStore(config),
        catalog,
        Path(__file__).parent.parent / "voices",
        chat_model_factory=lambda cfg: FakeModel(),
        tts_factory=lambda cfg, voice: FakeTTS(voice),
        stt=stt,
    )
    window = MainWindow(assistant)
    window._wake_timer.stop()
    window.show()
    qapp.processEvents()

    window._sync_wake()
    assert window._wake_running is True
    assert stt.started
    assert stt.started[-1][1] == ("Nirvana",)

    # Simula que Vosk oyó el nombre.
    window.wake_detected.emit()
    for _ in range(200):
        qapp.processEvents()
        if stt.listen_calls and not window._listening:
            break
        time.sleep(0.005)

    assert stt.stopped >= 1
    assert stt.listen_calls >= 1
    assert window._listening is False
    window.close()


def test_theme_toggle_switches_and_persists(qapp, tmp_path: Path):
    assistant = make_assistant(tmp_path)
    window = MainWindow(assistant)
    window._wake_timer.stop()
    assert window._theme == "light"
    assert window._theme_btn.text() == "☾"

    window._toggle_theme()
    assert assistant.config.ui.theme == "dark"
    assert window._theme == "dark"
    assert window._theme_btn.text() == "☀"

    window._toggle_theme()
    assert assistant.config.ui.theme == "light"
    assert window._theme == "light"
    window.close()


def test_wake_in_background_does_not_show_window(qapp, tmp_path: Path):
    catalog = VoiceCatalog.from_file(
        Path(__file__).parent.parent / "src" / "nirvana" / "data" / "catalog.toml"
    )
    config = AppConfig(wake=WakeSettings(enabled=True))
    stt = FakeSTT()
    assistant = Assistant(
        config,
        MemoryStore(config),
        catalog,
        Path(__file__).parent.parent / "voices",
        chat_model_factory=lambda cfg: FakeModel(),
        tts_factory=lambda cfg, voice: FakeTTS(voice),
        stt=stt,
    )
    window = MainWindow(assistant)
    window._wake_timer.stop()
    window.show()
    qapp.processEvents()
    window.hide()
    qapp.processEvents()
    assert window.isVisible() is False

    window.wake_detected.emit()
    for _ in range(200):
        qapp.processEvents()
        if stt.listen_calls:
            break
        time.sleep(0.005)

    assert stt.listen_calls >= 1
    assert window.isVisible() is False
    window.close()


def test_close_hides_to_tray_even_without_wake(qapp, tmp_path: Path):
    assistant = make_assistant(tmp_path)  # wake desactivado por defecto
    window = MainWindow(assistant)
    window._wake_timer.stop()
    tray = FakeTray()
    window._tray = tray
    window.show()
    qapp.processEvents()

    window.close()
    qapp.processEvents()

    assert window.isVisible() is False
    assert window._closing is False  # la app sigue viva
    assert tray.messages  # avisó de que sigue en segundo plano
    window.deleteLater()


def test_close_keeps_wake_running_in_background(qapp, tmp_path: Path):
    catalog = VoiceCatalog.from_file(
        Path(__file__).parent.parent / "src" / "nirvana" / "data" / "catalog.toml"
    )
    config = AppConfig(wake=WakeSettings(enabled=True))
    stt = FakeSTT()
    assistant = Assistant(
        config,
        MemoryStore(config),
        catalog,
        Path(__file__).parent.parent / "voices",
        chat_model_factory=lambda cfg: FakeModel(),
        tts_factory=lambda cfg, voice: FakeTTS(voice),
        stt=stt,
    )
    window = MainWindow(assistant)
    window._wake_timer.stop()
    window._tray = FakeTray()
    window.show()
    qapp.processEvents()
    window._sync_wake()
    assert stt.wake_running is True

    window.close()
    qapp.processEvents()

    assert window.isVisible() is False
    assert window._closing is False
    assert stt.wake_running is True  # siguió escuchando sin ventana
    window.deleteLater()

