"""Adaptador de persistencia: configuración TOML local."""

from __future__ import annotations

import os
import tempfile
import tomllib
from dataclasses import replace
from pathlib import Path

import tomli_w

from ...config import default_config_path, env_overrides, load_environment
from ...core.models import AppConfig


class TomlProfileStore:
    """Guarda la configuración en un TOML con permisos restringidos.

    La clave API puede vivir en el archivo (modo 0600) o resolverse desde
    ``GROQ_API_KEY``. El archivo se escribe de forma atómica.
    """

    def __init__(self, path: Path | None = None) -> None:
        self._path = (path or default_config_path()).expanduser().resolve()

    @property
    def path(self) -> Path:
        return self._path

    def load(self) -> AppConfig:
        load_environment()
        if not self._path.exists():
            config = AppConfig()
            overrides = env_overrides()
            if overrides:
                config.llm = replace(config.llm, **overrides).normalized()
            return config.normalized()

        try:
            data = tomllib.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, tomllib.TOMLDecodeError):
            return AppConfig().normalized()

        try:
            config = AppConfig.from_dict(data)
        except (TypeError, ValueError):
            # Un TOML editado a mano con tipos incorrectos no debe impedir
            # arrancar: se vuelve a los valores por defecto.
            return AppConfig().normalized()
        overrides = env_overrides()
        if overrides:
            config.llm = replace(config.llm, **overrides).normalized()
        return config

    def save(self, config: AppConfig) -> None:
        config = config.normalized()
        self._path.parent.mkdir(parents=True, exist_ok=True)
        payload = tomli_w.dumps(config.to_dict())

        fd, tmp_name = tempfile.mkstemp(
            prefix=".config-",
            suffix=".toml",
            dir=str(self._path.parent),
            text=True,
        )
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            try:
                os.chmod(tmp_path, 0o600)
            except OSError:
                pass
            os.replace(tmp_path, self._path)
        finally:
            if tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass

    def exists(self) -> bool:
        return self._path.exists()
