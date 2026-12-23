"""Política de reintentos D12 compartida por los adaptadores LLM.

Reintenta 429 con backoff 1/2/4 s (máx 3) y 5xx con 1/2 s (máx 2) solo
antes de emitir el primer token, respetando ``Retry-After`` si es válido.
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable, Iterator
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any

RATE_LIMIT_DELAYS = (1.0, 2.0, 4.0)
SERVER_ERROR_DELAYS = (1.0, 2.0)


def error_status_code(exc: BaseException) -> int | None:
    """Extrae el código HTTP de una excepción del SDK o de un fake."""
    status: Any = getattr(exc, "status_code", None)
    if status is None:
        response = getattr(exc, "response", None)
        status = getattr(response, "status_code", None)
    if status is None:
        return None
    try:
        return int(status)
    except (TypeError, ValueError):
        return None


def retry_delays_for(exc: BaseException) -> tuple[float, ...] | None:
    """Devuelve los backoffs aplicables según el status HTTP."""
    code = error_status_code(exc)
    if code == 429:
        return RATE_LIMIT_DELAYS
    if code is not None and 500 <= code <= 599:
        return SERVER_ERROR_DELAYS
    return None


def parse_retry_after(
    value: Any, *, now: datetime | None = None
) -> float | None:
    """Convierte ``Retry-After`` (segundos o fecha HTTP) a segundos."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        seconds = float(text)
    except ValueError:
        seconds = None
    if seconds is not None:
        if math.isfinite(seconds) and seconds >= 0:
            return seconds
        return None
    try:
        target = parsedate_to_datetime(text)
    except (TypeError, ValueError, IndexError):
        return None
    if target is None:
        return None
    if target.tzinfo is None:
        target = target.replace(tzinfo=timezone.utc)
    current = now or datetime.now(timezone.utc)
    return max(0.0, (target - current).total_seconds())


def _retry_after_header(exc: BaseException) -> Any:
    response = getattr(exc, "response", None)
    headers = getattr(response, "headers", None)
    if headers is None:
        headers = getattr(exc, "headers", None)
    if headers is None:
        return None
    try:
        value = headers.get("Retry-After")
        if value is not None:
            return value
        value = headers.get("retry-after")
        if value is not None:
            return value
    except Exception:
        return None
    try:
        for key, value in headers.items():
            if str(key).lower() == "retry-after":
                return value
    except Exception:
        return None
    return None


def retry_after_seconds(
    exc: BaseException, *, now: datetime | None = None
) -> float | None:
    """Devuelve el ``Retry-After`` válido de la excepción, o ``None``."""
    return parse_retry_after(_retry_after_header(exc), now=now)


def close_quietly(stream: Any | None) -> None:
    """Cierra un stream sin dejar que un error de cierre lo propague."""
    if stream is None:
        return
    closer = getattr(stream, "close", None)
    if callable(closer):
        try:
            closer()
        except Exception:
            pass


def has_content(chunk: Any) -> bool:
    """Indica si el chunk trae un token de contenido visible."""
    choices = getattr(chunk, "choices", None)
    if not choices:
        return False
    delta = getattr(choices[0], "delta", None)
    return bool(getattr(delta, "content", None))


def stream_with_retries(
    open_stream: Callable[[], Any],
    *,
    retry_after: Callable[[BaseException], float | None] = retry_after_seconds,
    is_token: Callable[[Any], bool] = has_content,
    cancelled: Callable[[], bool] | None = None,
    on_open: Callable[[Any], None] | None = None,
    on_close: Callable[[Any], None] | None = None,
) -> Iterator[Any]:
    """Abre un stream y reintenta 429/5xx solo antes del primer token."""
    attempt = 0
    while True:
        stream = None
        emitted = False
        try:
            if cancelled is not None and cancelled():
                return
            stream = open_stream()
            if on_open is not None:
                on_open(stream)
            if cancelled is not None and cancelled():
                return
            for chunk in stream:
                if cancelled is not None and cancelled():
                    return
                if is_token(chunk):
                    emitted = True
                yield chunk
            return
        except Exception as exc:
            if cancelled is not None and cancelled():
                return
            if on_close is not None and stream is not None:
                on_close(stream)
            close_quietly(stream)
            if emitted:
                raise
            delays = retry_delays_for(exc)
            if delays is None or attempt >= len(delays):
                raise
            delay = retry_after(exc)
            if delay is None:
                delay = delays[attempt]
            attempt += 1
            time.sleep(delay)
        finally:
            if on_close is not None and stream is not None:
                on_close(stream)
            close_quietly(stream)


__all__ = [
    "RATE_LIMIT_DELAYS",
    "SERVER_ERROR_DELAYS",
    "close_quietly",
    "error_status_code",
    "has_content",
    "parse_retry_after",
    "retry_after_seconds",
    "retry_delays_for",
    "stream_with_retries",
]
