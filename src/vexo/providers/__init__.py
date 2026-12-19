"""The AI models Vexo can use. `create()` returns the one chosen with the `provider` setting."""

from vexo.config import settings
from vexo.providers.base import Provider

# Ready-made addresses for the OpenAI-compatible adapter: provider name -> (base url, name of the key variable)
PRESETS = {
    "openai": ("https://api.openai.com/v1", "OPENAI_API_KEY"),
    "openrouter": ("https://openrouter.ai/api/v1", "OPENROUTER_API_KEY"),
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai/", "GEMINI_API_KEY"),
    "ollama": ("http://localhost:11434/v1", "OLLAMA_API_KEY"),
}


def endpoint() -> tuple[str, str]:
    """(base url, key variable) for the chosen provider. Your own openai_base_url / openai_key_env win over the preset."""
    url, key = PRESETS[settings["provider"]]
    if settings["openai_base_url"] != "":
        url = settings["openai_base_url"]
    if settings["openai_key_env"] != "":
        key = settings["openai_key_env"]
    return url, key


def create() -> Provider:
    if settings["provider"] in PRESETS:
        from vexo.providers.openai_compat import OpenAICompatible

        url, key = endpoint()
        return OpenAICompatible(url, settings["openai_model"], key, settings["openai_vision"])
    from vexo.providers.claude_cli import Claude

    return Claude()


_NAMES = {"openai": "OpenAI", "openrouter": "OpenRouter", "gemini": "Gemini", "ollama": "Ollama"}


def label() -> str:
    """The name shown on screen while this AI works: "Claude", "Ollama", ..."""
    return _NAMES.get(settings["provider"], "Claude")
