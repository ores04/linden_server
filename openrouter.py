import os

from dotenv import load_dotenv
from openai import AsyncOpenAI
from openai.types.chat import ChatCompletion

GEMINI_FLASH_LITE = "google/gemini-3.1-flash-lite-preview"
PERPLEXITY_SONAR = "perplexity/sonar"

JSON_FORMAT = {"type": "json_object"}

load_dotenv()

OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")


class OpenRouterClient:
    def __init__(self):
        self._client = AsyncOpenAI(
            api_key=OPENROUTER_API_KEY,
            base_url="https://openrouter.ai/api/v1",
        )

    async def chat(
        self,
        model: str,
        messages: list[dict],
        response_format: dict | None = None,
    ) -> str:
        kwargs: dict = {"model": model, "messages": messages}
        if response_format is not None:
            kwargs["response_format"] = response_format
        completion = await self._client.chat.completions.create(**kwargs)
        return completion.choices[0].message.content

    async def chat_raw(
        self,
        model: str,
        messages: list[dict],
        tools: list[dict] | None = None,
        response_format: dict | None = None,
    ) -> ChatCompletion:
        kwargs: dict = {"model": model, "messages": messages}
        if response_format is not None:
            kwargs["response_format"] = response_format
        if tools:
            kwargs["tools"] = tools
        return await self._client.chat.completions.create(**kwargs)

    async def gemini_flash_lite(
        self,
        messages: list[dict],
        response_format: dict | None = None,
    ) -> str:
        return await self.chat(GEMINI_FLASH_LITE, messages, response_format=response_format)

    async def perplexity_sonar(self, messages: list[dict]) -> str:
        # Perplexity does not support response_format
        return await self.chat(PERPLEXITY_SONAR, messages)


router_client = OpenRouterClient()

if __name__ == "__main__":
    # test open router connection
    import asyncio

    router_client = OpenRouterClient()
    resp = asyncio.run(
        router_client.chat(GEMINI_FLASH_LITE, [{"role": "user", "content": "Das ist ein api test"}])
    )
    print(resp)
