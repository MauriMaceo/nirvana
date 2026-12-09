"""Tema visual de la interfaz Qt (claro y oscuro)."""

from __future__ import annotations

LIGHT = {
    "bg": "#f4f5f9",
    "panel": "#ffffff",
    "panel_alt": "#f9fafb",
    "border": "#e3e6ec",
    "text": "#111827",
    "muted": "#6b7280",
    "accent": "#5b5bd6",
    "accent_hover": "#4a4ac4",
    "accent_soft": "#eef0ff",
    "user_bubble": "#5b5bd6",
    "user_text": "#ffffff",
    "assistant_bubble": "#ffffff",
    "assistant_text": "#1f2937",
    "input_bg": "#ffffff",
    "code_bg": "#eef2ff",
    "math": "#4c1d95",
    "danger": "#dc2626",
    "ok": "#059669",
}

DARK = {
    "bg": "#0f1117",
    "panel": "#171a23",
    "panel_alt": "#1b1f2a",
    "border": "#2a3040",
    "text": "#f3f4f6",
    "muted": "#9ca3af",
    "accent": "#818cf8",
    "accent_hover": "#a5b4fc",
    "accent_soft": "#1e1b4b",
    "user_bubble": "#6366f1",
    "user_text": "#ffffff",
    "assistant_bubble": "#171a23",
    "assistant_text": "#e5e7eb",
    "input_bg": "#1a1e28",
    "code_bg": "#1e2433",
    "math": "#c4b5fd",
    "danger": "#f87171",
    "ok": "#34d399",
}


def colors(theme: str) -> dict[str, str]:
    return DARK if theme == "dark" else LIGHT


def build_qss(theme: str) -> str:
    c = colors(theme)
    return f"""
    QMainWindow, #Root {{
        background-color: {c['bg']};
    }}
    #Header {{
        background-color: {c['panel']};
        border-bottom: 1px solid {c['border']};
    }}
    #HeaderTitle {{
        color: {c['text']};
        font-size: 17px;
        font-weight: 700;
    }}
    #HeaderSubtitle {{
        color: {c['muted']};
        font-size: 12px;
    }}
    #AccentDot {{
        background-color: {c['accent']};
        border-radius: 5px;
        min-width: 10px;
        max-width: 10px;
        min-height: 10px;
        max-height: 10px;
    }}
    #ChatScroll, #ChatContainer {{
        background-color: transparent;
        border: none;
    }}
    QFrame#UserBubble {{
        background-color: {c['user_bubble']};
        border: none;
        border-radius: 16px;
    }}
    QFrame#AssistantBubble {{
        background-color: {c['assistant_bubble']};
        border: 1px solid {c['border']};
        border-radius: 16px;
    }}
    QLabel#UserText {{
        color: {c['user_text']};
        font-size: 14px;
    }}
    QLabel#AssistantText {{
        color: {c['assistant_text']};
        font-size: 14px;
    }}
    QLabel#SenderLabel {{
        color: {c['muted']};
        font-size: 11px;
        font-weight: 600;
        padding-left: 4px;
        padding-right: 4px;
    }}
    QLabel#StatusLabel {{
        color: {c['muted']};
        font-size: 12px;
        padding-left: 6px;
    }}
    QLabel#EmptyTitle {{
        color: {c['text']};
        font-size: 22px;
        font-weight: 700;
    }}
    QLabel#EmptyHint {{
        color: {c['muted']};
        font-size: 13px;
    }}
    QLineEdit#Input {{
        background-color: {c['input_bg']};
        color: {c['text']};
        border: 1px solid {c['border']};
        border-radius: 12px;
        padding: 11px 14px;
        font-size: 14px;
        selection-background-color: {c['accent']};
    }}
    QLineEdit#Input:focus {{
        border: 1px solid {c['accent']};
    }}
    QPushButton#SendButton {{
        background-color: {c['accent']};
        color: #ffffff;
        border: none;
        border-radius: 12px;
        padding: 11px 20px;
        font-size: 14px;
        font-weight: 600;
    }}
    QPushButton#SendButton:hover {{
        background-color: {c['accent_hover']};
    }}
    QPushButton#SendButton:disabled {{
        background-color: {c['border']};
        color: {c['muted']};
    }}
    QToolButton#IconButton {{
        background-color: {c['input_bg']};
        color: {c['text']};
        border: 1px solid {c['border']};
        border-radius: 12px;
        padding: 7px 10px;
        font-size: 16px;
    }}
    QToolButton#IconButton:hover {{
        border: 1px solid {c['accent']};
        color: {c['accent']};
    }}
    QToolButton#IconButton:pressed {{
        background-color: {c['accent_soft']};
    }}
    QToolButton#IconButton:disabled {{
        color: {c['muted']};
        border-color: {c['border']};
    }}
    QToolButton#IconButton[recording="true"] {{
        background-color: {c['danger']};
        color: #ffffff;
        border-color: {c['danger']};
    }}
    QPushButton#GhostButton {{
        background-color: transparent;
        color: {c['muted']};
        border: 1px solid {c['border']};
        border-radius: 10px;
        padding: 7px 12px;
        font-size: 12px;
    }}
    QPushButton#GhostButton:hover {{
        color: {c['accent']};
        border-color: {c['accent']};
    }}
    QDialog {{
        background-color: {c['bg']};
        color: {c['text']};
    }}
    QGroupBox {{
        background-color: {c['panel']};
        color: {c['text']};
        border: 1px solid {c['border']};
        border-radius: 12px;
        margin-top: 14px;
        padding: 16px 14px 12px 14px;
        font-weight: 600;
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        left: 14px;
        padding: 0 6px;
        color: {c['muted']};
        font-size: 12px;
    }}
    QLabel {{
        color: {c['text']};
    }}
    QLabel#FieldHint {{
        color: {c['muted']};
        font-size: 11px;
    }}
    QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
        background-color: {c['input_bg']};
        color: {c['text']};
        border: 1px solid {c['border']};
        border-radius: 8px;
        padding: 7px 9px;
        font-size: 13px;
        selection-background-color: {c['accent']};
    }}
    QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
        border: 1px solid {c['accent']};
    }}
    QComboBox QAbstractItemView {{
        background-color: {c['panel']};
        color: {c['text']};
        border: 1px solid {c['border']};
        selection-background-color: {c['accent_soft']};
        selection-color: {c['text']};
        outline: none;
    }}
    QCheckBox {{
        color: {c['text']};
        font-size: 13px;
        spacing: 8px;
    }}
    QDialogButtonBox QPushButton {{
        background-color: {c['panel']};
        color: {c['text']};
        border: 1px solid {c['border']};
        border-radius: 9px;
        padding: 8px 18px;
        font-size: 13px;
        min-width: 86px;
    }}
    QDialogButtonBox QPushButton:hover {{
        border-color: {c['accent']};
        color: {c['accent']};
    }}
    QDialogButtonBox QPushButton:default {{
        background-color: {c['accent']};
        color: #ffffff;
        border-color: {c['accent']};
    }}
    QDialogButtonBox QPushButton:default:hover {{
        background-color: {c['accent_hover']};
        color: #ffffff;
    }}
    QScrollBar:vertical {{
        background: transparent;
        width: 10px;
        margin: 2px;
    }}
    QScrollBar::handle:vertical {{
        background-color: {c['border']};
        border-radius: 5px;
        min-height: 28px;
    }}
    QScrollBar::handle:vertical:hover {{
        background-color: {c['accent']};
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        height: 0;
    }}
    QMessageBox {{
        background-color: {c['panel']};
        color: {c['text']};
    }}
    """
