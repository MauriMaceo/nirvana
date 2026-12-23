from __future__ import annotations

import sys
import types

import pytest

import nirvana.config as config
from nirvana.adapters.llm.groq import GroqChatModel
from nirvana.adapters.llm.openai_compat import OpenAICompatChatModel


@pytest.fixture
def clean_timeout_env(monkeypatch):
    monkeypatch.setattr(config, "load_environment", lambda: None)
    for name in (
        "NIRVANA_LLM_TIMEOUT",
        "NIRVANA_LLM_CONNECT_TIMEOUT",
        "NIRVANA_GROQ_API_KEY",
        "GROQ_API_KEY",
        "NIRVANA_OPENAI_API_KEY",
        "OPENAI_API_KEY",
        "NIRVANA_OPENAI_BASE_URL",
        "OPENAI_BASE_URL",
    ):
        monkeypatch.delenv(name, raising=False)


def _fake_sdk(monkeypatch, module_name: str, class_name: str):
    captured: dict = {}

    class FakeSDK:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    module = types.ModuleType(module_name)
    setattr(module, class_name, FakeSDK)
    monkeypatch.setitem(sys.modules, module_name, module)
    return captured


def test_timeouts_por_defecto_son_60(clean_timeout_env):
    assert config.resolve_llm_timeout() == 60.0
    assert config.resolve_llm_connect_timeout() == 60.0
    groq = GroqChatModel(model="m")
    openai = OpenAICompatChatModel(model="m")
    assert groq.timeout == 60.0
    assert groq.connect_timeout == 60.0
    assert openai.timeout == 60.0
    assert openai.connect_timeout == 60.0


def test_env_timeout_invalido_o_negativo_cae_al_default(
    clean_timeout_env, monkeypatch
):
    monkeypatch.setenv("NIRVANA_LLM_TIMEOUT", "mucho")
    monkeypatch.setenv("NIRVANA_LLM_CONNECT_TIMEOUT", "-5")
    assert config.resolve_llm_timeout() == 60.0
    assert config.resolve_llm_connect_timeout() == 60.0


def test_groq_pasa_timeout_y_connect_al_sdk(clean_timeout_env, monkeypatch):
    monkeypatch.setenv("NIRVANA_LLM_TIMEOUT", "15")
    monkeypatch.setenv("NIRVANA_LLM_CONNECT_TIMEOUT", "5")
    captured = _fake_sdk(monkeypatch, "groq", "Groq")
    model = GroqChatModel(model="m", api_key="sk-test")
    model._get_client()
    timeout = captured["timeout"]
    assert timeout.read == 15.0
    assert timeout.connect == 5.0


def test_openai_pasa_timeout_al_sdk_si_coinciden(clean_timeout_env, monkeypatch):
    monkeypatch.setenv("NIRVANA_LLM_TIMEOUT", "25")
    captured = _fake_sdk(monkeypatch, "openai", "OpenAI")
    model = OpenAICompatChatModel(
        model="m",
        api_key="sk-test",
        base_url="http://localhost:11434/v1",
    )
    model._get_client()
    assert captured["timeout"] == 25.0


def test_openai_pasa_connect_timeout_al_sdk(clean_timeout_env, monkeypatch):
    monkeypatch.setenv("NIRVANA_LLM_CONNECT_TIMEOUT", "3")
    captured = _fake_sdk(monkeypatch, "openai", "OpenAI")
    model = OpenAICompatChatModel(
        model="m",
        api_key="sk-test",
        base_url="http://localhost:11434/v1",
    )
    model._get_client()
    timeout = captured["timeout"]
    assert timeout.connect == 3.0
    assert timeout.read == 60.0
