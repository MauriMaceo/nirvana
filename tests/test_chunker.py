from __future__ import annotations

from artificial_nirvana.core.chunker import SentenceChunker, clean_for_speech


def test_chunker_emits_complete_sentence():
    chunker = SentenceChunker()
    assert chunker.feed("Hola, ¿cómo estás? ") == ["Hola, ¿cómo estás?"]
    assert chunker.close() == []


def test_chunker_waits_for_sentence_end():
    chunker = SentenceChunker()
    assert chunker.feed("Esto es una frase") == []
    assert chunker.feed(" completa. ") == ["Esto es una frase completa."]


def test_chunker_discards_equations_without_splitting():
    chunker = SentenceChunker()
    salida = chunker.feed("La energía es $$E = m c^2.$$ y se conserva. ")
    assert len(salida) == 1
    assert "$$" not in salida[0]
    assert "y se conserva." in salida[0]


def test_chunker_stops_at_options_marker():
    chunker = SentenceChunker()
    salida = chunker.feed(
        "Una derivada mide el cambio. ¿Quieres profundizar en: 1. Límites?"
    )
    assert salida == ["Una derivada mide el cambio. "]
    assert chunker.close() == []


def test_chunker_close_flushes_remaining_text():
    chunker = SentenceChunker()
    assert chunker.feed("Texto sin punto") == []
    assert chunker.close() == ["Texto sin punto"]


def test_chunker_emits_short_question_early():
    chunker = SentenceChunker()
    assert chunker.feed("¿Sí? ") == ["¿Sí?"]


def test_chunker_no_corta_abreviaturas_cortas():
    chunker = SentenceChunker()
    assert chunker.feed("Sr. ") == []


def test_clean_for_speech():
    texto = "**Hola** $$x^2$$ suma 2+2 y `código`"
    limpio = clean_for_speech(texto)
    assert "$$" not in limpio
    assert "**" not in limpio
    assert "`" not in limpio
    assert "más" in limpio


def test_clean_for_speech_removes_unclosed_equation():
    assert clean_for_speech("Antes $$sin cerrar") == "Antes"
