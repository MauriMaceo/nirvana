from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication

import nirvana.config as config_module
from nirvana.adapters.ui.qt.settings import SettingsDialog
from nirvana.config import VoiceCatalog
from nirvana.core.models import AppConfig, LLMSettings


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


@pytest.fixture
def clean_env(monkeypatch):
    monkeypatch.setattr(config_module, "load_environment", lambda: None)
    for name in (
        "NIRVANA_GROQ_API_KEY",
        "GROQ_API_KEY",
        "NIRVANA_OPENAI_API_KEY",
        "OPENAI_API_KEY",
        "NIRVANA_OPENAI_BASE_URL",
        "OPENAI_BASE_URL",
    ):
        monkeypatch.delenv(name, raising=False)


def _catalog() -> VoiceCatalog:
    path = (
        Path(__file__).parent.parent / "src" / "nirvana" / "data" / "catalog.toml"
    )
    return VoiceCatalog.from_file(path)


def test_selector_alterna_base_url_y_placeholder(qapp, clean_env):
    dialog = SettingsDialog(AppConfig(), _catalog())
    dialog.show()
    qapp.processEvents()

    assert dialog.provider_combo.findData("groq") >= 0
    assert dialog.provider_combo.findData("openai") >= 0
    assert dialog.base_url_edit.isVisible() is False
    assert dialog._base_url_label.isVisible() is False
    groq_placeholder = dialog.model_combo.lineEdit().placeholderText()

    dialog.provider_combo.setCurrentIndex(
        dialog.provider_combo.findData("openai")
    )
    qapp.processEvents()
    assert dialog.base_url_edit.isVisible() is True
    assert dialog._base_url_label.isVisible() is True
    openai_placeholder = dialog.model_combo.lineEdit().placeholderText()
    assert openai_placeholder != groq_placeholder
    assert "Ollama" in openai_placeholder

    dialog.provider_combo.setCurrentIndex(
        dialog.provider_combo.findData("groq")
    )
    qapp.processEvents()
    assert dialog.base_url_edit.isVisible() is False
    dialog.close()


def test_openai_avisa_sin_base_url_pero_guarda_config(qapp, clean_env):
    dialog = SettingsDialog(AppConfig(), _catalog())
    dialog.show()
    qapp.processEvents()

    assert dialog.provider_warning.isVisible() is True
    assert "Groq" in dialog.provider_warning.text()

    dialog.provider_combo.setCurrentIndex(
        dialog.provider_combo.findData("openai")
    )
    dialog.model_combo.setCurrentText("llama3.1")
    qapp.processEvents()
    assert dialog.provider_warning.isVisible() is True
    assert "URL base" in dialog.provider_warning.text()

    dialog.base_url_edit.setText("http://localhost:11434/v1")
    qapp.processEvents()
    assert dialog.provider_warning.isVisible() is False

    dialog.accept()
    result = dialog.result_config()
    assert result.llm.provider == "openai"
    assert result.llm.model == "llama3.1"
    assert result.llm.base_url == "http://localhost:11434/v1"


def test_groq_sin_clave_avisa_pero_deja_guardar(qapp, clean_env):
    dialog = SettingsDialog(AppConfig(), _catalog())
    dialog.show()
    qapp.processEvents()
    assert dialog.provider_warning.isVisible() is True
    assert "clave API" in dialog.provider_warning.text()

    dialog.api_key_edit.setText("sk-groq")
    qapp.processEvents()
    assert dialog.provider_warning.isVisible() is False

    dialog.accept()
    result = dialog.result_config()
    assert result.llm.provider == "groq"
    assert result.llm.api_key == "sk-groq"
    assert result.llm.base_url == ""


def test_volver_a_groq_oculta_y_limpia_base_url_al_guardar(
    qapp, clean_env
):
    config = AppConfig(
        llm=LLMSettings(
            provider="openai",
            model="llama3.1",
            api_key="sk-groq",
            base_url="http://localhost:11434/v1",
        )
    )
    dialog = SettingsDialog(config, _catalog())
    dialog.show()
    qapp.processEvents()
    assert dialog.base_url_edit.isVisible() is True
    assert dialog.base_url_edit.text() == "http://localhost:11434/v1"

    dialog.provider_combo.setCurrentIndex(
        dialog.provider_combo.findData("groq")
    )
    qapp.processEvents()
    assert dialog.base_url_edit.isVisible() is False
    dialog.accept()
    result = dialog.result_config()
    assert result.llm.provider == "groq"
    assert result.llm.base_url == ""
