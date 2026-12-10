"""Renderizado ligero de Markdown/LaTeX para QLabel.

No pretende ser un motor de Markdown completo: convierte lo que el
asistente genera (negritas, cursivas, código y ecuaciones) en HTML
soportado por el texto enriquecido de Qt.
"""

from __future__ import annotations

import html
import re

from .latex import latex_a_unicode
from .theme import colors

_TOKEN = re.compile(
    r"(```.*?```|`[^`\n]+?`|\$\$.+?\$\$|\$[^$\n]+?\$"
    r"|\*\*.+?\*\*|__.+?__|\*[^*\n]+?\*|_[^_\n]+?_)",
    re.DOTALL,
)


def escape_text(text: str) -> str:
    return html.escape(text, quote=False)


def render_plain(text: str, theme: str = "light") -> str:
    """HTML mínimo para mostrar texto mientras llega el stream."""
    return escape_text(text).replace("\n", "<br>")


def render_markdown(text: str, theme: str = "light") -> str:
    """Convierte Markdown/LaTeX del asistente a HTML para QLabel."""
    if not text:
        return ""
    c = colors(theme)
    math_style = f"color:{c['math']}; font-style:italic;"
    code_style = (
        f"font-family:monospace; background-color:{c['code_bg']};"
        " padding:1px 4px; border-radius:4px;"
    )

    parts: list[str] = []
    pos = 0
    for match in _TOKEN.finditer(text):
        if match.start() > pos:
            parts.append(_plain(text[pos : match.start()]))
        token = match.group(0)
        if token.startswith("```"):
            code = token.strip("`")
            code = code.split("\n", 1)[1] if "\n" in code else code
            parts.append(
                f'<span style="{code_style}">'
                f"{escape_text(code).replace(chr(10), '<br>')}</span>"
            )
        elif token.startswith("`"):
            parts.append(
                f'<span style="{code_style}">'
                f"{escape_text(token[1:-1])}</span>"
            )
        elif token.startswith("$$"):
            parts.append(_math(token[2:-2], math_style))
        elif token.startswith("$"):
            parts.append(_math(token[1:-1], math_style))
        elif token.startswith("**") or token.startswith("__"):
            parts.append(f"<b>{escape_text(token[2:-2])}</b>")
        elif token.startswith("*") or token.startswith("_"):
            parts.append(f"<i>{escape_text(token[1:-1])}</i>")
        else:
            parts.append(escape_text(token))
        pos = match.end()
    if pos < len(text):
        parts.append(_plain(text[pos:]))
    return "".join(parts)


def _math(source: str, style: str) -> str:
    rendered = latex_a_unicode(source.strip())
    return (
        f'<span style="{style}">'
        f"{escape_text(rendered).replace(chr(10), '<br>')}</span>"
    )


def _plain(text: str) -> str:
    escaped = escape_text(text)
    escaped = re.sub(
        r"(?m)^\s*#{1,6}\s*(.+)$", r"<b>\1</b>", escaped
    )
    escaped = re.sub(r"(?m)^\s*[-*]\s+", "• ", escaped)
    escaped = re.sub(r"(?m)^\s*---+\s*$", "<hr>", escaped)
    return escaped.replace("\n", "<br>")
