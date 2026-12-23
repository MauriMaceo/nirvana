"""Formato de timeout que esperan los SDK de Groq y OpenAI."""

from __future__ import annotations

from typing import Any


def sdk_timeout(timeout: float, connect_timeout: float) -> Any:
    """Devuelve un float si los timeouts coinciden o un ``httpx.Timeout``."""
    if connect_timeout == timeout:
        return timeout
    import httpx

    return httpx.Timeout(timeout, connect=connect_timeout)
