"""FFmpeg PCM transport for internally authorized sources.

No public URL resolver is provided. Network inputs remain disabled until
the stream authorization layer can enforce destination and redirect policy.
"""
from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import aclosing
from pathlib import Path

from .music_decoder import decoder_process, read_pcm

SAMPLE_RATE = 22050
SAMPLE_BYTES = 2
WINDOW_SAMPLES = 2048


def pcm_command(source: Path, *, executable: str = "ffmpeg") -> tuple[str, ...]:
    """Build argv for a trusted local audio file, without shell expansion."""
    if not isinstance(source, Path) or not source.is_absolute():
        raise ValueError("Expected an absolute local path")
    return (
        executable, "-nostdin", "-hide_banner", "-loglevel", "error",
        "-protocol_whitelist", "file,pipe", "-i", str(source),
        "-map", "0:a:0", "-vn", "-sn", "-dn", "-ac", "1",
        "-ar", str(SAMPLE_RATE), "-c:a", "pcm_s16le", "-f", "s16le", "pipe:1",
    )


async def pcm_blocks(
    source: Path, *, executable: str = "ffmpeg", timeout: float = 10.0,
    block_samples: int = WINDOW_SAMPLES,
) -> AsyncIterator[bytes]:
    """Yield complete mono PCM blocks; reject corrupt or failed decoding."""
    if type(block_samples) is not int or not 1 <= block_samples <= SAMPLE_RATE:
        raise ValueError("Invalid PCM block size")
    argv = pcm_command(source, executable=executable)
    async with decoder_process(argv) as process:
        while True:
            try:
                block = await read_pcm(process, block_samples * SAMPLE_BYTES, timeout=timeout)
            except asyncio.IncompleteReadError as exc:
                result = await asyncio.wait_for(process.wait(), timeout)
                if result != 0:
                    raise RuntimeError(f"FFmpeg exited with status {result}") from exc
                if len(exc.partial) % SAMPLE_BYTES:
                    raise RuntimeError("Misaligned PCM tail") from exc
                if exc.partial:
                    yield exc.partial
                return
            yield block


async def consume_pcm(source: Path, consume, *, executable: str = "ffmpeg") -> None:
    """Consume blocks with backpressure and deterministic generator cleanup."""
    async with aclosing(pcm_blocks(source, executable=executable)) as blocks:
        async for block in blocks:
            await consume(block)
