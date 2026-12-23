"""Composition root: lee configuración y cablea adaptadores."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .adapters.assets.downloader import AssetManager
from .adapters.config.toml_store import TomlProfileStore
from .adapters.llm.groq import GroqChatModel
from .adapters.llm.openai_compat import OpenAICompatChatModel
from .adapters.stt.local import LocalSTT
from .adapters.tts.piper import PiperTTS
from .config import VoiceCatalog, default_state_dir, default_voices_dir
from .core.assistant import Assistant
from .core.models import AppConfig, LLMSettings, Voice
from .core.ports import ChatModel


def _make_groq_model(settings: LLMSettings) -> GroqChatModel:
    return GroqChatModel(
        model=settings.model,
        api_key=settings.api_key,
        base_url=settings.base_url,
        max_tokens=settings.max_tokens,
        max_continuations=settings.max_continuations,
        thinking=settings.thinking,
    )


def _make_openai_model(settings: LLMSettings) -> OpenAICompatChatModel:
    return OpenAICompatChatModel(
        model=settings.model,
        api_key=settings.api_key,
        base_url=settings.base_url,
        max_tokens=settings.max_tokens,
        max_continuations=settings.max_continuations,
        thinking=settings.thinking,
    )


PROVIDER_FACTORIES = {
    "groq": _make_groq_model,
    "openai": _make_openai_model,
}
PROVIDERS = tuple(PROVIDER_FACTORIES)


def build_llm(
    provider: str,
    config: AppConfig | LLMSettings,
) -> ChatModel:
    """Construye el adaptador ChatModel registrado para ``provider``."""
    settings = config.llm if isinstance(config, AppConfig) else config
    key = (provider or "").strip().lower()
    factory = PROVIDER_FACTORIES.get(key)
    if factory is None:
        raise ValueError(
            f"Proveedor conversacional no soportado: {provider!r}. "
            f"Disponibles: {', '.join(PROVIDERS)}."
        )
    return factory(settings.normalized())


def _make_chat_model(config: AppConfig):
    return build_llm(config.llm.provider, config)


def build_assistant(
    config_path: Path | None = None,
    *,
    enable_stt: bool = True,
) -> Assistant:
    """Crea la sesión completa lista para usar."""
    try:
        #//Fase 1 usará este directorio para stt_pause.json (D9 en CONTEXT.md)//
        default_state_dir()
    except Exception as exc:
        print(
            f"[Nirvana] No se pudo crear el directorio de estado: "
            f"{type(exc).__name__}: {exc}",
            file=sys.stderr,
        )
    store = TomlProfileStore(config_path)
    config = store.load()
    catalog = VoiceCatalog.default()
    voices_dir = default_voices_dir()

    def make_tts(cfg: AppConfig, voice: Voice):
        return PiperTTS(voice, voices_dir, cfg.tts)

    stt = LocalSTT(config.profile.name) if enable_stt else None

    assistant = Assistant(
        config,
        store,
        catalog,
        voices_dir,
        chat_model_factory=_make_chat_model,
        tts_factory=make_tts,
        stt=stt,
    )
    return assistant


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="nirvana",
        description="Nirvana: asistente conversacional modular.",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Ruta alternativa al archivo config.toml.",
    )
    parser.add_argument(
        "--no-voice",
        action="store_true",
        help="Arranca sin cargar el reconocimiento de voz local.",
    )
    parser.add_argument(
        "--background",
        action="store_true",
        help="Arranca minimizado en la bandeja del sistema.",
    )
    args = parser.parse_args(argv)

    try:
        assistant = build_assistant(
            config_path=args.config,
            enable_stt=not args.no_voice,
        )
    except Exception as exc:
        print(
            f"[Nirvana] No se pudo iniciar: "
            f"{type(exc).__name__}: {exc}",
            file=sys.stderr,
        )
        return 1

    try:
        asset_manager = AssetManager.from_manifest()
    except Exception as exc:
        print(
            f"[Nirvana] No se pudo cargar el manifiesto de modelos: "
            f"{type(exc).__name__}: {exc}",
            file=sys.stderr,
        )
        asset_manager = None

    try:
        from .adapters.ui.qt.app import run

        return run(
            assistant,
            background=args.background,
            asset_manager=asset_manager,
        )
    except Exception as exc:
        print(
            f"[Nirvana] Error en la interfaz: "
            f"{type(exc).__name__}: {exc}",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
