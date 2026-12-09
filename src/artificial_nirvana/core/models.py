"""Modelos de dominio del asistente.

Son estructuras simples, sin dependencias de UI, red ni audio. Todo el
núcleo trabaja con estos tipos y los adaptadores los traducen a sus
formatos concretos.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any

GENDERS = ("female", "male")
GENDER_LABELS = {"female": "Femenina", "male": "Masculina"}
LANGUAGES = ("es", "en")
LANGUAGE_LABELS = {"es": "Español", "en": "English"}
THEMES = ("light", "dark")


@dataclass(frozen=True, slots=True)
class Message:
    """Un mensaje de la conversación."""

    role: str
    content: str

    def as_dict(self) -> dict[str, str]:
        return {"role": self.role, "content": self.content}


@dataclass(frozen=True, slots=True)
class GenerationOptions:
    """Ajustes efímeros para un turno concreto.

    El núcleo los calcula según la profundidad de la pregunta. Un valor
    ``None`` significa "usa el valor configurado en el adaptador".
    """

    max_tokens: int | None = None
    max_continuations: int | None = None


@dataclass(frozen=True, slots=True)
class Voice:
    """Una voz disponible en el catálogo local."""

    id: str
    label: str
    language: str = "es"
    gender: str = "female"
    engine: str = "piper"
    file: str = ""
    quality: str = ""

    @property
    def filename(self) -> str:
        return self.file or f"{self.id}.onnx"

    @property
    def language_label(self) -> str:
        return LANGUAGE_LABELS.get(self.language, self.language.upper())

    @property
    def gender_label(self) -> str:
        return GENDER_LABELS.get(self.gender, self.gender)


@dataclass
class AssistantProfile:
    """Identidad y voz del asistente."""

    name: str = "Nirvana"
    language: str = "es"
    gender: str = "female"
    voice_id: str = ""

    def normalized(self) -> "AssistantProfile":
        name = " ".join(self.name.split()) or "Nirvana"
        language = self.language if self.language in LANGUAGES else "es"
        gender = self.gender if self.gender in GENDERS else "female"
        return replace(
            self,
            name=name,
            language=language,
            gender=gender,
            voice_id=self.voice_id.strip(),
        )


@dataclass
class LLMSettings:
    """Configuración del modelo conversacional."""

    provider: str = "groq"
    model: str = "qwen/qwen3.8-27b"
    api_key: str = ""
    base_url: str = ""
    max_tokens: int = 600
    max_continuations: int = 3
    thinking: bool = False

    def normalized(self) -> "LLMSettings":
        return replace(
            self,
            provider=(self.provider or "groq").strip().lower(),
            model=self.model.strip() or "qwen/qwen3.8-27b",
            api_key=self.api_key.strip(),
            base_url=self.base_url.strip(),
            max_tokens=max(64, min(int(self.max_tokens), 8192)),
            max_continuations=max(0, min(int(self.max_continuations), 10)),
        )


@dataclass
class TTSSettings:
    """Prosodia y activación de la síntesis de voz."""

    enabled: bool = True
    length_scale: float = 1.2
    noise_scale: float = 0.35
    noise_w_scale: float = 0.85

    def normalized(self) -> "TTSSettings":
        return replace(
            self,
            length_scale=max(0.5, min(float(self.length_scale), 2.0)),
            noise_scale=max(0.0, min(float(self.noise_scale), 1.0)),
            noise_w_scale=max(0.0, min(float(self.noise_w_scale), 1.0)),
        )


@dataclass
class WakeSettings:
    """Conversación automática por palabra de activación."""

    enabled: bool = False
    phrases: str = ""

    def normalized(self) -> "WakeSettings":
        return replace(self, phrases=" ".join(self.phrases.split()))

    def wake_words(self, assistant_name: str) -> list[str]:
        """Nombre del asistente + alias escritos a mano, sin duplicados."""
        raw = [assistant_name, *self.phrases.replace(";", ",").split(",")]
        seen: set[str] = set()
        result: list[str] = []
        for item in raw:
            word = " ".join(item.split())
            key = word.casefold()
            if word and key not in seen:
                seen.add(key)
                result.append(word)
        return result


@dataclass
class UISettings:
    """Preferencias de la interfaz."""

    theme: str = "light"
    font_size: int = 14
    max_history: int = 20
    max_context: int = 10

    def normalized(self) -> "UISettings":
        return replace(
            self,
            theme=self.theme if self.theme in THEMES else "light",
            font_size=max(10, min(int(self.font_size), 24)),
            max_history=max(2, min(int(self.max_history), 200)),
            max_context=max(2, min(int(self.max_context), self.max_history)),
        )


@dataclass
class AppConfig:
    """Configuración completa y persistente de la aplicación."""

    profile: AssistantProfile = field(default_factory=AssistantProfile)
    llm: LLMSettings = field(default_factory=LLMSettings)
    tts: TTSSettings = field(default_factory=TTSSettings)
    wake: WakeSettings = field(default_factory=WakeSettings)
    ui: UISettings = field(default_factory=UISettings)

    def normalized(self) -> "AppConfig":
        profile = self.profile.normalized()
        llm = self.llm.normalized()
        tts = self.tts.normalized()
        wake = self.wake.normalized()
        ui = self.ui.normalized()
        return AppConfig(profile=profile, llm=llm, tts=tts, wake=wake, ui=ui)

    def to_dict(self) -> dict[str, Any]:
        return {
            "assistant": {
                "name": self.profile.name,
                "language": self.profile.language,
                "gender": self.profile.gender,
                "voice": self.profile.voice_id,
            },
            "llm": {
                "provider": self.llm.provider,
                "model": self.llm.model,
                "api_key": self.llm.api_key,
                "base_url": self.llm.base_url,
                "max_tokens": self.llm.max_tokens,
                "max_continuations": self.llm.max_continuations,
                "thinking": self.llm.thinking,
            },
            "tts": {
                "enabled": self.tts.enabled,
                "length_scale": self.tts.length_scale,
                "noise_scale": self.tts.noise_scale,
                "noise_w_scale": self.tts.noise_w_scale,
            },
            "wake": {
                "enabled": self.wake.enabled,
                "phrases": self.wake.phrases,
            },
            "ui": {
                "theme": self.ui.theme,
                "font_size": self.ui.font_size,
                "max_history": self.ui.max_history,
                "max_context": self.ui.max_context,
            },
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AppConfig":
        assistant = data.get("assistant", {}) or {}
        llm = data.get("llm", {}) or {}
        tts = data.get("tts", {}) or {}
        wake = data.get("wake", {}) or {}
        ui = data.get("ui", {}) or {}

        return cls(
            profile=AssistantProfile(
                name=str(assistant.get("name", "Nirvana")),
                language=str(assistant.get("language", "es")),
                gender=str(assistant.get("gender", "female")),
                voice_id=str(assistant.get("voice", "")),
            ),
            llm=LLMSettings(
                provider=str(llm.get("provider", "groq")),
                model=str(llm.get("model", "qwen/qwen3.8-27b")),
                api_key=str(llm.get("api_key", "")),
                base_url=str(llm.get("base_url", "")),
                max_tokens=int(llm.get("max_tokens", 600)),
                max_continuations=int(llm.get("max_continuations", 3)),
                thinking=bool(llm.get("thinking", False)),
            ),
            tts=TTSSettings(
                enabled=bool(tts.get("enabled", True)),
                length_scale=float(tts.get("length_scale", 1.2)),
                noise_scale=float(tts.get("noise_scale", 0.35)),
                noise_w_scale=float(tts.get("noise_w_scale", 0.85)),
            ),
            wake=WakeSettings(
                enabled=bool(wake.get("enabled", False)),
                phrases=str(wake.get("phrases", "")),
            ),
            ui=UISettings(
                theme=str(ui.get("theme", "light")),
                font_size=int(ui.get("font_size", 14)),
                max_history=int(ui.get("max_history", 20)),
                max_context=int(ui.get("max_context", 10)),
            ),
        ).normalized()
