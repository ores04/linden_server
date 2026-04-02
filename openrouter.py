import os
from openai import AsyncOpenAI

GEMINI_FLASH_LITE = "google/gemini-2.0-flash-lite"
PERPLEXITY_SONAR = "perplexity/sonar"


class OpenRouterClient:
    def __init__(self):
        self._client = AsyncOpenAI(
            api_key=os.environ["OPENROUTER_API_KEY"],
            base_url="https://openrouter.ai/api/v1",
        )

    async def chat(
        self,
        model: str,
        messages: list[dict],
        **kwargs,
    ):
        return await self._client.chat.completions.create(
            model=model,
            messages=messages,
            **kwargs,
        )

    async def gemini_flash_lite(self, messages: list[dict], **kwargs):
        return await self.chat(GEMINI_FLASH_LITE, messages, **kwargs)

    async def perplexity_sonar(self, messages: list[dict], **kwargs):
        return await self.chat(PERPLEXITY_SONAR, messages, **kwargs)


router_client = OpenRouterClient()
