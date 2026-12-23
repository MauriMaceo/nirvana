from __future__ import annotations

import os
import threading
import time
from dataclasses import replace
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication, QLabel

import nirvana.adapters.ui.qt.app as app_module
from nirvana.adapters.assets.downloader import Asset, DownloadResult
from nirvana.adapters.ui.qt.app import MainWindow
from nirvana.adapters.ui.qt.assets_dialog import AssetDownloadDialog
from nirvana.adapters.ui.qt.settings import SettingsDialog
from nirvana.config import VoiceCatalog
from nirvana.core.assistant import Assistant
from nirvana.core.models import AppConfig


class FakeModel:
    def stream(self, messages, options=None):
        yield "Hola"

    def complete(self, messages, options=None):
        return "Hola"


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
        self.wake_running = False
        self.listen_calls = 0

    def set_name(self, name):
        pass

    def preload(self):
        pass

    def listen(self, **kwargs):
        self.listen_calls += 1
        return ""

    def stop_listening(self):
        pass

    def start_wake_listener(self, on_wake, words):
        self.wake_running = True
        return True

    def stop_wake_listener(self):
        self.wake_running = False


class MemoryStore:
    def __init__(self, config):
        self.config = config

    @property
    def path(self):
        return Path("/tmp/memoria-assets-ui.toml")

    def load(self):
        return self.config

    def save(self, config):
        self.config = config


class FakeManager:
    def __init__(
        self,
        *,
        missing_required=(),
        missing_optional=(),
        data_dir: Path | None = None,
    ):
        self._missing_required = list(missing_required)
        self._missing_optional = list(missing_optional)
        self.data_dir = Path(data_dir or "/tmp/nirvana-assets-ui")
        self.install_calls = 0

    def missing_required(self):
        return tuple(self._missing_required)

    def missing_optional(self):
        return tuple(self._missing_optional)

    def install(self, assets, *, progress=None, stop_event=None):
        self.install_calls += 1
        results = []
        for asset in assets:
            if progress is not None:
                progress(asset, asset.size_bytes, asset.size_bytes)
            results.append(
                DownloadResult(
                    asset_id=asset.id,
                    ok=True,
                    path=self.data_dir / asset.dest,
                    downloaded=True,
                    bytes_downloaded=asset.size_bytes,
                )
            )
        return results


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


def _asset(
    asset_id: str = "demo",
    *,
    kind: str = "stt",
    size: int = 2 * 1024 * 1024,
    dest: str = "models/demo",
) -> Asset:
    return Asset(
        id=asset_id,
        kind=kind,
        engine="vosk" if kind == "stt" else "piper",
        url="https://example.invalid/demo",
        archive="none",
        sha256="a" * 64,
        size_bytes=size,
        dest=dest,
        license="Apache-2.0",
        required_on=("linux", "windows"),
    )


def _catalog() -> VoiceCatalog:
    path = (
        Path(__file__).parent.parent
        / "src"
        / "nirvana"
        / "data"
        / "catalog.toml"
    )
    return VoiceCatalog.from_file(path)


def _assistant(tmp_path: Path, *, with_stt: bool = True) -> Assistant:
    catalog = _catalog()
    config = AppConfig()
    return Assistant(
        config,
        MemoryStore(config),
        catalog,
        tmp_path / "voices",
        chat_model_factory=lambda cfg: FakeModel(),
        tts_factory=lambda cfg, voice: FakeTTS(voice),
        stt=FakeSTT() if with_stt else None,
    )


def _wait_until(qapp, condition, timeout: float = 3.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        qapp.processEvents()
        if condition():
            return True
        time.sleep(0.005)
    return condition()


def test_dialog_lists_assets_progress_and_optional(qapp, tmp_path):
    asset = _asset("vosk-small-es", size=4 * 1024 * 1024)
    optional = replace(
        _asset("nemo-es", size=2 * 1024 * 1024, dest="models/nemo"),
        optional=True,
        required_on=(),
    )
    started = threading.Event()
    release = threading.Event()
    calls = []

    def fake_download(assets, data_dir, *, progress=None):
        calls.append((assets, data_dir))
        if progress is not None:
            progress(assets[0], assets[0].size_bytes // 2, assets[0].size_bytes)
        started.set()
        release.wait(timeout=2.0)
        return [
            DownloadResult(
                asset_id=a.id,
                ok=True,
                path=Path(data_dir) / a.dest,
                downloaded=True,
                bytes_downloaded=a.size_bytes,
            )
            for a in assets
        ]

    dialog = AssetDownloadDialog(
        [asset],
        tmp_path / "data",
        fake_download,
        optional_assets=[optional],
    )
    dialog.show()
    qapp.processEvents()
    assert dialog.isVisible() is True
    texts = [label.text() for label in dialog.findChildren(QLabel)]
    assert any("vosk-small-es" in text and "Apache-2.0" in text for text in texts)
    assert any("MB" in text for text in texts)
    assert len(dialog._optional_checks) == 1
    assert dialog._optional_checks[0][1].isChecked() is False

    dialog.download_btn.click()
    assert _wait_until(qapp, started.is_set)
    qapp.processEvents()
    assert dialog.download_btn.isEnabled() is False
    assert "Descargando" in dialog.progress_label.text()
    assert "50%" in dialog.progress_label.text()

    release.set()
    assert _wait_until(
        qapp, lambda: dialog._completed and dialog._worker is None
    )
    assert "listos" in dialog.progress_label.text()
    assert dialog.later_btn.text() == "Cerrar"
    assert dialog._status_labels["vosk-small-es"].text() == "Listo"
    assert calls and calls[0][1] == tmp_path / "data"
    dialog.close()


def test_dialog_error_shows_retry_and_can_retry(qapp, tmp_path):
    asset = _asset("voz", kind="tts-voice", size=1024, dest="voices/voz.onnx")
    attempts = {"n": 0}

    def fake_download(assets, data_dir, *, progress=None):
        attempts["n"] += 1
        if attempts["n"] == 1:
            return [
                DownloadResult(
                    asset_id=asset.id,
                    ok=False,
                    error="red caída",
                )
            ]
        if progress is not None:
            progress(asset, 1024, 1024)
        return [
            DownloadResult(
                asset_id=asset.id,
                ok=True,
                path=Path(data_dir) / asset.dest,
                downloaded=True,
                bytes_downloaded=1024,
            )
        ]

    dialog = AssetDownloadDialog([asset], tmp_path / "data", fake_download)
    dialog.show()
    qapp.processEvents()
    dialog.download_btn.click()
    assert _wait_until(
        qapp, lambda: attempts["n"] == 1 and dialog._worker is None
    )
    assert dialog.error_label.isVisible() is True
    assert "red caída" in dialog.error_label.text()
    assert dialog.retry_btn.isVisible() is True
    assert "Continuar sin modelos" == dialog.later_btn.text()

    dialog.retry_btn.click()
    assert _wait_until(
        qapp,
        lambda: attempts["n"] == 2
        and dialog._completed
        and dialog._worker is None,
    )
    assert dialog.error_label.isVisible() is False
    assert "listos" in dialog.progress_label.text()
    dialog.close()


def test_settings_has_check_models_button(qapp):
    dialog = SettingsDialog(AppConfig(), _catalog())
    emitted = []
    dialog.check_models_requested.connect(lambda: emitted.append(True))
    assert dialog.check_models_btn.text() == "Comprobar modelos"
    dialog.check_models_btn.click()
    assert emitted == [True]
    dialog.close()


def test_main_window_postpone_disables_stt_with_warning(qapp, tmp_path):
    stt_asset = _asset("vosk", kind="stt")
    manager = FakeManager(
        missing_required=[stt_asset], data_dir=tmp_path / "data"
    )
    assistant = _assistant(tmp_path)
    window = MainWindow(assistant, asset_manager=manager)
    window._wake_timer.stop()
    window.show()
    qapp.processEvents()

    assert window._stt_assets_missing is True
    assert window._assets_warning.isVisible() is True
    assert "micrófono" in window._assets_warning.text()
    assert window._mic_btn.isEnabled() is False
    window._listen_now()
    assert window._mic_btn.isEnabled() is False

    manager._missing_required.clear()
    window._refresh_asset_state()
    assert window._stt_assets_missing is False
    assert window._assets_warning.isVisible() is False
    assert window._mic_btn.isEnabled() is True
    window.close()


def test_first_run_prompt_launches_dialog_only_if_required_missing(
    qapp, tmp_path, monkeypatch
):
    created = []

    class FakeDialog:
        def __init__(
            self,
            assets,
            data_dir,
            download_fn,
            parent=None,
            *,
            optional_assets=(),
        ):
            self.assets = tuple(assets)
            self.optional_assets = tuple(optional_assets)
            self.data_dir = Path(data_dir)
            self.ran = False
            created.append(self)

        def exec(self):
            self.ran = True
            return 0

    monkeypatch.setattr(app_module, "AssetDownloadDialog", FakeDialog)
    stt_asset = _asset("vosk", kind="stt")
    opt_asset = replace(
        _asset("nemo", kind="stt", dest="models/nemo"),
        optional=True,
        required_on=(),
    )
    manager = FakeManager(
        missing_required=[stt_asset],
        missing_optional=[opt_asset],
        data_dir=tmp_path / "data",
    )
    window = MainWindow(_assistant(tmp_path), asset_manager=manager)
    window._wake_timer.stop()
    window.maybe_prompt_missing_assets()
    assert len(created) == 1
    assert created[0].assets == (stt_asset,)
    assert created[0].optional_assets == (opt_asset,)
    assert created[0].ran is True

    manager._missing_required.clear()
    window.maybe_prompt_missing_assets()
    assert len(created) == 1
    window.close()


def test_check_models_without_manager_reports_status(qapp, tmp_path):
    window = MainWindow(_assistant(tmp_path))
    window._wake_timer.stop()
    window._check_models()
    assert "no está configurada" in window._status.text()
    window.close()


def test_dialog_solo_opcionales_muestra_resumen_correcto(qapp, tmp_path):
    optional = replace(
        _asset("nemo", kind="stt", dest="models/nemo"),
        optional=True,
        required_on=(),
    )
    dialog = AssetDownloadDialog(
        [], tmp_path / "data", lambda *a, **k: [], optional_assets=[optional]
    )
    assert dialog.summary_label.text() == "No faltan modelos necesarios."
    labels = [label.text() for label in dialog.findChildren(QLabel)]
    assert any("opcionales" in text for text in labels)
    assert len(dialog._optional_checks) == 1
    dialog.close()


def test_main_window_avisa_si_faltan_voces_pero_no_deshabilita_mic(
    qapp, tmp_path
):
    voice_asset = _asset(
        "voz", kind="tts-voice", dest="voices/voz.onnx"
    )
    manager = FakeManager(
        missing_required=[voice_asset], data_dir=tmp_path / "data"
    )
    window = MainWindow(_assistant(tmp_path), asset_manager=manager)
    window._wake_timer.stop()
    window.show()
    qapp.processEvents()
    assert window._stt_assets_missing is False
    assert window._assets_warning.isVisible() is True
    assert "voz del sistema" in window._assets_warning.text()
    assert window._mic_btn.isEnabled() is True
    window.close()
