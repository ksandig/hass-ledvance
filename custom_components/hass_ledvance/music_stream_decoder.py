"""Pipe-only FFmpeg audio decoding; no network or file protocol."""
from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import aclosing
from math import isfinite

from .music_decoder import decoder_process, read_pcm, _complete
from .music_ffmpeg import SAMPLE_RATE, WINDOW_SAMPLES, SAMPLE_BYTES

# Exclude playlist and container formats that can refer to external resources.
_FORMATS = frozenset({"mp3", "aac", "ogg", "flac", "wav"})


def stream_pcm_command(*, executable: str = "ffmpeg") -> tuple[str, ...]:
    return (
        executable, "-nostdin", "-hide_banner", "-loglevel", "error",
        "-protocol_whitelist", "pipe", "-format_whitelist", ",".join(sorted(_FORMATS)),
        "-probesize", "32768", "-analyzeduration", "2000000",
        "-i", "pipe:0", "-map", "0:a:0", "-vn", "-sn", "-dn",
        "-ac", "1", "-ar", str(SAMPLE_RATE), "-c:a", "pcm_s16le",
        "-f", "s16le", "pipe:1",
    )


async def stream_pcm_blocks(
    source: AsyncIterator[bytes], *, executable: str = "ffmpeg",
    timeout: float = 10.0, block_samples: int = WINDOW_SAMPLES,
) -> AsyncIterator[bytes]:
    """Own the input iterator and decoder, with backpressure in both directions."""
    if type(block_samples) is not int or not 1 <= block_samples <= SAMPLE_RATE:
        raise ValueError("Invalid PCM block size")
    if not isfinite(timeout) or timeout <= 0:
        raise ValueError("Invalid stream timeout")

    async with aclosing(source):
        async with decoder_process(stream_pcm_command(executable=executable), pipe_input=True) as process:
            writer = process.stdin
            assert writer is not None

            async def feed():
                try:
                    async for chunk in source:
                        if not isinstance(chunk, bytes) or len(chunk) > 16384:
                            raise ValueError("Invalid audio input block")
                        if chunk:
                            writer.write(chunk)
                            await asyncio.wait_for(writer.drain(), timeout)
                finally:
                    writer.close()

            feeder = asyncio.create_task(feed())
            reader = None

            async def cleanup():
                if reader is not None and not reader.done():
                    reader.cancel()
                if not feeder.done():
                    feeder.cancel()
                await asyncio.gather(feeder, *([reader] if reader is not None else []),
                                     return_exceptions=True)
                writer.close()

            try:
                while True:
                    reader = asyncio.create_task(read_pcm(
                        process, block_samples * SAMPLE_BYTES, timeout=timeout
                    ))
                    if not feeder.done():
                        await asyncio.wait((reader, feeder), return_when=asyncio.FIRST_COMPLETED)
                    if feeder.done():
                        feeder.result()
                    try:
                        block = await reader
                    except asyncio.IncompleteReadError as exc:
                        # EOF before input completion is a decoder failure, not a
                        # reason to wait indefinitely for an endless HTTP source.
                        if not feeder.done():
                            raise RuntimeError("Decoder ended before input") from exc
                        result = await asyncio.wait_for(process.wait(), timeout)
                        if result != 0:
                            raise RuntimeError(f"FFmpeg exited with status {result}") from exc
                        if len(exc.partial) % SAMPLE_BYTES:
                            raise RuntimeError("Misaligned PCM tail") from exc
                        if exc.partial:
                            yield exc.partial
                        return
                    yield block
            finally:
                await _complete(asyncio.create_task(cleanup()))
