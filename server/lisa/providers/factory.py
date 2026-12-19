from lisa.providers.base import ProviderConfigurationError, TextProvider
from lisa.providers.echo import EchoTextProvider
from lisa.providers.gemini import GeminiTextProvider
from lisa.settings import Settings


def build_text_provider(settings: Settings) -> TextProvider:
    provider = settings.provider.lower()
    if provider == "echo":
        return EchoTextProvider()
    if provider == "gemini":
        return GeminiTextProvider(
            model=settings.gemini_text_model,
            api_key=settings.gemini_api_key,
        )
    raise ProviderConfigurationError(f"Unknown LISA_PROVIDER: {settings.provider}")
