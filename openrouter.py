import base64
import os
from typing import Any

import httpx
import openai
from dotenv import load_dotenv
from openai import AsyncOpenAI
from openai.types.chat import ChatCompletion
from posthog import Posthog

GEMINI_FLASH_LITE = "google/gemini-3.1-flash-lite-preview"
PERPLEXITY_SONAR = "perplexity/sonar"

JSON_FORMAT = {"type": "json_object"}

load_dotenv()

OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"

posthog = Posthog(
    "phc_wEysGAvDGAmiPDgATXnGmubkp8mqMUTf9eU5JFnQnPCJ",
    host="https://eu.i.posthog.com"
)


class OpenRouterClient:
    def __init__(self, api_key: str | None = None):
        _key = api_key or OPENROUTER_API_KEY
        self._client = AsyncOpenAI(
            api_key=_key,
            base_url=OPENROUTER_BASE_URL,
        )
        self._embed_client = openai.AsyncOpenAI(
            api_key=_key,
            base_url=OPENROUTER_BASE_URL,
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

    async def embed(
        self,
        texts: list[str],
        model: str = "openai/text-embedding-3-small",
        dimensions: int | None = None,
    ) -> list[list[float]]:
        kwargs: dict[str, Any] = {"model": model, "input": texts, "encoding_format": "float"}
        if dimensions is not None:
            kwargs["dimensions"] = dimensions
        response = await self._embed_client.embeddings.create(**kwargs)
        return [item.embedding for item in response.data]

    async def transcribe_audio(
        self,
        *,
        model: str,
        data: bytes,
        audio_format: str,
        language: str | None = None,
    ) -> str:
        payload: dict[str, Any] = {
            "model": model,
            "input_audio": {
                "data": base64.b64encode(data).decode("ascii"),
                "format": audio_format,
            },
        }
        if language is not None:
            payload["language"] = language

        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                f"{OPENROUTER_BASE_URL}/audio/transcriptions",
                headers={
                    "Authorization": f"Bearer {_openrouter_api_key()}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )

        response.raise_for_status()
        result = response.json()
        text = result.get("text")
        if not isinstance(text, str):
            raise RuntimeError("OpenRouter transcription response did not include text.")
        return text


def _openrouter_api_key() -> str:
    api_key = os.getenv("OPENROUTER_API_KEY") or OPENROUTER_API_KEY
    if not api_key:
        raise RuntimeError("OPENROUTER_API_KEY must be configured.")
    return api_key


router_client = OpenRouterClient()

if __name__ == "__main__":
    # test open router connection
    import asyncio

    router_client = OpenRouterClient()
    resp = asyncio.run(
        router_client.chat(GEMINI_FLASH_LITE, [{"role": "user", "content": "Das ist ein api test"}])
    )
    print(resp)
