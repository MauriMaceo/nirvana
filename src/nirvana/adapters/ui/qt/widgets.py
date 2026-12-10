"""Widgets del chat: burbujas de mensaje y vista desplazable."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .markdown import render_markdown, render_plain


class MessageBubble(QFrame):
    """Una burbuja de usuario o del asistente."""

    def __init__(
        self,
        role: str,
        sender: str,
        theme: str = "light",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.role = role
        self._theme = theme
        self._raw = ""
        self.setObjectName(
            "UserBubble" if role == "user" else "AssistantBubble"
        )
        self.setMaximumWidth(720)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 12)
        layout.setSpacing(3)

        self._sender = QLabel(sender)
        self._sender.setObjectName(
            "UserSender" if role == "user" else "SenderLabel"
        )
        self._text = QLabel()
        self._text.setObjectName(
            "UserText" if role == "user" else "AssistantText"
        )
        self._text.setWordWrap(True)
        self._text.setTextFormat(Qt.TextFormat.RichText)
        self._text.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        self._text.setSizePolicy(
            QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred
        )

        layout.addWidget(self._sender)
        layout.addWidget(self._text)

    def set_streaming_text(self, text: str) -> None:
        self._raw = text
        self._text.setText(render_plain(text, self._theme))

    def set_final_text(self, text: str) -> None:
        self._raw = text
        if self.role == "user":
            self._text.setText(render_plain(text, self._theme))
        else:
            self._text.setText(render_markdown(text, self._theme))

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        if self._raw:
            self.set_final_text(self._raw)


class ChatView(QScrollArea):
    """Lista vertical de burbujas con estado vacío."""

    def __init__(self, theme: str = "light", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._theme = theme
        self.setObjectName("ChatScroll")
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )

        self._container = QWidget()
        self._container.setObjectName("ChatContainer")
        self._layout = QVBoxLayout(self._container)
        self._layout.setContentsMargins(26, 22, 26, 22)
        self._layout.setSpacing(16)
        self._layout.addStretch(1)
        self.setWidget(self._container)

        self._bubbles: list[MessageBubble] = []
        self._empty: QWidget | None = None
        self._empty_title: QLabel | None = None
        self._empty_hint: QLabel | None = None
        self._empty_avatar: QLabel | None = None

    # --- contenido -----------------------------------------------------

    def show_empty(self, assistant_name: str, hint: str) -> None:
        self._remove_empty()
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 64, 0, 0)
        layout.setSpacing(12)
        layout.setAlignment(Qt.AlignmentFlag.AlignHCenter)

        avatar = QLabel((assistant_name[:1] or "N").upper())
        avatar.setObjectName("EmptyAvatar")
        avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        avatar.setFixedSize(68, 68)

        title = QLabel(f"Hola, soy {assistant_name}")
        title.setObjectName("EmptyTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint_label = QLabel(hint)
        hint_label.setObjectName("EmptyHint")
        hint_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint_label.setWordWrap(True)
        hint_label.setMaximumWidth(520)

        layout.addWidget(
            avatar, 0, Qt.AlignmentFlag.AlignHCenter
        )
        layout.addWidget(title)
        layout.addWidget(hint_label)
        layout.addStretch(1)

        self._layout.insertWidget(0, widget)
        self._empty = widget
        self._empty_title = title
        self._empty_hint = hint_label
        self._empty_avatar = avatar

    def set_empty_name(self, assistant_name: str) -> None:
        if self._empty_title is not None:
            self._empty_title.setText(f"Hola, soy {assistant_name}")
        if self._empty_avatar is not None:
            self._empty_avatar.setText(
                (assistant_name[:1] or "N").upper()
            )

    def add_message(
        self, role: str, sender: str, text: str
    ) -> MessageBubble:
        bubble = self._add_bubble(role, sender)
        bubble.set_final_text(text)
        self.scroll_to_bottom()
        return bubble

    def add_stream_bubble(self, role: str, sender: str) -> MessageBubble:
        bubble = self._add_bubble(role, sender)
        self.scroll_to_bottom()
        return bubble

    def _add_bubble(self, role: str, sender: str) -> MessageBubble:
        self._remove_empty()
        bubble = MessageBubble(role, sender, self._theme)
        row = QWidget()
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.setSpacing(0)
        if role == "user":
            row_layout.addStretch(1)
            row_layout.addWidget(bubble, 0)
        else:
            row_layout.addWidget(bubble, 0)
            row_layout.addStretch(1)

        self._layout.insertWidget(self._layout.count() - 1, row)
        self._bubbles.append(bubble)
        return bubble

    def clear(self, assistant_name: str, hint: str) -> None:
        while self._layout.count() > 1:
            item = self._layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.deleteLater()
        self._bubbles.clear()
        self._empty = None
        self._empty_title = None
        self._empty_hint = None
        self._empty_avatar = None
        self.show_empty(assistant_name, hint)

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        for bubble in self._bubbles:
            bubble.set_theme(theme)

    def scroll_to_bottom(self) -> None:
        QTimer.singleShot(0, self._do_scroll)

    def _do_scroll(self) -> None:
        bar = self.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _remove_empty(self) -> None:
        if self._empty is None:
            return
        self._layout.removeWidget(self._empty)
        self._empty.hide()
        self._empty.deleteLater()
        self._empty = None
        self._empty_title = None
        self._empty_hint = None
        self._empty_avatar = None
