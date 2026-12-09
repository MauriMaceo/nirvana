"""Tema visual de la interfaz Qt (claro y oscuro).

Los colores viven en diccionarios y se interpolan en una hoja de estilos
(QSS). La misma hoja se usa en Linux y Windows para que la interfaz sea
consistente. ``font_size`` escala los tamaños de texto de toda la app.
"""

from __future__ import annotations

from pathlib import Path

_ICONS = Path(__file__).resolve().parents[3] / "data" / "icons"


def _icon(name: str) -> str:
    """Ruta absoluta a un icono del paquete (para ``url()`` de QSS)."""
    return (_ICONS / name).as_posix()

LIGHT = {
    "bg": "#f5f6fa",
    "panel": "#ffffff",
    "panel_alt": "#f8f9fc",
    "border": "#e4e7ef",
    "border_strong": "#d3d8e4",
    "text": "#151a24",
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
    "avatar_bg": "#eef0ff",
    "avatar_text": "#4a4ac4",
    "scrollbar": "#d7dbe5",
}

DARK = {
    "bg": "#0b0d12",
    "panel": "#12151d",
    "panel_alt": "#171b24",
    "border": "#262c3a",
    "border_strong": "#333b4d",
    "text": "#eef0f5",
    "muted": "#97a0b3",
    "accent": "#8b93ff",
    "accent_hover": "#a5abff",
    "accent_soft": "#1c2138",
    "user_bubble": "#6366f1",
    "user_text": "#ffffff",
    "assistant_bubble": "#141823",
    "assistant_text": "#e6e8ef",
    "input_bg": "#171b24",
    "code_bg": "#1b2233",
    "math": "#c4b5fd",
    "danger": "#f87171",
    "ok": "#34d399",
    "avatar_bg": "#1c2138",
    "avatar_text": "#a5abff",
    "scrollbar": "#2e3546",
}


def colors(theme: str) -> dict[str, str]:
    return DARK if theme == "dark" else LIGHT


def build_qss(theme: str, font_size: int = 14) -> str:
    c = colors(theme)
    base = max(10, min(int(font_size), 24))
    small = max(10, base - 3)
    tiny = max(9, base - 4)
    title = base + 3
    large = base + 9
    suffix = "dark" if theme == "dark" else "light"
    chevron_down = _icon(f"chevron-down-{suffix}.svg")
    chevron_up = _icon(f"chevron-up-{suffix}.svg")
    check = _icon("check.svg")

    return f"""
    QMainWindow, #Root {{
        background-color: {c['bg']};
    }}
    QWidget {{
        color: {c['text']};
    }}

    /* --- cabecera --- */
    #Header {{
        background-color: {c['panel']};
        border-bottom: 1px solid {c['border']};
    }}
    #HeaderAvatar {{
        background-color: {c['avatar_bg']};
        color: {c['avatar_text']};
        border-radius: 17px;
        font-size: {base + 1}px;
        font-weight: 700;
    }}
    #HeaderTitle {{
        color: {c['text']};
        font-size: {title}px;
        font-weight: 700;
    }}
    #HeaderSubtitle {{
        color: {c['muted']};
        font-size: {small}px;
    }}
    #AccentDot {{
        background-color: {c['accent']};
        border-radius: 5px;
        min-width: 10px;
        max-width: 10px;
        min-height: 10px;
        max-height: 10px;
    }}

    /* --- chat --- */
    #ChatScroll, #ChatContainer {{
        background-color: transparent;
        border: none;
    }}
    QFrame#UserBubble {{
        background-color: {c['user_bubble']};
        border: none;
        border-radius: 18px;
    }}
    QFrame#AssistantBubble {{
        background-color: {c['assistant_bubble']};
        border: 1px solid {c['border']};
        border-radius: 18px;
    }}
    QLabel#UserText {{
        color: {c['user_text']};
        font-size: {base}px;
    }}
    QLabel#AssistantText {{
        color: {c['assistant_text']};
        font-size: {base}px;
    }}
    QLabel#SenderLabel {{
        color: {c['muted']};
        font-size: {tiny}px;
        font-weight: 600;
        padding-left: 4px;
        padding-right: 4px;
    }}
    QLabel#UserSender {{
        color: rgba(255, 255, 255, 0.82);
        font-size: {tiny}px;
        font-weight: 600;
        padding-left: 4px;
        padding-right: 4px;
    }}
    QLabel#StatusLabel {{
        color: {c['muted']};
        font-size: {small}px;
        padding-left: 8px;
        min-height: 16px;
    }}
    #EmptyAvatar {{
        background-color: {c['avatar_bg']};
        color: {c['avatar_text']};
        border-radius: 34px;
        font-size: {base + 11}px;
        font-weight: 700;
    }}
    QLabel#EmptyTitle {{
        color: {c['text']};
        font-size: {large}px;
        font-weight: 700;
    }}
    QLabel#EmptyHint {{
        color: {c['muted']};
        font-size: {base - 1}px;
    }}

    /* --- barra inferior --- */
    QLineEdit#Input {{
        background-color: {c['input_bg']};
        color: {c['text']};
        border: 1px solid {c['border']};
        border-radius: 18px;
        padding: 12px 16px;
        font-size: {base}px;
        selection-background-color: {c['accent']};
    }}
    QLineEdit#Input:hover {{
        border-color: {c['border_strong']};
    }}
    QLineEdit#Input:focus {{
        border: 1px solid {c['accent']};
    }}
    QPushButton#SendButton {{
        background-color: {c['accent']};
        color: #ffffff;
        border: none;
        border-radius: 18px;
        padding: 12px 22px;
        font-size: {base}px;
        font-weight: 600;
    }}
    QPushButton#SendButton:hover {{
        background-color: {c['accent_hover']};
    }}
    QPushButton#SendButton:pressed {{
        background-color: {c['accent']};
    }}
    QPushButton#SendButton:disabled {{
        background-color: {c['border']};
        color: {c['muted']};
    }}
    QToolButton#IconButton {{
        background-color: {c['input_bg']};
        color: {c['text']};
        border: 1px solid {c['border']};
        border-radius: 19px;
        min-width: 38px;
        max-width: 38px;
        min-height: 38px;
        max-height: 38px;
        font-size: {base + 1}px;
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
        border-radius: 16px;
        padding: 7px 14px;
        font-size: {small}px;
    }}
    QPushButton#GhostButton:hover {{
        color: {c['accent']};
        border-color: {c['accent']};
        background-color: {c['accent_soft']};
    }}

    /* --- diálogos y ajustes --- */
    QDialog {{
        background-color: {c['bg']};
        color: {c['text']};
    }}
    QScrollArea#SettingsScroll {{
        background-color: transparent;
        border: none;
    }}
    QGroupBox {{
        background-color: {c['panel']};
        color: {c['text']};
        border: 1px solid {c['border']};
        border-radius: 14px;
        margin-top: 16px;
        padding: 18px 14px 14px 14px;
        font-weight: 600;
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        left: 14px;
        padding: 0 6px;
        color: {c['muted']};
        font-size: {tiny}px;
        font-weight: 700;
    }}
    QLabel {{
        color: {c['text']};
    }}
    QLabel#FieldHint {{
        color: {c['muted']};
        font-size: {tiny}px;
    }}
    QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
        background-color: {c['input_bg']};
        color: {c['text']};
        border: 1px solid {c['border']};
        border-radius: 9px;
        padding: 7px 9px;
        font-size: {small}px;
        min-height: 18px;
        selection-background-color: {c['accent']};
    }}
    QComboBox {{
        padding-right: 28px;
    }}
    QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
        border: 1px solid {c['accent']};
    }}
    QComboBox::drop-down {{
        subcontrol-origin: padding;
        subcontrol-position: center right;
        width: 24px;
        border: none;
        background: transparent;
    }}
    QComboBox::down-arrow {{
        image: url("{chevron_down}");
        width: 12px;
        height: 12px;
    }}
    QComboBox QAbstractItemView {{
        background-color: {c['panel']};
        color: {c['text']};
        border: 1px solid {c['border']};
        selection-background-color: {c['accent_soft']};
        selection-color: {c['accent']};
        outline: none;
        padding: 3px;
    }}
    QSpinBox, QDoubleSpinBox {{
        padding-right: 22px;
    }}
    QSpinBox::up-button, QDoubleSpinBox::up-button {{
        subcontrol-origin: border;
        subcontrol-position: top right;
        width: 20px;
        border: none;
        background: transparent;
    }}
    QSpinBox::down-button, QDoubleSpinBox::down-button {{
        subcontrol-origin: border;
        subcontrol-position: bottom right;
        width: 20px;
        border: none;
        background: transparent;
    }}
    QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{
        image: url("{chevron_up}");
        width: 10px;
        height: 10px;
    }}
    QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{
        image: url("{chevron_down}");
        width: 10px;
        height: 10px;
    }}
    QCheckBox {{
        color: {c['text']};
        font-size: {small}px;
        spacing: 8px;
    }}
    QCheckBox::indicator {{
        width: 16px;
        height: 16px;
        border: 1px solid {c['border_strong']};
        border-radius: 5px;
        background-color: {c['input_bg']};
    }}
    QCheckBox::indicator:hover {{
        border-color: {c['accent']};
    }}
    QCheckBox::indicator:checked {{
        background-color: {c['accent']};
        border-color: {c['accent']};
        image: url("{check}");
    }}
    QDialogButtonBox QPushButton {{
        background-color: {c['panel']};
        color: {c['text']};
        border: 1px solid {c['border']};
        border-radius: 10px;
        padding: 9px 20px;
        font-size: {small}px;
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

    /* --- menús y avisos --- */
    QMenu {{
        background-color: {c['panel']};
        color: {c['text']};
        border: 1px solid {c['border']};
        border-radius: 10px;
        padding: 6px;
    }}
    QMenu::item {{
        padding: 7px 24px 7px 12px;
        border-radius: 6px;
        font-size: {small}px;
    }}
    QMenu::item:selected {{
        background-color: {c['accent_soft']};
        color: {c['accent']};
    }}
    QMenu::separator {{
        height: 1px;
        background-color: {c['border']};
        margin: 5px 8px;
    }}
    QToolTip {{
        background-color: {c['panel']};
        color: {c['text']};
        border: 1px solid {c['border']};
        border-radius: 6px;
        padding: 6px 8px;
        font-size: {tiny}px;
    }}
    QMessageBox {{
        background-color: {c['panel']};
        color: {c['text']};
    }}

    /* --- barras de desplazamiento --- */
    QScrollBar:vertical {{
        background: transparent;
        width: 10px;
        margin: 2px;
    }}
    QScrollBar::handle:vertical {{
        background-color: {c['scrollbar']};
        border-radius: 5px;
        min-height: 28px;
    }}
    QScrollBar::handle:vertical:hover {{
        background-color: {c['accent']};
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        height: 0;
    }}
    QScrollBar:horizontal {{
        background: transparent;
        height: 10px;
        margin: 2px;
    }}
    QScrollBar::handle:horizontal {{
        background-color: {c['scrollbar']};
        border-radius: 5px;
        min-width: 28px;
    }}
    QScrollBar::handle:horizontal:hover {{
        background-color: {c['accent']};
    }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
        width: 0;
    }}
    """
