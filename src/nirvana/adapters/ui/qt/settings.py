"""Diálogo de ajustes: nombre, voz, género y modelo conversacional."""

from __future__ import annotations

import copy
import os

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ....core.models import (
    GENDER_LABELS,
    GENDERS,
    LANGUAGE_LABELS,
    LANGUAGES,
    AppConfig,
    LLMSettings,
    Voice,
)
from ....config import VoiceCatalog, resolve_api_key, resolve_base_url


class SettingsDialog(QDialog):
    """Editor de la configuración persistente."""

    preview_requested = Signal(str)
    check_models_requested = Signal()

    def __init__(
        self,
        config: AppConfig,
        catalog: VoiceCatalog,
        parent: QWidget | None = None,
        *,
        calibrated_pause_seconds: float | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Ajustes de Nirvana")
        self.setModal(True)
        self.setMinimumSize(560, 520)
        self.resize(620, 700)

        self._config = copy.deepcopy(config)
        self._catalog = catalog
        self._result_config: AppConfig | None = None
        self._calibrated_pause_seconds = calibrated_pause_seconds
        #//LocalSTT detecta el override; aqui solo se refleja en la nota//
        self._pause_overridden = bool(
            os.environ.get("NIRVANA_STT_PAUSA", "").strip()
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        scroll = QScrollArea()
        scroll.setObjectName("SettingsScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )

        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 4, 0)
        content_layout.setSpacing(10)
        content_layout.addWidget(self._build_identity_group())
        content_layout.addWidget(self._build_model_group())
        content_layout.addWidget(self._build_voice_group())
        content_layout.addWidget(self._build_wake_group())
        content_layout.addWidget(self._build_appearance_group())

        self._note_label = QLabel(
            "La configuración se guarda en un TOML local. La clave API "
            "queda en tu equipo con permisos restringidos; si la dejas "
            "vacía se usa la variable de entorno del proveedor."
        )
        self._note_label.setObjectName("FieldHint")
        self._note_label.setWordWrap(True)
        content_layout.addWidget(self._note_label)
        content_layout.addStretch(1)

        scroll.setWidget(content)
        root.addWidget(scroll, 1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Save).setText("Guardar")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

        self._load_values()

    #//--- construcción --------------------------------------------------//

    def _build_identity_group(self) -> QGroupBox:
        group = QGroupBox("Asistente")
        form = QFormLayout(group)
        form.setContentsMargins(10, 12, 10, 8)
        form.setSpacing(9)

        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("Nirvana")
        form.addRow("Nombre", self.name_edit)

        self.language_combo = QComboBox()
        for code in LANGUAGES:
            self.language_combo.addItem(LANGUAGE_LABELS.get(code, code), code)
        self.language_combo.currentIndexChanged.connect(
            lambda _: self._refresh_voices()
        )
        form.addRow("Idioma", self.language_combo)

        self.gender_combo = QComboBox()
        for code in GENDERS:
            self.gender_combo.addItem(GENDER_LABELS.get(code, code), code)
        self.gender_combo.currentIndexChanged.connect(
            lambda _: self._refresh_voices()
        )
        form.addRow("Género de la voz", self.gender_combo)

        return group

    def _build_model_group(self) -> QGroupBox:
        group = QGroupBox("Modelo conversacional")
        form = QFormLayout(group)
        form.setContentsMargins(10, 12, 10, 8)
        form.setSpacing(9)

        self.provider_combo = QComboBox()
        self.provider_combo.addItem("Groq", "groq")
        self.provider_combo.addItem("OpenAI-compatible", "openai")
        self.provider_combo.currentIndexChanged.connect(
            lambda _: self._update_provider_state()
        )
        form.addRow("Proveedor", self.provider_combo)

        self.model_combo = QComboBox()
        self.model_combo.setEditable(True)
        self.model_combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        from ....adapters.llm.groq import KNOWN_MODELS

        for model in KNOWN_MODELS:
            self.model_combo.addItem(model)
        form.addRow("Modelo", self.model_combo)

        self.base_url_edit = QLineEdit()
        self.base_url_edit.setPlaceholderText(
            "http://localhost:11434/v1 (Ollama), "
            "http://localhost:8000/v1 (vLLM)"
        )
        self.base_url_edit.textChanged.connect(
            lambda _: self._update_provider_state()
        )
        form.addRow("URL base", self.base_url_edit)
        self._base_url_label = form.labelForField(self.base_url_edit)

        self.api_key_edit = QLineEdit()
        self.api_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key_edit.textChanged.connect(
            lambda _: self._update_provider_state()
        )
        form.addRow("Clave API", self.api_key_edit)

        self.provider_warning = QLabel()
        self.provider_warning.setObjectName("FieldHint")
        self.provider_warning.setWordWrap(True)
        self.provider_warning.setVisible(False)
        form.addRow("", self.provider_warning)

        return group

    def _build_voice_group(self) -> QGroupBox:
        group = QGroupBox("Voz")
        form = QFormLayout(group)
        form.setContentsMargins(10, 12, 10, 8)
        form.setSpacing(9)

        voice_row = QHBoxLayout()
        voice_row.setSpacing(8)
        self.voice_combo = QComboBox()
        self.voice_combo.setMinimumWidth(300)
        self.voice_combo.currentIndexChanged.connect(self._update_preview_state)
        voice_row.addWidget(self.voice_combo, 1)
        self.preview_btn = QPushButton("Probar")
        self.preview_btn.setObjectName("GhostButton")
        self.preview_btn.setToolTip("Escuchar una muestra de la voz elegida")
        self.preview_btn.clicked.connect(self._preview)
        voice_row.addWidget(self.preview_btn, 0)
        form.addRow("Voz", voice_row)

        self.tts_check = QCheckBox("Responder con audio cuando la entrada sea por micrófono")
        form.addRow("", self.tts_check)

        self.check_models_btn = QPushButton("Comprobar modelos")
        self.check_models_btn.setToolTip(
            "Buscar modelos o voces que falten y reintentar su descarga"
        )
        self.check_models_btn.clicked.connect(
            self.check_models_requested.emit
        )
        form.addRow("Modelos descargables", self.check_models_btn)

        self.pause_value_label = QLabel()
        self.pause_value_label.setObjectName("PauseCalibratedValue")
        form.addRow("", self.pause_value_label)

        self.pause_hint_label = QLabel(
            "Se calcula automáticamente a partir de tus pausas al hablar."
        )
        self.pause_hint_label.setObjectName("FieldHint")
        self.pause_hint_label.setWordWrap(True)
        form.addRow("", self.pause_hint_label)

        self.pause_override_label = QLabel("Fijado por variable de entorno")
        self.pause_override_label.setObjectName("FieldHint")
        form.addRow("", self.pause_override_label)
        return group

    def _build_wake_group(self) -> QGroupBox:
        group = QGroupBox("Conversación automática")
        form = QFormLayout(group)
        form.setContentsMargins(10, 12, 10, 8)
        form.setSpacing(9)

        self.wake_check = QCheckBox(
            "Escuchar el nombre del asistente en segundo plano"
        )
        self.wake_check.toggled.connect(self._update_wake_state)
        form.addRow("", self.wake_check)

        self.wake_phrases = QLineEdit()
        self.wake_phrases.setPlaceholderText(
            "Alias separados por comas (opcional)"
        )
        form.addRow("Otras palabras", self.wake_phrases)

        hint = QLabel(
            f"Di «{self._config.profile.name}» y la app empezará a "
            "escuchar tu pregunta. Se pausa sola mientras habla o "
            "responde. El icono de la bandeja permite activarla y "
            "mostrar la ventana."
        )
        hint.setObjectName("FieldHint")
        hint.setWordWrap(True)
        form.addRow("", hint)

        return group

    def _build_appearance_group(self) -> QGroupBox:
        group = QGroupBox("Apariencia")
        form = QFormLayout(group)
        form.setContentsMargins(10, 12, 10, 8)
        form.setSpacing(9)

        self.theme_combo = QComboBox()
        self.theme_combo.addItem("Claro", "light")
        self.theme_combo.addItem("Oscuro", "dark")
        form.addRow("Tema", self.theme_combo)

        self.font_spin = QSpinBox()
        self.font_spin.setRange(10, 24)
        self.font_spin.setSuffix(" px")
        form.addRow("Tamaño del texto", self.font_spin)
        return group

    #//--- datos ---------------------------------------------------------//

    def _load_values(self) -> None:
        profile = self._config.profile
        self.name_edit.setText(profile.name)
        self._select_data(self.language_combo, profile.language)
        self._select_data(self.gender_combo, profile.gender)
        self._refresh_voices(preferred=profile.voice_id)

        self._select_data(self.provider_combo, self._config.llm.provider)
        self.model_combo.setCurrentText(self._config.llm.model)
        self.base_url_edit.setText(self._config.llm.base_url)
        self.api_key_edit.setText(self._config.llm.api_key)
        self._update_provider_state()

        self.tts_check.setChecked(self._config.tts.enabled)
        self.wake_check.setChecked(self._config.wake.enabled)
        self.wake_phrases.setText(self._config.wake.phrases)
        self._update_wake_state(self._config.wake.enabled)
        self._select_data(self.theme_combo, self._config.ui.theme)
        self.font_spin.setValue(self._config.ui.font_size)
        self._update_pause_state()

    def _update_provider_state(self) -> None:
        if not hasattr(self, "base_url_edit"):
            return
        provider = str(self.provider_combo.currentData() or "groq")
        openai_compat = provider == "openai"
        self.base_url_edit.setVisible(openai_compat)
        if self._base_url_label is not None:
            self._base_url_label.setVisible(openai_compat)

        if openai_compat:
            self.model_combo.lineEdit().setPlaceholderText(
                "gpt-4o-mini, llama3.1 (Ollama), modelo local…"
            )
            self.api_key_edit.setPlaceholderText(
                "Opcional en servidores locales; "
                "NIRVANA_OPENAI_API_KEY del entorno"
            )
            if hasattr(self, "_note_label"):
                self._note_label.setText(
                    "La configuración se guarda en un TOML local. La clave "
                    "API puede vivir aquí (permisos 0600) o resolverse desde "
                    "NIRVANA_OPENAI_API_KEY/OPENAI_API_KEY del entorno."
                )
        else:
            self.model_combo.lineEdit().setPlaceholderText(
                "qwen/qwen3.8-27b, llama-3.1-8b-instant"
            )
            self.api_key_edit.setPlaceholderText(
                "Usar NIRVANA_GROQ_API_KEY o GROQ_API_KEY si se deja vacía"
            )
            if hasattr(self, "_note_label"):
                self._note_label.setText(
                    "La configuración se guarda en un TOML local. La clave "
                    "API puede vivir aquí (permisos 0600) o resolverse desde "
                    "NIRVANA_GROQ_API_KEY/GROQ_API_KEY del entorno."
                )

        settings = LLMSettings(
            provider=provider,
            model=self.model_combo.currentText(),
            api_key=self.api_key_edit.text().strip(),
            base_url=self.base_url_edit.text().strip(),
        )
        warning = ""
        if openai_compat:
            if not resolve_base_url(settings):
                warning = (
                    "OpenAI-compatible necesita una URL base (por ejemplo "
                    "http://localhost:11434/v1 para Ollama). Puedes guardar "
                    "igual; el chat avisará al usarlo."
                )
        elif not resolve_api_key(settings):
            warning = (
                "Falta la clave API de Groq. Puedes guardar igual y "
                "añadirla más tarde."
            )
        self.provider_warning.setText(warning)
        self.provider_warning.setVisible(bool(warning))

    def _update_pause_state(self) -> None:
        value = self._calibrated_pause_seconds
        if value is None:
            self.pause_value_label.setText("Pausa de duda: —")
        else:
            self.pause_value_label.setText(
                f"Pausa de duda: {float(value):.2f} s"
            )
        overridden = self._pause_overridden and value is not None
        self.pause_hint_label.setVisible(not overridden)
        self.pause_override_label.setVisible(overridden)

    def _refresh_voices(self, preferred: str | None = None) -> None:
        if not hasattr(self, "voice_combo"):
            return
        if preferred is None:
            preferred = self.voice_combo.currentData()

        language = self.language_combo.currentData()
        gender = self.gender_combo.currentData()
        voices = self._catalog.filter(language=language, gender=gender)
        if not voices:
            #//Si no hay combinación exacta, mostrar todas las del idioma.//
            voices = self._catalog.filter(language=language)
        if not voices:
            voices = list(self._catalog.voices)

        self.voice_combo.blockSignals(True)
        self.voice_combo.clear()
        selected_index = 0
        for index, voice in enumerate(voices):
            self.voice_combo.addItem(self._voice_label(voice), voice.id)
            if voice.id == preferred:
                selected_index = index
        self.voice_combo.setCurrentIndex(selected_index if voices else -1)
        self.voice_combo.blockSignals(False)
        self._update_preview_state()

    @staticmethod
    def _voice_label(voice: Voice) -> str:
        quality = f" · {voice.quality}" if voice.quality else ""
        return (
            f"{voice.label} — {voice.language_label} · "
            f"{voice.gender_label}{quality}"
        )

    @staticmethod
    def _select_data(combo: QComboBox, value: str) -> None:
        index = combo.findData(value)
        if index >= 0:
            combo.setCurrentIndex(index)

    def _update_preview_state(self) -> None:
        self.preview_btn.setEnabled(bool(self.voice_combo.currentData()))

    def _update_wake_state(self, enabled: bool) -> None:
        self.wake_phrases.setEnabled(bool(enabled))

    def _preview(self) -> None:
        voice_id = self.voice_combo.currentData()
        if voice_id:
            self.preview_requested.emit(str(voice_id))

    #//--- resultado -----------------------------------------------------//

    def result_config(self) -> AppConfig:
        return self._result_config or copy.deepcopy(self._config)

    def accept(self) -> None:
        name = self.name_edit.text().strip()
        if not name:
            QMessageBox.warning(self, "Ajustes", "El asistente necesita un nombre.")
            self.name_edit.setFocus()
            return

        model = self.model_combo.currentText().strip()
        if not model:
            QMessageBox.warning(
                self, "Ajustes", "Indica el identificador del modelo."
            )
            self.model_combo.setFocus()
            return

        config = copy.deepcopy(self._config)
        config.profile.name = name
        config.profile.language = str(self.language_combo.currentData() or "es")
        config.profile.gender = str(self.gender_combo.currentData() or "female")
        config.profile.voice_id = str(self.voice_combo.currentData() or "")
        provider = str(self.provider_combo.currentData() or "groq")
        config.llm.provider = provider
        config.llm.model = model
        config.llm.api_key = self.api_key_edit.text().strip()
        config.llm.base_url = (
            self.base_url_edit.text().strip() if provider == "openai" else ""
        )
        config.tts.enabled = self.tts_check.isChecked()
        config.wake.enabled = self.wake_check.isChecked()
        config.wake.phrases = self.wake_phrases.text().strip()
        config.ui.theme = str(self.theme_combo.currentData() or "light")
        config.ui.font_size = self.font_spin.value()
        self._result_config = config.normalized()
        super().accept()
