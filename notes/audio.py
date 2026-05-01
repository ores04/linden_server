import struct
import wave
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path


MAX_AUDIO_BYTES = 25 * 1024 * 1024
MAX_DURATION_SECONDS = 60

SUPPORTED_EXTENSIONS = {"m4a", "wav", "mp3", "caf"}
SUPPORTED_CONTENT_TYPES = {
    "audio/m4a": "m4a",
    "audio/mp4": "m4a",
    "audio/x-m4a": "m4a",
    "audio/wav": "wav",
    "audio/wave": "wav",
    "audio/x-wav": "wav",
    "audio/mpeg": "mp3",
    "audio/mp3": "mp3",
    "audio/x-caf": "caf",
    "audio/caf": "caf",
}


@dataclass(frozen=True)
class AudioMetadata:
    extension: str
    duration_seconds: float


class AudioValidationError(ValueError):
    def __init__(self, detail: str, status_code: int = 400):
        super().__init__(detail)
        self.detail = detail
        self.status_code = status_code


def detect_audio_extension(filename: str | None, content_type: str | None) -> str:
    suffix = Path(filename or "").suffix.lower().lstrip(".")
    if suffix in SUPPORTED_EXTENSIONS:
        return suffix

    media_type = (content_type or "").split(";")[0].strip().lower()
    if media_type in SUPPORTED_CONTENT_TYPES:
        return SUPPORTED_CONTENT_TYPES[media_type]

    raise AudioValidationError(
        "Unsupported audio type. Supported formats are m4a, wav, mp3, and caf when duration metadata is available."
    )


def get_audio_metadata(data: bytes, extension: str) -> AudioMetadata:
    try:
        if extension == "wav":
            duration = _wav_duration(data)
        elif extension == "m4a":
            duration = _mp4_duration(data)
        elif extension == "mp3":
            duration = _mp3_duration(data)
        elif extension == "caf":
            duration = _caf_duration(data)
        else:
            raise AudioValidationError("Unsupported audio type.")
    except AudioValidationError:
        raise
    except Exception as exc:
        raise AudioValidationError("Could not read audio duration metadata.") from exc

    if duration <= 0:
        raise AudioValidationError("Could not read audio duration metadata.")

    return AudioMetadata(extension=extension, duration_seconds=duration)


def _wav_duration(data: bytes) -> float:
    with wave.open(BytesIO(data), "rb") as wav:
        frame_rate = wav.getframerate()
        if frame_rate <= 0:
            raise AudioValidationError("Could not read WAV duration metadata.")
        return wav.getnframes() / frame_rate


def _mp4_duration(data: bytes) -> float:
    duration = _find_mvhd_duration(data, 0, len(data))
    if duration is None:
        raise AudioValidationError("Could not read M4A duration metadata.")
    return duration


def _find_mvhd_duration(data: bytes, start: int, end: int, depth: int = 0) -> float | None:
    offset = start
    while offset + 8 <= end:
        size = int.from_bytes(data[offset:offset + 4], "big")
        atom_type = data[offset + 4:offset + 8]
        header_size = 8

        if size == 1:
            if offset + 16 > end:
                return None
            size = int.from_bytes(data[offset + 8:offset + 16], "big")
            header_size = 16
        elif size == 0:
            size = end - offset

        if size < header_size or offset + size > end:
            return None

        payload_start = offset + header_size
        payload_end = offset + size

        if atom_type == b"mvhd":
            return _parse_mvhd(data[payload_start:payload_end])

        if atom_type in {b"moov", b"trak", b"mdia"} and depth < 4:
            nested = _find_mvhd_duration(data, payload_start, payload_end, depth + 1)
            if nested is not None:
                return nested

        offset += size

    return None


def _parse_mvhd(payload: bytes) -> float | None:
    if len(payload) < 20:
        return None

    version = payload[0]
    if version == 0:
        if len(payload) < 20:
            return None
        timescale = int.from_bytes(payload[12:16], "big")
        duration = int.from_bytes(payload[16:20], "big")
    elif version == 1:
        if len(payload) < 32:
            return None
        timescale = int.from_bytes(payload[20:24], "big")
        duration = int.from_bytes(payload[24:32], "big")
    else:
        return None

    if timescale <= 0:
        return None
    return duration / timescale


def _mp3_duration(data: bytes) -> float:
    duration = _mp3_id3_duration(data)
    if duration is not None:
        return duration

    parsed_duration = 0.0
    offset = _skip_id3v2(data)
    while offset + 4 <= len(data):
        if data[offset] != 0xFF or (data[offset + 1] & 0xE0) != 0xE0:
            offset += 1
            continue

        frame = _parse_mp3_frame(data[offset:offset + 4])
        if frame is None:
            offset += 1
            continue

        frame_length, frame_duration = frame
        if frame_length <= 0 or offset + frame_length > len(data):
            break
        parsed_duration += frame_duration
        offset += frame_length

    if parsed_duration <= 0:
        raise AudioValidationError("Could not read MP3 duration metadata.")
    return parsed_duration


def _mp3_id3_duration(data: bytes) -> float | None:
    if not data.startswith(b"ID3") or len(data) < 10:
        return None

    tag_size = _synchsafe_to_int(data[6:10])
    offset = 10
    tag_end = min(len(data), offset + tag_size)
    while offset + 10 <= tag_end:
        frame_id = data[offset:offset + 4]
        frame_size = int.from_bytes(data[offset + 4:offset + 8], "big")
        frame_payload_start = offset + 10
        frame_payload_end = frame_payload_start + frame_size
        if frame_size <= 0 or frame_payload_end > tag_end:
            break
        if frame_id == b"TLEN":
            payload = data[frame_payload_start:frame_payload_end]
            if not payload:
                return None
            try:
                value = payload[1:].decode("latin-1").strip("\x00 ")
                return int(value) / 1000
            except ValueError:
                return None
        offset = frame_payload_end

    return None


def _skip_id3v2(data: bytes) -> int:
    if data.startswith(b"ID3") and len(data) >= 10:
        return min(len(data), 10 + _synchsafe_to_int(data[6:10]))
    return 0


def _synchsafe_to_int(raw: bytes) -> int:
    total = 0
    for byte in raw:
        total = (total << 7) | (byte & 0x7F)
    return total


def _parse_mp3_frame(header: bytes) -> tuple[int, float] | None:
    if len(header) < 4:
        return None

    version_bits = (header[1] >> 3) & 0x03
    layer_bits = (header[1] >> 1) & 0x03
    bitrate_index = (header[2] >> 4) & 0x0F
    sample_rate_index = (header[2] >> 2) & 0x03
    padding = (header[2] >> 1) & 0x01

    if version_bits == 1 or layer_bits == 0 or bitrate_index in {0, 15} or sample_rate_index == 3:
        return None

    version = {0: "2.5", 2: "2", 3: "1"}[version_bits]
    layer = {1: 3, 2: 2, 3: 1}[layer_bits]

    bitrates = {
        ("1", 1): [0, 32, 64, 96, 128, 160, 192, 224, 256, 288, 320, 352, 384, 416, 448],
        ("1", 2): [0, 32, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 384],
        ("1", 3): [0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320],
        ("2", 1): [0, 32, 48, 56, 64, 80, 96, 112, 128, 144, 160, 176, 192, 224, 256],
        ("2", 2): [0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160],
        ("2", 3): [0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160],
    }
    version_group = "1" if version == "1" else "2"
    bitrate_kbps = bitrates[(version_group, layer)][bitrate_index]

    sample_rates = {
        "1": [44100, 48000, 32000],
        "2": [22050, 24000, 16000],
        "2.5": [11025, 12000, 8000],
    }
    sample_rate = sample_rates[version][sample_rate_index]

    if layer == 1:
        frame_length = int(((12 * bitrate_kbps * 1000 / sample_rate) + padding) * 4)
        samples_per_frame = 384
    elif layer == 3 and version != "1":
        frame_length = int((72 * bitrate_kbps * 1000 / sample_rate) + padding)
        samples_per_frame = 576
    else:
        frame_length = int((144 * bitrate_kbps * 1000 / sample_rate) + padding)
        samples_per_frame = 1152

    return frame_length, samples_per_frame / sample_rate


def _caf_duration(data: bytes) -> float:
    if len(data) < 12 or data[:4] != b"caff":
        raise AudioValidationError("Could not read CAF duration metadata.")

    sample_rate: float | None = None
    frames: int | None = None
    bytes_per_frame: int | None = None
    data_size: int | None = None
    offset = 12

    while offset + 12 <= len(data):
        chunk_type = data[offset:offset + 4]
        chunk_size = int.from_bytes(data[offset + 4:offset + 12], "big", signed=True)
        offset += 12
        if chunk_size < 0:
            chunk_end = len(data)
        else:
            chunk_end = min(len(data), offset + chunk_size)

        chunk = data[offset:chunk_end]
        if chunk_type == b"desc" and len(chunk) >= 32:
            sample_rate = struct.unpack(">d", chunk[:8])[0]
            bytes_per_frame = int.from_bytes(chunk[24:28], "big")
        elif chunk_type == b"pakt" and len(chunk) >= 16:
            frames = int.from_bytes(chunk[8:16], "big")
        elif chunk_type == b"data" and len(chunk) >= 4:
            data_size = max(0, len(chunk) - 4)

        offset = chunk_end

    if sample_rate is None or sample_rate <= 0:
        raise AudioValidationError("Could not read CAF duration metadata.")

    if frames is None and data_size is not None and bytes_per_frame:
        frames = data_size // bytes_per_frame

    if frames is None:
        raise AudioValidationError("Could not read CAF duration metadata.")

    return frames / sample_rate

