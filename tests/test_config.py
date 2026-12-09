from __future__ import annotations

import os
from pathlib import Path

from artificial_nirvana.adapters.config.toml_store import TomlProfileStore
from artificial_nirvana.config import VoiceCatalog
from artificial_nirvana.core.models import (
    AppConfig,
    AssistantProfile,
    LLMSettings,
    TTSSettings,
    WakeSettings,
)


def test_config_roundtrip_dict():
    config = AppConfig(
        profile=AssistantProfile(
            name="Aria", language="es", gender="male", voice_id="voz-m"
        ),
        llm=LLMSettings(model="modelo-x", api_key="secreta"),
        tts=TTSSettings(enabled=False, length_scale=1.0),
        wake=WakeSettings(enabled=True, phrases="oye aria, hey aria"),
    )
    recovered = AppConfig.from_dict(config.to_dict())
    assert recovered.profile.name == "Aria"
    assert recovered.profile.gender == "male"
    assert recovered.profile.voice_id == "voz-m"
    assert recovered.llm.model == "modelo-x"
    assert recovered.llm.api_key == "secreta"
    assert recovered.tts.enabled is False
    assert recovered.tts.length_scale == 1.0
    assert recovered.wake.enabled is True
    assert recovered.wake.phrases == "oye aria, hey aria"


def test_config_normalizes_invalid_values():
    config = AppConfig(
        profile=AssistantProfile(name="  ", gender="otro", language="xx"),
        llm=LLMSettings(model="", max_tokens=1, max_continuations=99),
        tts=TTSSettings(length_scale=9.0),
    ).normalized()
    assert config.profile.name == "Nirvana"
    assert config.profile.gender == "female"
    assert config.profile.language == "es"
    assert config.llm.model == "qwen/qwen3.8-27b"
    assert config.llm.max_tokens == 64
    assert config.llm.max_continuations == 10
    assert config.tts.length_scale == 2.0


def test_toml_store_roundtrip_and_permissions(tmp_path: Path):
    path = tmp_path / "config.toml"
    store = TomlProfileStore(path)
    config = AppConfig(
        profile=AssistantProfile(name="Nirvana", gender="female"),
        llm=LLMSettings(model="modelo-prueba", api_key="clave"),
        wake=WakeSettings(enabled=True, phrases="oye nirvana"),
    )
    store.save(config)
    assert path.exists()
    if os.name == "posix":
        assert (path.stat().st_mode & 0o777) == 0o600
    loaded = store.load()
    assert loaded.profile.name == "Nirvana"
    assert loaded.llm.model == "modelo-prueba"
    assert loaded.llm.api_key == "clave"
    assert loaded.wake.enabled is True
    assert loaded.wake.phrases == "oye nirvana"


def test_missing_store_returns_defaults(tmp_path: Path):
    loaded = TomlProfileStore(tmp_path / "no-existe.toml").load()
    assert loaded.profile.name == "Nirvana"
    assert loaded.llm.provider == "groq"


def test_voice_catalog_chooses_by_gender_and_language(tmp_path: Path):
    catalog_path = tmp_path / "catalog.toml"
    catalog_path.write_text(
        """
[[voices]]
id = "f-es"
label = "Femenina"
language = "es"
gender = "female"
file = "f-es.onnx"

[[voices]]
id = "m-es"
label = "Masculina"
language = "es"
gender = "male"
file = "m-es.onnx"

[[voices]]
id = "m-en"
label = "Male EN"
language = "en"
gender = "male"
file = "m-en.onnx"
""",
        encoding="utf-8",
    )
    catalog = VoiceCatalog.from_file(catalog_path)
    assert catalog.get("m-es").gender == "male"
    assert [v.id for v in catalog.filter(language="es", gender="male")] == ["m-es"]
    assert catalog.choose(AssistantProfile(gender="male")).id == "m-es"
    assert catalog.choose(AssistantProfile(voice_id="f-es")).id == "f-es"
    assert catalog.choose(AssistantProfile(language="en")).id == "m-en"
