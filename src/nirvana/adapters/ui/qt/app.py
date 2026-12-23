"""Ventana principal de Nirvana con PySide6/Qt 6."""

from __future__ import annotations

import sys
import threading

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import (
    QAction,
    QColor,
    QFont,
    QIcon,
    QPainter,
    QPalette,
    QPixmap,
)
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QSystemTrayIcon,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ....adapters.tts.piper import PiperTTS
from ....config import icons_dir
from ....core.assistant import Assistant
from .assets_dialog import AssetDownloadDialog
from .settings import SettingsDialog
from .theme import build_qss, colors
from .widgets import ChatView


def _build_palette(theme: str) -> QPalette:
    """Paleta nativa para que Fusion dibuje bien los controles en oscuro."""
    c = colors(theme)
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(c["bg"]))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(c["text"]))
    palette.setColor(QPalette.ColorRole.Base, QColor(c["input_bg"]))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor(c["panel_alt"]))
    palette.setColor(QPalette.ColorRole.Text, QColor(c["text"]))
    palette.setColor(QPalette.ColorRole.Button, QColor(c["panel"]))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(c["text"]))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(c["panel"]))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor(c["text"]))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(c["accent"]))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
    palette.setColor(
        QPalette.ColorRole.PlaceholderText, QColor(c["muted"])
    )
    palette.setColor(QPalette.ColorRole.Link, QColor(c["accent"]))
    return palette


class StreamWorker(QObject):
    """Consume el stream del LLM y, opcionalmente, lo convierte en voz."""

    token = Signal(str)
    done = Signal(str)
    cancelled = Signal(str)
    error = Signal(str)

    def __init__(
        self,
        assistant: Assistant,
        text: str,
        speak: bool,
        cancel: threading.Event,
    ) -> None:
        super().__init__()
        self._assistant = assistant
        self._text = text
        self._speak = speak
        self._cancel = cancel

    def run(self) -> None:
        sink = None
        parts: list[str] = []
        try:
            if self._speak:
                sink = self._assistant.open_speech_sink()
            generator = self._assistant.stream_reply(self._text)
            cancelled = False
            try:
                for token in generator:
                    if self._cancel.is_set():
                        cancelled = True
                        break
                    if not token:
                        continue
                    parts.append(token)
                    self.token.emit(token)
                    if sink is not None:
                        sink.feed(token)
            finally:
                generator.close()
            if cancelled:
                if sink is not None:
                    sink.cancel()
                self.cancelled.emit("".join(parts))
                return
            if sink is not None:
                sink.close()
            self.done.emit("".join(parts))
        except Exception as exc:
            if sink is not None:
                try:
                    sink.cancel()
                except Exception:
                    pass
            self.error.emit(f"{type(exc).__name__}: {exc}")


class ListenWorker(QObject):
    """Ejecuta el STT en un hilo y emite sus eventos."""

    partial = Signal(str)
    speech_end = Signal()
    done = Signal(str)
    error = Signal(str)

    def __init__(self, assistant: Assistant) -> None:
        super().__init__()
        self._assistant = assistant

    def run(self) -> None:
        try:
            text = self._assistant.listen(
                on_partial=self.partial.emit,
                on_speech_end=self.speech_end.emit,
            )
            self.done.emit(text)
        except Exception as exc:
            self.error.emit(f"{type(exc).__name__}: {exc}")


class MainWindow(QMainWindow):
    wake_detected = Signal()

    def __init__(self, assistant: Assistant, *, asset_manager=None) -> None:
        super().__init__()
        self.assistant = assistant
        self._asset_manager = asset_manager
        self._stt_assets_missing = False
        self._theme = assistant.config.ui.theme
        self._busy = False
        self._listening = False
        self._closing = False
        self._really_quit = False
        self._wake_running = False
        self._wake_failed = False
        self._wake_dead_ticks = 0
        self._settings_open = False
        self._wake_word_key: tuple[str, ...] = ()
        self._tray: QSystemTrayIcon | None = None
        self._wake_action: QAction | None = None
        self._stream_bubble = None
        self._stream_text = ""
        self._stream_worker: StreamWorker | None = None
        self._listen_worker: ListenWorker | None = None
        self._preview_tts: PiperTTS | None = None
        self._cancel_event: threading.Event | None = None
        self._pending_text = ""
        self._pending_speak = False

        self._build_ui()
        self._refresh_asset_state()
        self._apply_theme()
        self._update_header()
        self._show_welcome()
        self._setup_tray()
        self.wake_detected.connect(self._on_wake_detected)
        self._wake_timer = QTimer(self)
        self._wake_timer.setInterval(700)
        self._wake_timer.timeout.connect(self._sync_wake)
        self._wake_timer.start()

        self.assistant.preload()
        self._sync_wake()

    #//--- construcción --------------------------------------------------//

    def _build_ui(self) -> None:
        self.setMinimumSize(760, 560)
        self.resize(980, 720)

        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        layout.addWidget(self._build_header())
        self._assets_warning = QLabel("")
        self._assets_warning.setObjectName("AssetsWarning")
        self._assets_warning.setWordWrap(True)
        self._assets_warning.setStyleSheet(
            "background: #fff4e5; color: #7a4100; padding: 8px 18px;"
        )
        self._assets_warning.setVisible(False)
        layout.addWidget(self._assets_warning)
        self._chat = ChatView(self._theme)
        layout.addWidget(self._chat, 1)
        layout.addWidget(self._build_bottom())

    def _build_header(self) -> QWidget:
        header = QWidget()
        header.setObjectName("Header")
        row = QHBoxLayout(header)
        row.setContentsMargins(22, 12, 18, 12)
        row.setSpacing(12)

        avatar = QLabel((self.assistant.config.profile.name[:1] or "N").upper())
        avatar.setObjectName("HeaderAvatar")
        avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        avatar.setFixedSize(34, 34)
        self._header_avatar = avatar
        row.addWidget(avatar, 0, Qt.AlignmentFlag.AlignVCenter)

        titles = QVBoxLayout()
        titles.setSpacing(1)
        title = QLabel("Nirvana")
        title.setObjectName("HeaderTitle")
        self._subtitle = QLabel()
        self._subtitle.setObjectName("HeaderSubtitle")
        titles.addWidget(title)
        titles.addWidget(self._subtitle)
        row.addLayout(titles, 0)

        row.addStretch(1)

        self._new_btn = QPushButton("Nueva conversación")
        self._new_btn.setObjectName("GhostButton")
        self._new_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._new_btn.clicked.connect(self._new_conversation)
        row.addWidget(self._new_btn, 0)

        self._theme_btn = QToolButton()
        self._theme_btn.setObjectName("IconButton")
        self._theme_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._theme_btn.clicked.connect(self._toggle_theme)
        row.addWidget(self._theme_btn, 0)

        self._settings_btn = QToolButton()
        self._settings_btn.setObjectName("IconButton")
        self._settings_btn.setText("⚙")
        self._settings_btn.setToolTip("Ajustes")
        self._settings_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._settings_btn.clicked.connect(self._open_settings)
        row.addWidget(self._settings_btn, 0)

        return header

    def _build_bottom(self) -> QWidget:
        bottom = QWidget()
        layout = QVBoxLayout(bottom)
        layout.setContentsMargins(22, 8, 22, 18)
        layout.setSpacing(7)

        self._status = QLabel("")
        self._status.setObjectName("StatusLabel")
        layout.addWidget(self._status)

        row = QHBoxLayout()
        row.setSpacing(9)

        self._input = QLineEdit()
        self._input.setObjectName("Input")
        self._input.setPlaceholderText("Escribe tu mensaje…")
        self._input.setClearButtonEnabled(True)
        self._input.returnPressed.connect(self._send)
        row.addWidget(self._input, 1)

        self._mic_btn = QToolButton()
        self._mic_btn.setObjectName("IconButton")
        self._mic_btn.setText("🎙")
        self._mic_btn.setToolTip(
            "Hablar por micrófono"
            if self.assistant.has_stt
            else "Reconocimiento de voz no disponible"
        )
        self._mic_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._mic_btn.setEnabled(self.assistant.has_stt)
        self._mic_btn.clicked.connect(self._toggle_mic)
        row.addWidget(self._mic_btn, 0)

        self._send_btn = QPushButton("Enviar")
        self._send_btn.setObjectName("SendButton")
        self._send_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._send_btn.clicked.connect(self._send)
        row.addWidget(self._send_btn, 0)

        layout.addLayout(row)
        return bottom

    #//--- tema y estado -------------------------------------------------//

    def _apply_theme(self) -> None:
        font_size = self.assistant.config.ui.font_size
        self.setStyleSheet(build_qss(self._theme, font_size))
        self._chat.set_theme(self._theme)
        app = QApplication.instance()
        if app is not None:
            app.setPalette(_build_palette(self._theme))
        self._update_theme_button()

    def _update_theme_button(self) -> None:
        if not hasattr(self, "_theme_btn"):
            return
        dark = self._theme == "dark"
        self._theme_btn.setText("☀" if dark else "☾")
        self._theme_btn.setToolTip(
            "Cambiar a tema claro" if dark else "Cambiar a tema oscuro"
        )

    def _toggle_theme(self) -> None:
        try:
            config = self.assistant.config
            config.ui.theme = "dark" if self._theme == "light" else "light"
            self.assistant.apply_config(config)
        except Exception as exc:
            self._set_status(f"No se pudo cambiar el tema: {exc}")
            return
        self._theme = self.assistant.config.ui.theme
        self._apply_theme()
        self._set_status(
            "Tema oscuro." if self._theme == "dark" else "Tema claro."
        )
        QTimer.singleShot(1800, self._clear_status)

    def _update_header(self) -> None:
        config = self.assistant.config
        voice = self.assistant.voice
        name = config.profile.name
        voice_label = voice.label if voice is not None else "sin voz"
        self._subtitle.setText(
            f"{name} · Voz: {voice_label} · {config.llm.provider} · "
            f"{config.llm.model}"
        )
        self.setWindowTitle(f"Nirvana — {name}")
        self._chat.set_empty_name(name)
        if hasattr(self, "_header_avatar"):
            self._header_avatar.setText((name[:1] or "N").upper())

    def _welcome_hint(self) -> str:
        if not self.assistant.has_api_key():
            return (
                "Configura tu clave de Groq en ⚙ para empezar. "
                "También puedes escribir o hablar cuando esté lista."
            )
        return "Escribe abajo o pulsa 🎙 para hablar."

    def _show_welcome(self) -> None:
        self._chat.show_empty(
            self.assistant.config.profile.name, self._welcome_hint()
        )

    def _set_status(self, text: str) -> None:
        self._status.setText(text)

    def _refresh_controls(self) -> None:
        """Habilita lo que tenga sentido según el estado actual.

        Durante una respuesta se permite interrumpir con el micrófono o con
        un mensaje nuevo; durante la escucha no se acepta texto.
        """
        listening = self._listening and not self._closing
        self._input.setEnabled(not listening and not self._closing)
        self._send_btn.setEnabled(not listening and not self._closing)
        stt_available = self.assistant.has_stt and not self._stt_assets_missing
        self._mic_btn.setEnabled(
            stt_available and not listening and not self._closing
        )

    def _set_recording(self, recording: bool) -> None:
        self._mic_btn.setProperty("recording", recording)
        style = self._mic_btn.style()
        style.unpolish(self._mic_btn)
        style.polish(self._mic_btn)

    #//--- bandeja y conversación automática -----------------------------//

    def _tray_icon(self) -> QIcon:
        #//Icono de bandeja: variante small de Nirvana segun el tema//
        stem = "nirvana-light" if self._theme == "dark" else "nirvana"
        icon_path = icons_dir() / f"{stem}-24.png"
        if icon_path.exists():
            return QIcon(str(icon_path))
        size = 64
        pix = QPixmap(size, size)
        pix.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pix)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#5b5bd6"))
            painter.drawEllipse(6, 6, size - 12, size - 12)
            initial = (self.assistant.config.profile.name[:1] or "N").upper()
            font = QFont()
            font.setBold(True)
            font.setPixelSize(32)
            painter.setFont(font)
            painter.setPen(QColor("#ffffff"))
            painter.drawText(
                pix.rect(), Qt.AlignmentFlag.AlignCenter, initial
            )
        finally:
            painter.end()
        return QIcon(pix)

    def _setup_tray(self) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        tray = QSystemTrayIcon(self._tray_icon(), self)
        tray.setToolTip("Nirvana")

        menu = QMenu(self)
        show_action = QAction("Mostrar ventana", self)
        show_action.triggered.connect(self._show_window)
        listen_action = QAction("Escuchar ahora", self)
        listen_action.triggered.connect(self._listen_now)
        wake_action = QAction("Conversación automática", self)
        wake_action.setCheckable(True)
        wake_action.setChecked(self.assistant.config.wake.enabled)
        wake_action.toggled.connect(self._set_wake_enabled)
        quit_action = QAction("Salir", self)
        quit_action.triggered.connect(self._quit_app)

        menu.addAction(show_action)
        menu.addAction(listen_action)
        menu.addSeparator()
        menu.addAction(wake_action)
        menu.addSeparator()
        menu.addAction(quit_action)

        tray.setContextMenu(menu)
        tray.activated.connect(self._on_tray_activated)
        tray.show()
        self._tray = tray
        self._wake_action = wake_action

    def _on_tray_activated(self, reason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self._show_window()

    @property
    def tray_available(self) -> bool:
        return self._tray is not None

    def _show_window(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _listen_now(self) -> None:
        if not self.assistant.has_stt or self._stt_assets_missing:
            self._set_status("Reconocimiento de voz no disponible.")
            return
        self._toggle_mic()

    def _quit_app(self) -> None:
        self._really_quit = True
        self.close()

    def _set_wake_enabled(self, enabled: bool) -> None:
        enabled = bool(enabled)
        try:
            config = self.assistant.config
            if config.wake.enabled != enabled:
                config.wake.enabled = enabled
                self.assistant.apply_config(config)
        except Exception as exc:
            QMessageBox.critical(
                self,
                "Conversación automática",
                f"No se pudo guardar el ajuste:\n{exc}",
            )
            if self._wake_action is not None:
                self._wake_action.blockSignals(True)
                self._wake_action.setChecked(not enabled)
                self._wake_action.blockSignals(False)
            return

        self._sync_wake(force=True)
        if enabled and not self.assistant.supports_wake_word:
            QMessageBox.information(
                self,
                "Conversación automática",
                "El reconocimiento por nombre necesita el modelo Vosk. "
                "Revisa la instalación del STT local.",
            )
        self._set_status(
            "Conversación automática activada."
            if enabled
            else "Conversación automática desactivada."
        )
        QTimer.singleShot(2500, self._clear_status)

    def _sync_wake(self, force: bool = False) -> None:
        """Arranca o pausa la escucha según el estado de la app."""
        if self._closing:
            return
        config = self.assistant.config
        should_listen = (
            config.wake.enabled
            and self.assistant.supports_wake_word
            and not self._stt_assets_missing
            and not self._settings_open
            and not self._busy
            and not self._listening
            and not self.assistant.is_speaking
        )

        if should_listen:
            if self._wake_running and not self.assistant.is_wake_running:
                self._wake_dead_ticks += 1
                if self._wake_dead_ticks >= 2:
                    self._wake_running = False
                    self._wake_failed = True
                    self._set_status(
                        "No se pudo mantener la escucha automática. "
                        "Revisa el micrófono y vuelve a activarla."
                    )
                return
            self._wake_dead_ticks = 0
            if self._wake_failed and not force:
                return
            if force:
                self._wake_failed = False
            words = tuple(self.assistant.wake_words())
            if (
                self._wake_running
                and words == self._wake_word_key
                and not force
            ):
                return
            if self._wake_running or force:
                self.assistant.stop_wake_listener()
                self._wake_running = False
            self._wake_word_key = words
            self._wake_running = self.assistant.start_wake_listener(
                self.wake_detected.emit
            )
            if self._tray is not None:
                if self._wake_running:
                    self._tray.setToolTip(
                        "Nirvana — di "
                        f"«{config.profile.name}» para escuchar"
                    )
                else:
                    self._tray.setToolTip("Nirvana")
        elif self._wake_running:
            self.assistant.stop_wake_listener()
            self._wake_running = False
            self._wake_word_key = ()
            if self._tray is not None:
                self._tray.setToolTip("Nirvana")
        else:
            self._wake_dead_ticks = 0

    def _on_wake_detected(self) -> None:
        if self._closing:
            return
        #//El hilo de activación terminó su trabajo: se espera su cierre//
        #//antes de abrir el micrófono para no chocar con el dispositivo.//
        self._wake_running = False
        self._wake_word_key = ()
        try:
            self.assistant.stop_wake_listener()
        except Exception:
            pass
        if self._busy or self._listening:
            return
        #//En segundo plano no se abre la ventana: se escucha y se responde//
        #//por voz sin interrumpir lo que el usuario esté haciendo.//
        if self._tray is not None and not self.isVisible():
            self._tray.setToolTip("Nirvana — te escucho…")
            self._set_status("🎤 Te escucho…")
        self._toggle_mic()

    def _clear_status(self) -> None:
        if not self._closing:
            self._set_status("")

    #//--- envío ---------------------------------------------------------//

    def _send(self) -> None:
        if self._listening:
            return
        text = self._input.text().strip()
        if not text:
            return
        self._input.clear()
        if self._busy:
            #//Interrupción por texto: se cancela el turno actual y este//
            #//mensaje arranca en cuanto el anterior termine de cerrarse.//
            self._pending_text = text
            self._pending_speak = False
            self._request_cancel()
            return
        self._start_turn(text, speak=False)

    def _request_cancel(self) -> None:
        if self._cancel_event is not None:
            self._cancel_event.set()
        try:
            self.assistant.stop_speaking()
        except Exception:
            pass

    def _stop_wake_now(self) -> None:
        if self._wake_running:
            try:
                self.assistant.stop_wake_listener()
            except Exception:
                pass
        self._wake_running = False
        self._wake_word_key = ()

    def _start_turn(self, text: str, *, speak: bool) -> None:
        if self._busy:
            return
        try:
            self.assistant.stop_speaking()
        except Exception:
            pass

        self._busy = True
        self._stream_text = ""
        self._cancel_event = threading.Event()
        self._stop_wake_now()
        self._refresh_controls()
        self._set_status("Pensando…")

        self._chat.add_message(
            "user", "Tú", text
        )
        self._stream_bubble = self._chat.add_stream_bubble(
            "assistant", self.assistant.config.profile.name
        )

        worker = StreamWorker(
            self.assistant, text, speak, self._cancel_event
        )
        worker.token.connect(self._on_token)
        worker.done.connect(self._on_done)
        worker.cancelled.connect(self._on_cancelled)
        worker.error.connect(self._on_error)
        self._stream_worker = worker
        threading.Thread(target=worker.run, daemon=True).start()

    def _on_token(self, token: str) -> None:
        if self._closing:
            return
        self._stream_text += token
        if self._stream_bubble is not None:
            self._stream_bubble.set_streaming_text(self._stream_text)
            self._chat.scroll_to_bottom()
        self._set_status("Escribiendo…")

    def _on_done(self, full_text: str) -> None:
        if self._closing:
            return
        text = full_text or self._stream_text
        if self._stream_bubble is not None:
            self._stream_bubble.set_final_text(text)
        self._finish_turn()

    def _on_cancelled(self, partial_text: str) -> None:
        if self._closing:
            return
        text = partial_text or self._stream_text
        if self._stream_bubble is not None:
            if text.strip():
                self._stream_bubble.set_final_text(text)
            else:
                self._stream_bubble.set_final_text("_(interrumpido)_")
        self._finish_turn()

    def _on_error(self, message: str) -> None:
        if self._closing:
            return
        if self._stream_bubble is not None:
            if self._stream_text.strip():
                self._stream_bubble.set_final_text(self._stream_text)
            else:
                self._stream_bubble.set_final_text(
                    f"No se pudo obtener respuesta.\n\n{message}"
                )
        if self._stream_text.strip():
            self._chat.add_message(
                "assistant", "Sistema", f"[Error] {message}"
            )
        self._finish_turn()

    def _finish_turn(self) -> None:
        self._busy = False
        self._stream_worker = None
        self._stream_bubble = None
        self._stream_text = ""
        self._cancel_event = None
        self._update_header()

        if self._pending_text:
            text = self._pending_text
            speak = self._pending_speak
            self._pending_text = ""
            self._pending_speak = False
            self._refresh_controls()
            self._start_turn(text, speak=speak)
            return

        self._refresh_controls()
        self._set_status("")
        self._sync_wake()
        if not self._closing:
            self._input.setFocus()

    #//--- micrófono -----------------------------------------------------//

    def _toggle_mic(self) -> None:
        if (
            self._listening
            or self._closing
            or not self.assistant.has_stt
            or self._stt_assets_missing
        ):
            return
        if self._busy:
            #//Barge-in: corta la respuesta y el audio en curso.//
            self._request_cancel()
        self._stop_wake_now()
        self._listening = True
        self._set_recording(True)
        self._refresh_controls()
        self._set_status("🎤 Escuchando… habla ahora")

        worker = ListenWorker(self.assistant)
        worker.partial.connect(self._on_partial)
        worker.speech_end.connect(self._on_speech_end)
        worker.done.connect(self._on_transcription)
        worker.error.connect(self._on_stt_error)
        self._listen_worker = worker
        threading.Thread(target=worker.run, daemon=True).start()

    def _on_partial(self, text: str) -> None:
        if self._closing:
            return
        if text:
            self._set_status(f"🎤 {text}")

    def _on_speech_end(self) -> None:
        if self._closing:
            return
        self._set_status("🧠 Transcribiendo…")

    def _on_transcription(self, text: str) -> None:
        if self._closing:
            return
        self._listening = False
        self._listen_worker = None
        self._set_recording(False)
        self._refresh_controls()
        self._set_status("")
        self._sync_wake()
        text = (text or "").strip()
        if not text:
            self._chat.add_message(
                "assistant",
                "Sistema",
                "No se detectó voz. Inténtalo de nuevo.",
            )
            return
        if self._busy:
            #//El turno anterior aún se está cerrando tras el barge-in.//
            self._pending_text = text
            self._pending_speak = True
            return
        self._start_turn(text, speak=True)

    def _on_stt_error(self, message: str) -> None:
        if self._closing:
            return
        self._listening = False
        self._listen_worker = None
        self._set_recording(False)
        self._refresh_controls()
        self._set_status("")
        self._sync_wake()
        self._chat.add_message(
            "assistant", "Sistema", f"[Reconocimiento de voz] {message}"
        )

    #//--- acciones ------------------------------------------------------//

    def _new_conversation(self) -> None:
        if self._busy or self._listening:
            self._set_status("Espera a que termine el turno actual…")
            return
        try:
            self.assistant.stop_speaking()
        except Exception:
            pass
        self.assistant.reset_conversation()
        self._chat.clear(
            self.assistant.config.profile.name, self._welcome_hint()
        )

    def _open_settings(self) -> None:
        if self._busy or self._listening:
            self._set_status("Espera a que termine el turno actual…")
            return
        #//La escucha automática se pausa mientras el diálogo está abierto://
        #//la vista previa de voz podría activarla y abrir el micrófono.//
        self._settings_open = True
        self._stop_wake_now()
        try:
            dialog = SettingsDialog(
                self.assistant.config,
                self.assistant.catalog,
                self,
                calibrated_pause_seconds=(
                    self.assistant.calibrated_pause_seconds()
                ),
            )
            dialog.preview_requested.connect(self._preview_voice)
            dialog.check_models_requested.connect(
                lambda: self._check_models(parent=dialog)
            )
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return
            try:
                self.assistant.apply_config(dialog.result_config())
            except Exception as exc:
                QMessageBox.critical(
                    self,
                    "Ajustes",
                    f"No se pudo guardar la configuración:\n{exc}",
                )
                return

            config = self.assistant.config
            self._theme = config.ui.theme
            self._apply_theme()
            self._update_header()
            if self._tray is not None:
                self._tray.setIcon(self._tray_icon())
            if self._wake_action is not None:
                self._wake_action.blockSignals(True)
                self._wake_action.setChecked(config.wake.enabled)
                self._wake_action.blockSignals(False)
            self._set_status("Ajustes guardados.")
            QTimer.singleShot(2200, lambda: self._set_status(""))
            self._refresh_asset_state()
            self.assistant.preload()
        finally:
            self._settings_open = False
            self._sync_wake(force=True)

    def _refresh_asset_state(self) -> None:
        messages: list[str] = []
        stt_missing = False
        voice_missing = False
        if self._asset_manager is not None:
            try:
                missing = tuple(self._asset_manager.missing_required())
            except Exception:
                missing = ()
            stt_missing = any(
                getattr(asset, "kind", "") == "stt" for asset in missing
            )
            voice_missing = any(
                getattr(asset, "kind", "") == "tts-voice" for asset in missing
            )
            if stt_missing:
                messages.append(
                    "Faltan modelos de reconocimiento de voz: el micrófono "
                    "está deshabilitado hasta descargarlos."
                )
            if voice_missing:
                messages.append(
                    "Faltan voces de Piper: se usará la voz del sistema hasta "
                    "descargarlas."
                )
        self._stt_assets_missing = stt_missing
        warning = getattr(self, "_assets_warning", None)
        if warning is not None:
            warning.setText(" ".join(messages))
            warning.setVisible(bool(messages))
        mic = getattr(self, "_mic_btn", None)
        if mic is not None:
            if not self.assistant.has_stt:
                tip = "Reconocimiento de voz no disponible"
            elif stt_missing:
                tip = "Reconocimiento de voz no disponible: faltan modelos"
            else:
                tip = "Hablar por micrófono"
            mic.setToolTip(tip)
        if stt_missing and getattr(self, "_wake_running", False):
            try:
                self.assistant.stop_wake_listener()
            except Exception:
                pass
            self._wake_running = False
            self._wake_word_key = ()
        if mic is not None:
            self._refresh_controls()

    def maybe_prompt_missing_assets(self) -> None:
        #//Primer arranque: solo interrumpe si falta algún asset requerido//
        if self._asset_manager is None:
            return
        try:
            missing = tuple(self._asset_manager.missing_required())
        except Exception:
            return
        if missing:
            self._check_models()

    def _check_models(self, *, parent=None) -> None:
        if self._asset_manager is None:
            self._set_status("La descarga de modelos no está configurada.")
            return
        try:
            missing_required = tuple(self._asset_manager.missing_required())
            missing_optional = tuple(self._asset_manager.missing_optional())
        except Exception as exc:
            self._set_status(f"No se pudo consultar el manifiesto: {exc}")
            return
        if not missing_required and not missing_optional:
            self._set_status("Todos los modelos necesarios están disponibles.")
            return
        dialog = AssetDownloadDialog(
            missing_required,
            self._asset_manager.data_dir,
            self._asset_manager.install,
            parent if parent is not None else self,
            optional_assets=missing_optional,
        )
        dialog.exec()
        self._refresh_asset_state()
        self._sync_wake(force=True)
        try:
            self.assistant.preload()
        except Exception:
            pass
        try:
            remaining = self._asset_manager.missing_required()
        except Exception:
            remaining = ()
        if remaining:
            self._set_status(
                "Aún faltan modelos. Puedes reintentar desde Ajustes → "
                "Comprobar modelos."
            )
        else:
            self._set_status("Modelos disponibles.")

    def _preview_voice(self, voice_id: str) -> None:
        voice = self.assistant.catalog.get(voice_id)
        if voice is None:
            return
        config = self.assistant.config
        try:
            self.assistant.stop_speaking()
        except Exception:
            pass
        if self._preview_tts is not None:
            try:
                self._preview_tts.shutdown()
            except Exception:
                pass
        preview = PiperTTS(voice, self.assistant.voices_dir, config.tts)
        self._preview_tts = preview
        if not preview.available:
            QMessageBox.information(
                self,
                "Voz no disponible",
                f"Falta el archivo {voice.filename} en:\n"
                f"{self.assistant.voices_dir}\n\n"
                "Descárgalo desde el catálogo de voces Piper para poder "
                "probarlo.",
            )
            return
        preview.speak(
            f"Hola, soy {config.profile.name}. Así suena mi voz.",
            wait=False,
        )

    def closeEvent(self, event) -> None:
        #//Cerrar la ventana no cierra la app: se oculta en la bandeja y//
        #//sigue funcionando en segundo plano (escucha y responde sin//
        #//ventana). Solo «Salir» del menú de la bandeja termina el proceso.//
        if (
            not self._really_quit
            and self._tray is not None
            and self._tray.isVisible()
        ):
            event.ignore()
            self.hide()
            if self.assistant.config.wake.enabled:
                mensaje = (
                    "Sigo escuchando en segundo plano. Di el nombre del "
                    "asistente o usa el icono de la bandeja para volver."
                )
            else:
                mensaje = (
                    "Sigo en segundo plano. Usa el icono de la bandeja "
                    "para volver o salir."
                )
            self._tray.showMessage(
                "Nirvana",
                mensaje,
                QSystemTrayIcon.MessageIcon.Information,
                4000,
            )
            self._sync_wake()
            return

        self._closing = True
        self._wake_timer.stop()
        try:
            self.assistant.stop_wake_listener()
        except Exception:
            pass
        try:
            self.assistant.stop_listening()
        except Exception:
            pass
        try:
            self.assistant.shutdown()
        except Exception:
            pass
        if self._preview_tts is not None:
            try:
                self._preview_tts.shutdown()
            except Exception:
                pass
        super().closeEvent(event)
        #//Con ``quitOnLastWindowClosed`` desactivado, «Salir» debe cerrar//
        #//el bucle de eventos de forma explícita.//
        if self._really_quit:
            app = QApplication.instance()
            if app is not None:
                app.quit()


def run(
    assistant: Assistant,
    *,
    background: bool = False,
    asset_manager=None,
) -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Nirvana")
    app.setOrganizationName("Nirvana")
    app.setStyle("Fusion")
    family = "Segoe UI" if sys.platform == "win32" else "Noto Sans"
    app.setFont(QFont(family, 10))
    #//Icono de la aplicacion: carta con corazon invertido, tinta por tema//
    stem = "nirvana-light" if assistant.config.ui.theme == "dark" else "nirvana"
    window_icon = icons_dir() / f"{stem}-256.png"
    if window_icon.exists():
        app.setWindowIcon(QIcon(str(window_icon)))

    window = MainWindow(assistant, asset_manager=asset_manager)
    #//Si hay bandeja, cerrar la ventana la oculta y la app sigue viva en//
    #//segundo plano. Sin bandeja no habría forma de recuperarla, así que//
    #//se mantiene el cierre normal (la app termina).//
    app.setQuitOnLastWindowClosed(not window.tray_available)
    #//``--background`` arranca solo en la bandeja. Si no hay bandeja en el//
    #//escritorio, se muestra la ventana para que la app sea utilizable.//
    if not background or not window.tray_available:
        window.show()
    if asset_manager is not None:
        QTimer.singleShot(0, window.maybe_prompt_missing_assets)
    return app.exec()
