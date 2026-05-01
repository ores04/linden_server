from io import BytesIO
from types import SimpleNamespace
import wave

from fastapi.testclient import TestClient

from auth import get_current_user
from main import app
from notes.models import VoiceNoteBlock


def _fake_user():
    return SimpleNamespace(id="user-123", email="user@example.com")


def _wav_bytes(duration_seconds: float = 1.0) -> bytes:
    sample_rate = 8000
    frames = int(sample_rate * duration_seconds)
    buffer = BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(1)
        wav.setframerate(sample_rate)
        wav.writeframes(b"\x80" * frames)
    return buffer.getvalue()


def _audio_file(duration_seconds: float = 1.0):
    return {"audio": ("voice.wav", _wav_bytes(duration_seconds), "audio/wav")}


def test_process_voice_note_valid_audio_returns_normalized_blocks(client, monkeypatch):
    import notes.service as voice_service

    async def fake_transcribe(*args, **kwargs):
        return "I had two eggs and drank 500 milliliters of water."

    async def fake_normalize(transcript, **kwargs):
        assert transcript == "I had two eggs and drank 500 milliliters of water."
        return voice_service._NormalizationResult(
            blocks=[
                VoiceNoteBlock(
                    kind="food",
                    text="Had two eggs.",
                    confidence=0.93,
                    needs_review=False,
                ),
                VoiceNoteBlock(
                    kind="water",
                    text="Drank 500 milliliters of water.",
                    confidence=0.95,
                    needs_review=False,
                ),
            ]
        )

    monkeypatch.setattr(voice_service, "transcribe_audio", fake_transcribe)
    monkeypatch.setattr(voice_service, "normalize_transcript", fake_normalize)

    response = client.post(
        "/notes/process-voice",
        files=_audio_file(),
        data={"locale": "en", "timezone": "Europe/Berlin"},
    )

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["transcript"] == "I had two eggs and drank 500 milliliters of water."
    assert data["duration_seconds"] == 1
    assert data["blocks"] == [
        {
            "kind": "food",
            "text": "Had two eggs.",
            "confidence": 0.93,
            "needs_review": False,
        },
        {
            "kind": "water",
            "text": "Drank 500 milliliters of water.",
            "confidence": 0.95,
            "needs_review": False,
        },
    ]


def test_process_voice_note_missing_audio_returns_400(client):
    response = client.post("/notes/process-voice", data={"locale": "en"})

    assert response.status_code == 400
    assert response.json()["detail"] == "Missing required audio file."


def test_process_voice_note_requires_auth(monkeypatch):
    import notes.service as voice_service

    async def fake_transcribe(*args, **kwargs):
        return "Had yogurt."

    monkeypatch.setattr(voice_service, "transcribe_audio", fake_transcribe)
    app.dependency_overrides.clear()
    try:
        with TestClient(app) as unauthenticated_client:
            response = unauthenticated_client.post(
                "/notes/process-voice",
                files=_audio_file(),
            )
    finally:
        app.dependency_overrides[get_current_user] = _fake_user

    assert response.status_code == 401


def test_process_voice_note_too_long_audio_returns_413(client, monkeypatch):
    import notes.service as voice_service

    async def fake_transcribe(*args, **kwargs):
        raise AssertionError("Transcription should not run for over-long audio.")

    monkeypatch.setattr(voice_service, "transcribe_audio", fake_transcribe)

    response = client.post(
        "/notes/process-voice",
        files=_audio_file(duration_seconds=61.0),
    )

    assert response.status_code == 413
    assert "too long" in response.json()["detail"]


def test_process_voice_note_too_large_audio_returns_413(client, monkeypatch):
    import notes.service as voice_service

    async def fake_transcribe(*args, **kwargs):
        raise AssertionError("Transcription should not run for over-large audio.")

    monkeypatch.setattr(voice_service, "MAX_AUDIO_BYTES", 8)
    monkeypatch.setattr(voice_service, "transcribe_audio", fake_transcribe)

    response = client.post("/notes/process-voice", files=_audio_file())

    assert response.status_code == 413
    assert "too large" in response.json()["detail"]


def test_process_voice_note_unsupported_audio_type_returns_400(client):
    response = client.post(
        "/notes/process-voice",
        files={"audio": ("voice.txt", b"hello", "text/plain")},
    )

    assert response.status_code == 400
    assert "Unsupported audio type" in response.json()["detail"]


def test_process_voice_note_invalid_recorded_at_returns_400(client):
    response = client.post(
        "/notes/process-voice",
        files=_audio_file(),
        data={"recorded_at": "not-a-date"},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "recorded_at must be an ISO timestamp."


def test_process_voice_note_empty_or_noisy_transcript_returns_422(client, monkeypatch):
    import notes.service as voice_service

    async def fake_transcribe(*args, **kwargs):
        return "um okay let me think"

    async def fake_normalize(*args, **kwargs):
        return voice_service._NormalizationResult(
            blocks=[],
            discarded_text="um okay let me think",
        )

    monkeypatch.setattr(voice_service, "transcribe_audio", fake_transcribe)
    monkeypatch.setattr(voice_service, "normalize_transcript", fake_normalize)

    response = client.post("/notes/process-voice", files=_audio_file())

    assert response.status_code == 422
    assert response.json()["detail"] == "No useful journal content detected."


def test_process_voice_note_correction_handling(client, monkeypatch):
    import notes.service as voice_service

    async def fake_transcribe(*args, **kwargs):
        return "I had toast, actually not toast, a bagel."

    async def fake_normalize(transcript, **kwargs):
        assert "actually not toast" in transcript
        return voice_service._NormalizationResult(
            blocks=[
                VoiceNoteBlock(
                    kind="food",
                    text="Had a bagel.",
                    confidence=0.89,
                    needs_review=False,
                )
            ],
            discarded_text=None,
        )

    monkeypatch.setattr(voice_service, "transcribe_audio", fake_transcribe)
    monkeypatch.setattr(voice_service, "normalize_transcript", fake_normalize)

    response = client.post("/notes/process-voice", files=_audio_file())

    assert response.status_code == 200, response.text
    assert response.json()["blocks"] == [
        {
            "kind": "food",
            "text": "Had a bagel.",
            "confidence": 0.89,
            "needs_review": False,
        }
    ]


def test_process_voice_note_multi_category_transcript_splitting(client, monkeypatch):
    import notes.service as voice_service

    async def fake_transcribe(*args, **kwargs):
        return "Lunch was chicken rice, drank one liter water, ran 5k, and my knee hurts."

    async def fake_normalize(*args, **kwargs):
        return voice_service._NormalizationResult(
            blocks=[
                VoiceNoteBlock(kind="food", text="Lunch was chicken rice.", confidence=0.91, needs_review=False),
                VoiceNoteBlock(kind="water", text="Drank one liter of water.", confidence=0.9, needs_review=False),
                VoiceNoteBlock(kind="workout", text="Ran 5k.", confidence=0.92, needs_review=False),
                VoiceNoteBlock(kind="body", text="Knee hurts.", confidence=0.86, needs_review=False),
            ]
        )

    monkeypatch.setattr(voice_service, "transcribe_audio", fake_transcribe)
    monkeypatch.setattr(voice_service, "normalize_transcript", fake_normalize)

    response = client.post("/notes/process-voice", files=_audio_file())

    assert response.status_code == 200, response.text
    assert [block["kind"] for block in response.json()["blocks"]] == [
        "food",
        "water",
        "workout",
        "body",
    ]
