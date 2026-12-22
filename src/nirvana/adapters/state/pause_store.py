"""Persistencia del estado de autocalibración de la pausa (stt_pause.json).

Adaptador de estado del núcleo: guarda las muestras de pausa del usuario en
el directorio XDG de estado, con escritura atómica y permisos restringidos
cuando el sistema de archivos lo permite.
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from ...config import default_state_dir

logger = logging.getLogger(__name__)

_PAUSE_FILENAME = "stt_pause.json"
_STATE_VERSION = 1


def _resolve_path(path: Path | str | None) -> Path:
    #//Ruta explícita para tests; por defecto, state_dir XDG (D9)//
    if path is not None:
        return Path(path)
    return default_state_dir() / _PAUSE_FILENAME


def _restrict(path: Path, mode: int) -> None:
    #//Best-effort: chmod es casi no-op en NTFS y no debe romper el arranque//
    try:
        os.chmod(path, mode)
    except OSError:
        logger.debug("chmod %o ignorado para %s", mode, path)


def load_pause_samples(
    path: Path | str | None = None,
) -> list[float] | None:
    """Devuelve las muestras persistidas, o None si faltan o están corruptas."""
    archivo = _resolve_path(path)
    try:
        texto = archivo.read_text(encoding="utf-8")
    except OSError:
        return None
    try:
        data = json.loads(texto)
    except ValueError:
        #//JSON invalido: se registra y se arranca sin estado, sin fallar//
        logger.warning("stt_pause.json corrupto; se ignora su contenido")
        return None
    if not isinstance(data, dict) or data.get("version") != _STATE_VERSION:
        logger.warning("stt_pause.json con esquema desconocido; se ignora")
        return None
    samples = data.get("samples")
    if not isinstance(samples, list):
        logger.warning("stt_pause.json sin lista de muestras; se ignora")
        return None
    for item in samples:
        if isinstance(item, bool) or not isinstance(item, (int, float)):
            logger.warning("stt_pause.json con muestras no numéricas; se ignora")
            return None
    return [float(item) for item in samples]


def save_pause_samples(
    samples: list[float],
    path: Path | str | None = None,
) -> None:
    """Escribe las muestras de forma atómica en el estado de la app."""
    archivo = _resolve_path(path)
    try:
        archivo.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        logger.warning("no se pudo crear el directorio de estado: %s", exc)
        return
    payload = {
        "version": _STATE_VERSION,
        "samples": [float(item) for item in samples],
    }
    temporal = archivo.with_name(archivo.name + ".tmp")
    #//Escritura atomica: tmp + replace evita un JSON a medias ante caidas//
    try:
        with temporal.open("w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False)
        os.replace(temporal, archivo)
    except OSError as exc:
        logger.warning("no se pudo guardar stt_pause.json: %s", exc)
        temporal.unlink(missing_ok=True)
        return
    _restrict(archivo, 0o600)
