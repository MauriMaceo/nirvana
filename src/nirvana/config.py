"""Rutas, catálogo de voces y utilidades de configuración."""

from __future__ import annotations

import os
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from platformdirs import user_config_dir, user_data_dir, user_state_dir

from . import APP_ID
from .core.models import AssistantProfile, LLMSettings, Voice

_ENV_LOADED = False
VOSK_MODEL_DIRNAME = "vosk-model-small-es-0.42"
NEMO_MODEL_DIRNAME = (
    "sherpa-onnx-nemo-fast-conformer-transducer-es-1424-int8"
)


def _env(*names: str, default: str = "") -> str:
    """Devuelve el primer valor no vacío de las variables indicadas."""
    for name in names:
        value = os.getenv(name, "").strip()
        if value:
            return value
    return default


def find_project_root() -> Path | None:
    """Busca la raíz del repositorio (para desarrollo local)."""
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "pyproject.toml").exists() or (parent / ".git").exists():
            return parent
    return None


def is_frozen_build() -> bool:
    #//PyInstaller marca sys.frozen al ejecutar el binario empaquetado//
    return bool(getattr(sys, "frozen", False))


def _development_root() -> Path | None:
    #//Fallback de repo solo en desarrollo; nunca dentro de un build congelado//
    if is_frozen_build():
        return None
    candidate = Path(__file__).resolve().parents[2]
    if (candidate / "pyproject.toml").exists() or (candidate / ".git").exists():
        return candidate
    return None


def default_voices_dir() -> Path:
    env = _env("NIRVANA_VOICES_DIR")
    if env:
        return Path(env).expanduser().resolve()
    data_dir = default_data_dir() / "voices"
    if is_frozen_build() or data_dir.exists():
        return data_dir
    root = _development_root()
    if root is not None and (root / "voices").exists():
        return root / "voices"
    return data_dir


def default_catalog_path() -> Path:
    env = _env("NIRVANA_VOICES_CATALOG")
    if env:
        return Path(env).expanduser().resolve()
    data_catalog = default_data_dir() / "catalog.toml"
    if data_catalog.exists():
        return data_catalog
    if not is_frozen_build():
        root = _development_root()
        if root is not None and (root / "voices" / "catalog.toml").exists():
            return root / "voices" / "catalog.toml"
    packaged = Path(__file__).resolve().parent / "data" / "catalog.toml"
    if packaged.exists():
        return packaged
    return data_catalog


def icons_dir() -> Path:
    """Directorio de iconos empaquetados junto a la aplicación."""
    return Path(__file__).resolve().parent / "data" / "icons"


def default_config_path() -> Path:
    env = _env("NIRVANA_CONFIG")
    if env:
        return Path(env).expanduser().resolve()
    return Path(user_config_dir(APP_ID)) / "config.toml"


def default_data_dir() -> Path:
    return Path(user_data_dir(APP_ID))


def default_models_dir() -> Path:
    #//Destino canónico de los modelos descargados por manifiesto//
    return default_data_dir() / "models"


def default_state_dir() -> Path:
    """Directorio de estado mutable de Nirvana (ver D9 en CONTEXT.md).

    Linux: respeta XDG_STATE_HOME; por defecto ~/.local/state/nirvana/.
    Windows: %LOCALAPPDATA%\nirvana. Se crea con permisos 0700 si no existe.
    """
    path = Path(user_state_dir(APP_ID))
    path.mkdir(parents=True, mode=0o700, exist_ok=True)
    return path


def load_environment() -> None:
    """Carga el ``.env`` del proyecto sin pisar variables ya definidas."""
    global _ENV_LOADED
    if _ENV_LOADED:
        return
    _ENV_LOADED = True
    if is_frozen_build():
        return
    root = find_project_root()
    if root is None:
        return
    env_path = root / ".env"
    if not env_path.exists():
        return
    try:
        from dotenv import load_dotenv

        load_dotenv(dotenv_path=env_path, override=False)
    except Exception:
        #//Fallback mínimo si python-dotenv no está disponible//
        try:
            for line in env_path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                os.environ.setdefault(key, value)
        except OSError:
            pass


def resolve_api_key(settings: LLMSettings) -> str:
    """Devuelve la clave configurada o la del entorno, en ese orden."""
    load_environment()
    if settings.api_key:
        return settings.api_key
    provider = settings.provider.lower()
    candidates = {
        "groq": ("NIRVANA_GROQ_API_KEY", "GROQ_API_KEY"),
        "openai": ("NIRVANA_OPENAI_API_KEY", "OPENAI_API_KEY"),
    }.get(provider, ("NIRVANA_API_KEY", "API_KEY"))
    value = _env(*candidates)
    return value


def resolve_base_url(settings: LLMSettings) -> str:
    """Devuelve la URL base configurada o la del entorno para OpenAI-compatible."""
    load_environment()
    if settings.base_url:
        return settings.base_url.strip()
    if settings.provider.lower() == "openai":
        return _env("NIRVANA_OPENAI_BASE_URL", "OPENAI_BASE_URL")
    return ""


def _parse_positive_float(value: str) -> float | None:
    if not value:
        return None
    try:
        parsed = float(value)
    except ValueError:
        return None
    if parsed <= 0 or parsed != parsed or parsed == float("inf"):
        return None
    return parsed


def resolve_llm_timeout() -> float:
    """Timeout de petición LLM (``NIRVANA_LLM_TIMEOUT``, 60 s por defecto)."""
    load_environment()
    parsed = _parse_positive_float(_env("NIRVANA_LLM_TIMEOUT"))
    return parsed if parsed is not None else 60.0


def resolve_llm_connect_timeout(default: float | None = None) -> float:
    """Timeout de conexión (``NIRVANA_LLM_CONNECT_TIMEOUT``)."""
    load_environment()
    base = default if default is not None else resolve_llm_timeout()
    parsed = _parse_positive_float(_env("NIRVANA_LLM_CONNECT_TIMEOUT"))
    return parsed if parsed is not None else base


def resolve_llm_context_tokens() -> int:
    """Presupuesto de contexto en tokens (``NIRVANA_LLM_CONTEXT_TOKENS``)."""
    load_environment()
    value = _env("NIRVANA_LLM_CONTEXT_TOKENS")
    if not value:
        return 6000
    try:
        parsed = int(value)
    except ValueError:
        return 6000
    return parsed if parsed > 0 else 6000


@dataclass(frozen=True)
class VoiceCatalog:
    """Catálogo de voces declarado en TOML."""

    voices: tuple[Voice, ...]
    source: Path | None = None

    @classmethod
    def from_file(cls, path: Path) -> "VoiceCatalog":
        try:
            data = tomllib.loads(path.read_text(encoding="utf-8"))
        except (OSError, tomllib.TOMLDecodeError):
            return cls(voices=(), source=path)
        items = data.get("voices", [])
        voices: list[Voice] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            voice_id = str(item.get("id", "")).strip()
            if not voice_id:
                continue
            voices.append(
                Voice(
                    id=voice_id,
                    label=str(item.get("label", voice_id)),
                    language=str(item.get("language", "es")),
                    gender=str(item.get("gender", "female")),
                    engine=str(item.get("engine", "piper")),
                    file=str(item.get("file", f"{voice_id}.onnx")),
                    quality=str(item.get("quality", "")),
                )
            )
        return cls(voices=tuple(voices), source=path)

    @classmethod
    def default(cls) -> "VoiceCatalog":
        return cls.from_file(default_catalog_path())

    def get(self, voice_id: str) -> Voice | None:
        for voice in self.voices:
            if voice.id == voice_id:
                return voice
        return None

    def filter(
        self,
        language: str | None = None,
        gender: str | None = None,
    ) -> list[Voice]:
        result = list(self.voices)
        if language:
            result = [v for v in result if v.language == language]
        if gender:
            result = [v for v in result if v.gender == gender]
        return result

    def choose(
        self,
        profile: AssistantProfile,
        *,
        voices_dir: Path | None = None,
    ) -> Voice | None:
        """Elige la voz preferida, por idioma/género, o la primera."""
        profile = profile.normalized()
        if profile.voice_id:
            preferred = self.get(profile.voice_id)
            if preferred is not None:
                if voices_dir is None or (voices_dir / preferred.filename).exists():
                    return preferred

        candidates = self.filter(profile.language, profile.gender)
        if not candidates:
            candidates = self.filter(language=profile.language)
        if not candidates:
            candidates = self.filter(gender=profile.gender)
        if not candidates:
            candidates = list(self.voices)

        if voices_dir is not None:
            for voice in candidates:
                if (voices_dir / voice.filename).exists():
                    return voice
        return candidates[0] if candidates else None

    def languages(self) -> list[str]:
        return sorted({v.language for v in self.voices})

    def genders(self) -> list[str]:
        return sorted({v.gender for v in self.voices})


def voice_path(voice: Voice, voices_dir: Path | None = None) -> Path:
    base = voices_dir or default_voices_dir()
    return base / voice.filename


def env_overrides() -> dict[str, Any]:
    """Ajustes que pueden venir del entorno al arrancar."""
    load_environment()
    result: dict[str, Any] = {}
    max_tokens = _env("NIRVANA_MAX_TOKENS")
    if max_tokens:
        try:
            result["max_tokens"] = int(max_tokens)
        except ValueError:
            pass
    max_cont = _env("NIRVANA_MAX_CONT")
    if max_cont:
        try:
            result["max_continuations"] = int(max_cont)
        except ValueError:
            pass
    return result


def resolve_vosk_model() -> Path:
    """Ruta del modelo Vosk activo (entorno → data_dir → repo en desarrollo)."""
    env = _env("NIRVANA_VOSK_MODEL")
    if env:
        return Path(env).expanduser()
    candidate = default_models_dir() / VOSK_MODEL_DIRNAME
    if is_frozen_build() or candidate.exists():
        return candidate
    root = _development_root()
    if root is not None:
        repo = root / "models" / VOSK_MODEL_DIRNAME
        if repo.exists():
            return repo
    return candidate


def resolve_nemo_model() -> Path:
    """Ruta del modelo NeMo/sherpa activo (entorno → data_dir → repo)."""
    env = _env("NIRVANA_STT_MODEL")
    if env:
        return Path(env).expanduser()
    candidate = default_models_dir() / NEMO_MODEL_DIRNAME
    if is_frozen_build() or candidate.exists():
        return candidate
    root = _development_root()
    if root is not None:
        repo = root / "models" / NEMO_MODEL_DIRNAME
        if repo.exists():
            return repo
    return candidate


def resolve_voice_file(voice: Voice) -> Path:
    """Ruta del .onnx de una voz (entorno → data_dir → repo en desarrollo)."""
    filename = voice.filename
    env = _env("NIRVANA_VOICES_DIR")
    if env:
        return Path(env).expanduser().resolve() / filename
    candidate = default_data_dir() / "voices" / filename
    if is_frozen_build() or candidate.exists():
        return candidate
    root = _development_root()
    if root is not None:
        repo = root / "voices" / filename
        if repo.exists():
            return repo
    return candidate


def stt_model_paths() -> tuple[Path, Path]:
    """Rutas de los modelos Vosk y NeMo."""
    return resolve_vosk_model(), resolve_nemo_model()
