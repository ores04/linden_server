import os

import openai
from dotenv import load_dotenv
from posthog.ai.openai import AsyncOpenAI
from openai.types.chat import ChatCompletion
from posthog import Posthog

GEMINI_FLASH_LITE = "google/gemini-3.1-flash-lite-preview"
PERPLEXITY_SONAR = "perplexity/sonar"

JSON_FORMAT = {"type": "json_object"}

load_dotenv()

OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")

posthog = Posthog(
    "phc_wEysGAvDGAmiPDgATXnGmubkp8mqMUTf9eU5JFnQnPCJ",
    host="https://eu.i.posthog.com"
)


class OpenRouterClient:
    def __init__(self):
        self._client = AsyncOpenAI(
            api_key=OPENROUTER_API_KEY,
            base_url="https://openrouter.ai/api/v1",
            posthog_client=posthog,
        )
        self._embed_client = openai.AsyncOpenAI(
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

    async def embed(self, texts: list[str], model: str = "openai/text-embedding-3-small") -> list[list[float]]:
        response = await self._embed_client.embeddings.create(model=model, input=texts)
        return [item.embedding for item in response.data]


router_client = OpenRouterClient()

if __name__ == "__main__":
    # test open router connection
    import asyncio

    router_client = OpenRouterClient()
    resp = asyncio.run(
        router_client.chat(GEMINI_FLASH_LITE, [{"role": "user", "content": "Das ist ein api test"}])
    )
    print(resp)
