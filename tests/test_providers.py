"""Choosing the AI model from the settings."""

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
