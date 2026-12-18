"""Choosing the AI model from the settings."""

import pytest

from vexo import providers
from vexo.config import check
from vexo.providers.claude_cli import Claude
from vexo.providers.openai_compat import OpenAICompatible


def test_claude_is_the_default(monkeypatch):
    monkeypatch.setitem(providers.settings, "provider", "claude")
    assert isinstance(providers.create(), Claude)


def test_openai_takes_its_address_model_and_key_name_from_the_settings(monkeypatch):
    for key, value in {"provider": "openai", "openai_base_url": "http://localhost:11434/v1", "openai_model": "llama3.2-vision",
                       "openai_key_env": "MY_KEY", "openai_vision": False}.items():
        monkeypatch.setitem(providers.settings, key, value)
    model = providers.create()
    assert isinstance(model, OpenAICompatible)
    assert (model.url, model.model, model.key_env, model.vision) == (
        "http://localhost:11434/v1", "llama3.2-vision", "MY_KEY", False)


def test_an_unknown_provider_name_falls_back_with_a_warning():
    settings, problems = check({"provider": "gemini-cli"})
    assert settings["provider"] == "claude" and "one of claude, openai" in problems[0]


@pytest.mark.parametrize("name,url,key", [
    ("openrouter", "https://openrouter.ai/api/v1", "OPENROUTER_API_KEY"),
    ("gemini", "https://generativelanguage.googleapis.com/v1beta/openai/", "GEMINI_API_KEY"),
    ("ollama", "http://localhost:11434/v1", "OLLAMA_API_KEY"),
    ("openai", "https://api.openai.com/v1", "OPENAI_API_KEY")])
def test_each_preset_knows_its_address_and_key_variable(monkeypatch, name, url, key):
    monkeypatch.setitem(providers.settings, "provider", name)
    monkeypatch.setitem(providers.settings, "openai_base_url", "")
    monkeypatch.setitem(providers.settings, "openai_key_env", "")
    model = providers.create()
    assert isinstance(model, OpenAICompatible) and (model.url, model.key_env) == (url.rstrip("/"), key)


def test_your_own_address_and_key_name_win_over_the_preset(monkeypatch):
    monkeypatch.setitem(providers.settings, "provider", "openrouter")
    monkeypatch.setitem(providers.settings, "openai_base_url", "http://localhost:1234/v1")
    monkeypatch.setitem(providers.settings, "openai_key_env", "MY_KEY")
    assert providers.endpoint() == ("http://localhost:1234/v1", "MY_KEY")
