from lisa.settings import Settings
from lisa.voice.base import VoiceProvider
from lisa.voice.echo import EchoVoiceProvider
from lisa.voice.gemini_live import GeminiLiveVoiceProvider


def build_voice_provider(config: Settings) -> VoiceProvider:
    provider = config.voice_provider.lower()
    if provider == "echo":
        return EchoVoiceProvider()
    if provider == "gemini":
        return GeminiLiveVoiceProvider(
            model=config.gemini_live_model,
            api_key=config.gemini_api_key,
            voice_name=config.voice_name,
            language=config.voice_language,
            thinking_level=config.voice_thinking_level,
        )
    raise RuntimeError(f"Unknown LISA_VOICE_PROVIDER: {config.voice_provider}")
