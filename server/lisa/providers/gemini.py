import os
from collections.abc import AsyncIterator, Sequence

from google import genai
from google.genai import types

from lisa.providers.base import ChatMessage, ProviderConfigurationError, TextProvider


class GeminiTextProvider(TextProvider):
    name = "gemini"

    def __init__(
        self,
        model: str,
        api_key: str | None = None,
        max_output_tokens: int = 1024,
        temperature: float = 0.7,
    ) -> None:
        self.model = model
        self.api_key = api_key
        self.max_output_tokens = max_output_tokens
        self.temperature = temperature
        self._client: genai.Client | None = None
        self._async_client: object | None = None

    @property
    def configured(self) -> bool:
        return bool(
            self.api_key
            or os.getenv("GEMINI_API_KEY")
            or os.getenv("GOOGLE_API_KEY")
        )

    @property
    def client(self) -> genai.Client:
        if self._client is None:
            has_env_key = bool(os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY"))
            if not self.api_key and not has_env_key:
                raise ProviderConfigurationError(
                    "GEMINI_API_KEY is not set. Set it in .env or use LISA_PROVIDER=echo."
                )
            self._client = genai.Client(api_key=self.api_key) if self.api_key else genai.Client()
        return self._client

    def _contents(self, messages: Sequence[ChatMessage]) -> list[types.Content]:
        contents: list[types.Content] = []
        for message in messages:
            if not message.text.strip():
                continue
            role = "user" if message.role == "user" else "model"
            contents.append(
                types.Content(
                    role=role,
                    parts=[types.Part.from_text(text=message.text)],
                )
            )
        return contents

    def _config(self, system_prompt: str) -> types.GenerateContentConfig:
        return types.GenerateContentConfig(
            system_instruction=system_prompt,
            max_output_tokens=self.max_output_tokens,
            temperature=self.temperature,
        )

    async def generate(
        self,
        messages: Sequence[ChatMessage],
        system_prompt: str,
    ) -> str:
        response = await self.client.aio.models.generate_content(
            model=self.model,
            contents=self._contents(messages),
            config=self._config(system_prompt),
        )
        return response.text or ""

    async def stream(
        self,
        messages: Sequence[ChatMessage],
        system_prompt: str,
    ) -> AsyncIterator[str]:
        stream = await self.client.aio.models.generate_content_stream(
            model=self.model,
            contents=self._contents(messages),
            config=self._config(system_prompt),
        )
        async for chunk in stream:
            if chunk.text:
                yield chunk.text
