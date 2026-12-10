"""Calibración pura de la pausa de duda (ver ``CONTEXT.md`` §4).

El calibrador solo transforma muestras de pausas en un valor ``W``. No
captura audio, no conoce Vosk ni escribe archivos: eso vive en el adaptador
STT y en el almacén de estado de fases posteriores.

La muestra que se registra es el tiempo que el usuario tardó en reanudar la
voz después del último bloque con habla. El adaptador solo debe pasar
muestras ya filtradas (pausa real, no silencio entre palabras).
"""

from __future__ import annotations

import math
from collections import deque
from collections.abc import Iterable

DEFAULT_DOUBT_SECONDS = 1.5
MIN_DOUBT_SECONDS = 1.2
MAX_DOUBT_SECONDS = 1.8
DEFAULT_WINDOW = 32
MIN_SAMPLES = 4
TARGET_MARGIN = 0.30
UP_STEP = 0.20
DOWN_STEP = 0.10
DEADBAND = 0.05
PERCENTILE = 0.80


def _clamp(value: float, lower: float, upper: float) -> float:
    return max(lower, min(value, upper))


def _percentile(values: Iterable[float], fraction: float) -> float:
    """Percentil con interpolación lineal entre muestras ordenadas."""
    ordered = sorted(values)
    if not ordered:
        raise ValueError("no se puede calcular un percentil sin muestras")
    if len(ordered) == 1:
        return ordered[0]
    position = (len(ordered) - 1) * fraction
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    weight = position - lower
    return ordered[lower] * (1.0 - weight) + ordered[upper] * weight


class PauseCalibrator:
    """Estima ``W`` a partir de las pausas en las que el usuario reanudó.

    ``initial`` se recorta a ``[lower, upper]``. El override manual
    ``NIRVANA_STT_PAUSA`` se aplica fuera del calibrador: si está definido,
    el adaptador debe usarlo directamente en lugar de este valor.
    """

    def __init__(
        self,
        *,
        language: str = "es",
        initial: float = DEFAULT_DOUBT_SECONDS,
        window: int = DEFAULT_WINDOW,
        min_samples: int = MIN_SAMPLES,
        lower: float = MIN_DOUBT_SECONDS,
        upper: float = MAX_DOUBT_SECONDS,
    ) -> None:
        if window <= 0:
            raise ValueError("window debe ser positivo")
        if min_samples <= 0:
            raise ValueError("min_samples debe ser positivo")
        if lower <= 0 or upper < lower:
            raise ValueError("límites de W inválidos")
        if not language.strip():
            raise ValueError("language no puede estar vacío")

        self.language = language.strip()
        self.window = window
        self.min_samples = min_samples
        self.lower = lower
        self.upper = upper
        self._initial = _clamp(float(initial), lower, upper)
        self._w = self._initial
        self._samples: deque[float] = deque(maxlen=window)

    @property
    def samples(self) -> tuple[float, ...]:
        """Muestras actuales, en orden de llegada (máximo ``window``)."""
        return tuple(self._samples)

    def doubt_seconds(self) -> float:
        """Pausa de duda calibrada que debe exigir el adaptador STT."""
        return self._w

    def add_sample(self, seconds: float) -> float:
        """Registra una pausa válida y devuelve el ``W`` actualizado.

        Ignora valores no finitos, no numéricos o no positivos.
        """
        try:
            value = float(seconds)
        except (TypeError, ValueError):
            return self._w
        if not math.isfinite(value) or value <= 0.0:
            return self._w

        self._samples.append(value)
        self._w = self._estimate()
        return self._w

    def extend(self, samples: Iterable[float]) -> float:
        """Registra varias muestras y devuelve el ``W`` final."""
        for sample in samples:
            self.add_sample(sample)
        return self._w

    def reset(self, initial: float | None = None) -> None:
        """Vacía las muestras y vuelve al valor inicial indicado."""
        self._samples.clear()
        value = self._initial if initial is None else float(initial)
        self._w = _clamp(value, self.lower, self.upper)

    def _estimate(self) -> float:
        if len(self._samples) < self.min_samples:
            return self._w

        q = _percentile(self._samples, PERCENTILE)
        target = _clamp(q + TARGET_MARGIN, self.lower, self.upper)
        w = self._w

        if target > w:
            w = min(target, w + UP_STEP)  # subir rápido
        elif target < w - DEADBAND:
            w = max(target, w - DOWN_STEP)  # bajar despacio

        return round(_clamp(w, self.lower, self.upper), 2)
