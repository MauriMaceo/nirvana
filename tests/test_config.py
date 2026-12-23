from __future__ import annotations

import os
from pathlib import Path

from nirvana.adapters.config.toml_store import TomlProfileStore
from nirvana.config import VoiceCatalog
from nirvana.core.models import (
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


def test_default_state_dir_creates_with_0700(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    from nirvana.config import default_state_dir
    path = default_state_dir()
    assert path == tmp_path / "nirvana"
    assert path.exists()
    assert (path.stat().st_mode & 0o777) == 0o700


def test_default_state_dir_falls_back_to_home_without_xdg(
    tmp_path, monkeypatch
):
    monkeypatch.delenv("XDG_STATE_HOME", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    from nirvana.config import default_state_dir
    path = default_state_dir()
    assert path == tmp_path / ".local" / "state" / "nirvana"
    assert path.is_dir()


def test_default_state_dir_respects_xdg(tmp_path, monkeypatch):
    custom = tmp_path / "custom_state"
    monkeypatch.setenv("XDG_STATE_HOME", str(custom))
    from nirvana.config import default_state_dir
    path = default_state_dir()
    assert path == custom / "nirvana"


def test_default_state_dir_idempotent(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    from nirvana.config import default_state_dir
    a = default_state_dir()
    b = default_state_dir()
    assert a == b


def _make_fake_repo(tmp_path: Path):
    repo = tmp_path / "repo"
    voices = repo / "voices"
    voices.mkdir(parents=True)
    (voices / "catalog.toml").write_text(
        """[[voices]]
id = "voz-repo"
label = "Voz repo"
language = "es"
gender = "female"
engine = "piper"
file = "voz-repo.onnx"
quality = "high"
""",
        encoding="utf-8",
    )
    (voices / "voz-repo.onnx").write_bytes(b"onnx")
    (repo / "models" / "vosk-model-small-es-0.42").mkdir(parents=True)
    (repo / "models" / "sherpa-onnx-nemo-fast-conformer-transducer-es-1424-int8").mkdir(
        parents=True
    )
    return repo


def test_asset_resolution_dev_falls_back_to_repo(tmp_path, monkeypatch):
    import nirvana.config as config

    repo = _make_fake_repo(tmp_path)
    monkeypatch.delenv("NIRVANA_VOSK_MODEL", raising=False)
    monkeypatch.delenv("NIRVANA_STT_MODEL", raising=False)
    monkeypatch.delenv("NIRVANA_VOICES_DIR", raising=False)
    monkeypatch.delenv("NIRVANA_VOICES_CATALOG", raising=False)
    monkeypatch.setattr(config, "default_data_dir", lambda: tmp_path / "data")
    monkeypatch.setattr(config, "is_frozen_build", lambda: False)
    monkeypatch.setattr(config, "_development_root", lambda: repo)
    assert config.default_models_dir() == tmp_path / "data" / "models"
    assert config.resolve_vosk_model() == (
        repo / "models" / "vosk-model-small-es-0.42"
    )
    assert config.resolve_nemo_model() == (
        repo
        / "models"
        / "sherpa-onnx-nemo-fast-conformer-transducer-es-1424-int8"
    )
    assert config.default_voices_dir() == repo / "voices"
    assert config.default_catalog_path() == repo / "voices" / "catalog.toml"
    voice = config.VoiceCatalog.from_file(
        repo / "voices" / "catalog.toml"
    ).voices[0]
    assert config.resolve_voice_file(voice) == repo / "voices" / "voz-repo.onnx"


def test_asset_resolution_frozen_never_uses_repo(tmp_path, monkeypatch):
    import nirvana.config as config

    repo = _make_fake_repo(tmp_path)
    monkeypatch.delenv("NIRVANA_VOSK_MODEL", raising=False)
    monkeypatch.delenv("NIRVANA_STT_MODEL", raising=False)
    monkeypatch.delenv("NIRVANA_VOICES_DIR", raising=False)
    monkeypatch.delenv("NIRVANA_VOICES_CATALOG", raising=False)
    monkeypatch.setattr(config, "default_data_dir", lambda: tmp_path / "data")
    monkeypatch.setattr(config, "is_frozen_build", lambda: True)
    monkeypatch.setattr(config, "_development_root", lambda: repo)
    data = tmp_path / "data"
    assert config.resolve_vosk_model() == (
        data / "models" / "vosk-model-small-es-0.42"
    )
    assert config.resolve_nemo_model() == (
        data
        / "models"
        / "sherpa-onnx-nemo-fast-conformer-transducer-es-1424-int8"
    )
    assert config.default_voices_dir() == data / "voices"
    voice = config.VoiceCatalog.from_file(
        repo / "voices" / "catalog.toml"
    ).voices[0]
    assert config.resolve_voice_file(voice) == (
        data / "voices" / voice.filename
    )
    packaged = (
        Path(config.__file__).resolve().parent / "data" / "catalog.toml"
    )
    assert packaged.exists()
    assert config.default_catalog_path() == packaged


def test_packaged_catalog_resolves_relative_to_file_in_dev(tmp_path, monkeypatch):
    import nirvana.config as config

    monkeypatch.delenv("NIRVANA_VOICES_CATALOG", raising=False)
    monkeypatch.setattr(config, "default_data_dir", lambda: tmp_path / "data")
    monkeypatch.setattr(config, "is_frozen_build", lambda: False)
    monkeypatch.setattr(config, "_development_root", lambda: None)
    packaged = (
        Path(config.__file__).resolve().parent / "data" / "catalog.toml"
    )
    assert config.default_catalog_path() == packaged
    assert config.default_voices_dir() == tmp_path / "data" / "voices"


def test_asset_resolution_env_overrides_data_and_repo(tmp_path, monkeypatch):
    import nirvana.config as config

    repo = _make_fake_repo(tmp_path)
    monkeypatch.setattr(config, "default_data_dir", lambda: tmp_path / "data")
    monkeypatch.setattr(config, "is_frozen_build", lambda: False)
    monkeypatch.setattr(config, "_development_root", lambda: repo)
    monkeypatch.setenv("NIRVANA_VOSK_MODEL", str(tmp_path / "vosk-env"))
    monkeypatch.setenv("NIRVANA_STT_MODEL", str(tmp_path / "nemo-env"))
    monkeypatch.setenv("NIRVANA_VOICES_DIR", str(tmp_path / "voices-env"))
    assert config.resolve_vosk_model() == tmp_path / "vosk-env"
    assert config.resolve_nemo_model() == tmp_path / "nemo-env"
    voice = config.VoiceCatalog.from_file(
        repo / "voices" / "catalog.toml"
    ).voices[0]
    assert config.resolve_voice_file(voice) == (
        tmp_path / "voices-env" / voice.filename
    )


def test_asset_resolution_prefers_data_dir_over_repo(tmp_path, monkeypatch):
    import nirvana.config as config

    repo = _make_fake_repo(tmp_path)
    data = tmp_path / "data"
    (data / "models" / "vosk-model-small-es-0.42").mkdir(parents=True)
    (data / "models" / "sherpa-onnx-nemo-fast-conformer-transducer-es-1424-int8").mkdir(
        parents=True
    )
    (data / "voices").mkdir(parents=True)
    (data / "voices" / "voz-repo.onnx").write_bytes(b"data")
    monkeypatch.delenv("NIRVANA_VOSK_MODEL", raising=False)
    monkeypatch.delenv("NIRVANA_STT_MODEL", raising=False)
    monkeypatch.delenv("NIRVANA_VOICES_DIR", raising=False)
    monkeypatch.setattr(config, "default_data_dir", lambda: data)
    monkeypatch.setattr(config, "is_frozen_build", lambda: False)
    monkeypatch.setattr(config, "_development_root", lambda: repo)
    assert config.resolve_vosk_model() == (
        data / "models" / "vosk-model-small-es-0.42"
    )
    assert config.resolve_nemo_model() == (
        data
        / "models"
        / "sherpa-onnx-nemo-fast-conformer-transducer-es-1424-int8"
    )
    assert config.default_voices_dir() == data / "voices"
    voice = config.VoiceCatalog.from_file(
        repo / "voices" / "catalog.toml"
    ).voices[0]
    assert config.resolve_voice_file(voice) == data / "voices" / voice.filename


def test_asset_resolution_missing_data_returns_data_dir_candidate(
    tmp_path, monkeypatch
):
    import nirvana.config as config

    monkeypatch.delenv("NIRVANA_VOSK_MODEL", raising=False)
    monkeypatch.delenv("NIRVANA_STT_MODEL", raising=False)
    monkeypatch.setattr(config, "default_data_dir", lambda: tmp_path / "data")
    monkeypatch.setattr(config, "is_frozen_build", lambda: False)
    monkeypatch.setattr(config, "_development_root", lambda: tmp_path / "repo")
    data = tmp_path / "data"
    assert config.resolve_vosk_model() == (
        data / "models" / "vosk-model-small-es-0.42"
    )
    assert config.resolve_nemo_model() == (
        data
        / "models"
        / "sherpa-onnx-nemo-fast-conformer-transducer-es-1424-int8"
    )


def test_load_environment_ignored_en_frozen(tmp_path, monkeypatch):
    import nirvana.config as config

    env_file = tmp_path / ".env"
    env_file.write_text("NIRVANA_FROZEN_TEST=1\n", encoding="utf-8")
    monkeypatch.setattr(config, "find_project_root", lambda: tmp_path)
    monkeypatch.setattr(config, "is_frozen_build", lambda: True)
    monkeypatch.setattr(config, "_ENV_LOADED", False)
    monkeypatch.delenv("NIRVANA_FROZEN_TEST", raising=False)
    config.load_environment()
    assert "NIRVANA_FROZEN_TEST" not in __import__("os").environ


def test_resolve_api_key_openai_prioriza_explicita_y_entorno(monkeypatch):
    import nirvana.config as config

    monkeypatch.setattr(config, "load_environment", lambda: None)
    monkeypatch.delenv("NIRVANA_OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "clave-estandar")
    monkeypatch.setenv("NIRVANA_OPENAI_API_KEY", "clave-nirvana")
    assert config.resolve_api_key(LLMSettings(provider="openai")) == (
        "clave-nirvana"
    )
    assert config.resolve_api_key(
        LLMSettings(provider="openai", api_key="explicita")
    ) == "explicita"
    monkeypatch.delenv("NIRVANA_OPENAI_API_KEY")
    assert config.resolve_api_key(LLMSettings(provider="openai")) == (
        "clave-estandar"
    )


def test_resolve_base_url_openai_desde_config_y_entorno(monkeypatch):
    import nirvana.config as config

    monkeypatch.setattr(config, "load_environment", lambda: None)
    monkeypatch.delenv("NIRVANA_OPENAI_BASE_URL", raising=False)
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    assert config.resolve_base_url(
        LLMSettings(provider="openai", base_url="http://explicita/v1")
    ) == "http://explicita/v1"
    assert config.resolve_base_url(LLMSettings(provider="groq")) == ""
    monkeypatch.setenv("OPENAI_BASE_URL", "http://entorno/v1")
    assert config.resolve_base_url(LLMSettings(provider="openai")) == (
        "http://entorno/v1"
    )
    monkeypatch.setenv("NIRVANA_OPENAI_BASE_URL", "http://nirvana/v1")
    assert config.resolve_base_url(LLMSettings(provider="openai")) == (
        "http://nirvana/v1"
    )
