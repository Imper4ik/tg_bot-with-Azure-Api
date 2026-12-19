"""Konwersja krótkiego nagrania w pamięci, bez wspólnych plików na dysku."""

import asyncio
import io
import wave

MAX_SECONDS = 60
MAX_BYTES = 8 * 1024 * 1024
RATE = 16000


class InvalidAudio(ValueError):
    pass


async def to_wav(data: bytes) -> bytes:
    if not data or len(data) > MAX_BYTES:
        raise InvalidAudio
    proc = await asyncio.create_subprocess_exec(
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-protocol_whitelist",
        "pipe",
        "-format_whitelist",
        "ogg,mp3,wav,flac,mov,matroska,webm,aac",
        "-i",
        "pipe:0",
        "-vn",
        "-ac",
        "1",
        "-ar",
        str(RATE),
        "-t",
        str(MAX_SECONDS + 1),
        "-f",
        "s16le",
        "pipe:1",
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        pcm, _ = await asyncio.wait_for(proc.communicate(data), timeout=15)
    finally:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()
    if proc.returncode or not pcm or len(pcm) > MAX_SECONDS * RATE * 2:
        raise InvalidAudio
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setparams((1, 2, RATE, 0, "NONE", "NONE"))
        wav.writeframes(pcm)
    return buf.getvalue()
