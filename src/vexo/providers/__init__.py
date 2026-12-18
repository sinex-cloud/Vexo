"""The AI models Vexo can use. `create()` returns the one chosen with the `provider` setting."""

from vexo.config import settings
from vexo.providers.base import Provider


def create() -> Provider:
    if settings["provider"] == "openai":
        from vexo.providers.openai_compat import OpenAICompatible

        return OpenAICompatible(settings["openai_base_url"], settings["openai_model"], settings["openai_key_env"],
                                settings["openai_vision"])
    from vexo.providers.claude_cli import Claude

    return Claude()
