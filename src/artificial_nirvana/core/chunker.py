"""Troceado de texto para voz y limpieza previa al TTS.

El troceador convierte el stream de tokens del LLM en frases completas.
Así el audio empieza con la primera frase en lugar de esperar a que
termine toda la respuesta, sin partir ecuaciones ni palabras.
"""

from __future__ import annotations

import re

_RE_SENTENCE = re.compile(r"[.!?…](?:[\"'”’)\]]*)(?=\s)|\n+")
_RE_COMMA = re.compile(r"[,;:](?=\s)")

_STOP_MARKERS = (
    "¿Quieres profundizar",
    "Opciones para profundizar",
    "¿Te gustaría profundizar",
    "¿Quieres que profundice",
    "Would you like to go deeper",
    "Options to go deeper",
)

_REPLACEMENTS = {
    "=": " igual a ",
    "+": " más ",
    "→": " produce ",
    "≈": " aproximadamente ",
    "≠": " distinto de ",
    "≤": " menor o igual a ",
    "≥": " mayor o igual a ",
    "×": " por ",
    "÷": " dividido por ",
    "±": " más menos ",
    "∞": " infinito ",
    "&": " y ",
}


def clean_for_speech(text: str) -> str:
    """Quita Markdown/LaTeX y expande símbolos para que suenen bien."""
    texto = re.sub(r"\$\$.*?(?:\$\$|$)", " ", text, flags=re.DOTALL)
    texto = re.sub(r"`{1,3}", "", texto)
    texto = texto.replace("**", "").replace("__", "").replace("*", "")
    texto = re.sub(r"(?m)^\s*#{1,6}\s*", "", texto)
    for simbolo, palabra in _REPLACEMENTS.items():
        texto = texto.replace(simbolo, palabra)
    texto = re.sub(r"[ \t]+", " ", texto)
    texto = re.sub(r"\n{3,}", "\n\n", texto)
    return texto.strip()


class SentenceChunker:
    """Acumula tokens y devuelve frases listas para sintetizar."""

    def __init__(
        self,
        min_sentence: int = 18,
        max_sentence: int = 220,
        min_comma: int = 32,
        max_comma: int = 180,
    ) -> None:
        self._min_sentence = min_sentence
        self._max_sentence = max_sentence
        self._min_comma = min_comma
        self._max_comma = max_comma
        self._buf = ""
        self._done = False
        self._closed = False

    def feed(self, text: str) -> list[str]:
        """Añade texto y devuelve las frases que ya están completas."""
        if self._closed or self._done or not text:
            return []
        self._buf += text
        return self._extract()

    def close(self) -> list[str]:
        """Devuelve el resto pendiente y cierra el troceador."""
        if self._closed:
            return []
        self._closed = True
        if self._done:
            return []
        self._done = True
        resto, self._buf = self._buf, ""
        return [resto] if resto.strip() else []

    def _extract(self) -> list[str]:
        for marca in _STOP_MARKERS:
            idx = self._buf.find(marca)
            if idx != -1:
                sobrante = self._buf[:idx]
                self._buf = ""
                self._done = True
                return [sobrante] if sobrante.strip() else []

        # Las ecuaciones completas no se hablan y sus puntos internos no
        # deben confundirse con finales de frase.
        while True:
            a = self._buf.find("$$")
            if a == -1:
                break
            b = self._buf.find("$$", a + 2)
            if b == -1:
                break
            self._buf = self._buf[:a] + " " + self._buf[b + 2:]

        # Ecuación aún sin cerrar: esperar, no cortar por la mitad.
        if self._buf.count("$$") % 2 == 1:
            return []

        frases: list[str] = []
        while True:
            corte = self._find_cut()
            if corte is None:
                break
            frase, self._buf = self._buf[:corte], self._buf[corte:]
            if frase.strip():
                frases.append(frase)
        return frases

    def _find_cut(self) -> int | None:
        pos = 0
        while True:
            match = _RE_SENTENCE.search(self._buf, pos)
            if match is None:
                break
            # Las interrogaciones y exclamaciones no se confunden con
            # abreviaturas: se pueden hablar en cuanto aparecen.
            signo = self._buf[match.start()]
            corto_ok = signo in "?!…" and match.end() >= 2
            if match.end() >= self._min_sentence or corto_ok:
                return match.end()
            pos = match.end()

        # Cláusula larga sin punto: cortar en la última coma para empezar
        # a hablar antes.
        if len(self._buf) >= 78:
            ultimo = None
            for match in _RE_COMMA.finditer(self._buf, 0, self._max_comma):
                if match.end() >= self._min_comma:
                    ultimo = match.end()
            if ultimo is not None and ultimo < len(self._buf):
                return ultimo

        # Frase demasiado larga sin puntuación: cortar por espacio.
        if len(self._buf) >= self._max_sentence:
            espacio = self._buf.rfind(" ", 0, self._max_sentence)
            if espacio > self._min_sentence:
                return espacio
        return None
