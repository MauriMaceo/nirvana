"""Artificial Nirvana: asistente conversacional modular.

Núcleo independiente de la interfaz y de los proveedores. Los detalles
concretos (Groq, Piper, Vosk, Qt) viven en ``adapters``.
"""

from __future__ import annotations

__version__ = "0.1.0"

APP_NAME = "Artificial Nirvana"
APP_ID = "artificial-nirvana"
DEFAULT_ASSISTANT_NAME = "Nirvana"
