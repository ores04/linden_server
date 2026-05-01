import asyncio


def test_transcribe_audio_uses_openrouter_stt_json(monkeypatch):
    import openrouter

    captured = {}

    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {"text": "hello from audio"}

    class FakeAsyncClient:
        def __init__(self, *, timeout):
            captured["timeout"] = timeout

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def post(self, url, *, headers, json):
            captured["url"] = url
            captured["headers"] = headers
            captured["json"] = json
            return FakeResponse()

    monkeypatch.setenv("OPENROUTER_API_KEY", "test-openrouter-key")
    monkeypatch.setattr(openrouter.httpx, "AsyncClient", FakeAsyncClient)

    transcript = asyncio.run(
        openrouter.OpenRouterClient().transcribe_audio(
            model="openai/gpt-4o-mini-transcribe",
            data=b"audio bytes",
            audio_format="wav",
            language="en",
        )
    )

    assert transcript == "hello from audio"
    assert captured["url"] == "https://openrouter.ai/api/v1/audio/transcriptions"
    assert captured["headers"] == {
        "Authorization": "Bearer test-openrouter-key",
        "Content-Type": "application/json",
    }
    assert captured["json"] == {
        "model": "openai/gpt-4o-mini-transcribe",
        "input_audio": {
            "data": "YXVkaW8gYnl0ZXM=",
            "format": "wav",
        },
        "language": "en",
    }
