import json
import os
from typing import Any

from fastapi import HTTPException, UploadFile, status
from pydantic import BaseModel, ValidationError

from notes.audio import (
    MAX_AUDIO_BYTES,
    MAX_DURATION_SECONDS,
    AudioValidationError,
    detect_audio_extension,
    get_audio_metadata,
)
from notes.models import VoiceNoteBlock, VoiceNoteResponse
from openrouter import JSON_FORMAT, router_client

VOICE_TRANSCRIPTION_MODEL = "openai/gpt-4o-mini-transcribe"


class _NormalizationResult(BaseModel):
    blocks: list[VoiceNoteBlock]
    discarded_text: str | None = None


async def process_voice_note(
    audio: UploadFile,
    *,
    locale: str = "en",
    timezone: str | None = None,
    recorded_at: str | None = None,
) -> VoiceNoteResponse:
    data = await _read_limited_upload(audio)
    if not data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Audio file is empty.")

    try:
        extension = detect_audio_extension(audio.filename, audio.content_type)
        metadata = get_audio_metadata(data, extension)
    except AudioValidationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc

    duration_seconds = int(round(metadata.duration_seconds))
    if metadata.duration_seconds > MAX_DURATION_SECONDS:
        raise HTTPException(
            status_code=413,
            detail=f"Audio is too long. Maximum duration is {MAX_DURATION_SECONDS} seconds.",
        )

    try:
        transcript = await transcribe_audio(
            data,
            filename=audio.filename or f"voice-note.{extension}",
            content_type=audio.content_type,
            locale=locale,
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Voice transcription failed.",
        ) from exc

    transcript = transcript.strip()
    if not transcript:
        raise HTTPException(
            status_code=422,
            detail="Transcription was empty.",
        )

    try:
        normalized = await normalize_transcript(
            transcript,
            locale=locale,
            timezone=timezone,
            recorded_at=recorded_at,
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Voice note normalization failed.",
        ) from exc

    if not normalized.blocks:
        raise HTTPException(
            status_code=422,
            detail="No useful journal content detected.",
        )

    return VoiceNoteResponse(
        transcript=transcript,
        blocks=normalized.blocks,
        discarded_text=normalized.discarded_text,
        duration_seconds=duration_seconds,
    )


async def transcribe_audio(
    data: bytes,
    *,
    filename: str,
    content_type: str | None,
    locale: str,
) -> str:
    response = await router_client._client.audio.transcriptions.create(
        model=VOICE_TRANSCRIPTION_MODEL,
        file=(filename, data, content_type or "application/octet-stream"),
        language=_transcription_language(locale),
        response_format="json",
    )
    text = getattr(response, "text", None)
    if text is None and isinstance(response, dict):
        text = response.get("text")
    return str(text or "")


async def _read_limited_upload(audio: UploadFile) -> bytes:
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await audio.read(1024 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > MAX_AUDIO_BYTES:
            raise HTTPException(
                status_code=413,
                detail=f"Audio file is too large. Maximum size is {MAX_AUDIO_BYTES} bytes.",
            )
        chunks.append(chunk)
    return b"".join(chunks)


def _transcription_language(locale: str) -> str | None:
    value = (locale or "").strip()
    if not value:
        return None
    return value.replace("_", "-").split("-", 1)[0] or None


async def normalize_transcript(
    transcript: str,
    *,
    locale: str,
    timezone: str | None,
    recorded_at: str | None,
) -> _NormalizationResult:
    response = await router_client.gemini_flash_lite(
        [
            {"role": "system", "content": _NORMALIZATION_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "transcript": transcript,
                        "locale": locale,
                        "timezone": timezone,
                        "recorded_at": recorded_at,
                    },
                    ensure_ascii=False,
                ),
            },
        ],
        response_format=JSON_FORMAT,
    )
    try:
        payload = json.loads(response)
        return _parse_normalization_payload(payload)
    except (json.JSONDecodeError, ValidationError, TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Voice note normalization returned invalid JSON.",
        ) from exc


def _parse_normalization_payload(payload: dict[str, Any]) -> _NormalizationResult:
    if "blocks" not in payload:
        raise ValueError("Missing blocks.")
    return _NormalizationResult.model_validate(
        {
            "blocks": payload.get("blocks") or [],
            "discarded_text": payload.get("discarded_text"),
        }
    )


_NORMALIZATION_SYSTEM_PROMPT = """
You normalize a voice transcript into clean journal note blocks for Linden.
Return strict JSON only with this shape:
{"blocks":[{"kind":"food|water|workout|body|general","text":"...","confidence":0.0,"needs_review":false}],"discarded_text":"optional"}

Rules:
- Split separate food, water, workout, and body-status items into separate blocks.
- Keep user language natural and concise.
- Preserve quantities when spoken.
- Correct obvious speech-to-text errors only when context is strong.
- Handle corrections: if the user replaces a previous phrase, keep only the corrected item.
- Drop filler like "um", "okay", "let me think".
- Do not create blocks for unrelated chatter.
- If nothing useful is detected, return {"blocks":[]}.
- Do not invent details.
- Do not calculate calories, macros, hydration totals beyond explicit water amounts, or workout burn.
- Do not turn vague mentions into precise amounts.
""".strip()
