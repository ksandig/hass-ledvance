"""Real pipe decoding tests without internet or physical devices."""
import asyncio
from contextlib import aclosing
import io
import shutil
import struct
import wave

import pytest

from custom_components.hass_ledvance.music_stream_decoder import stream_pcm_blocks, stream_pcm_command


def test_pipe_only_command():
    argv = stream_pcm_command()
    assert argv[argv.index("-protocol_whitelist") + 1] == "pipe"
    assert argv[argv.index("-i") + 1] == "pipe:0"
    assert set(argv[argv.index("-format_whitelist") + 1].split(",")) == {
        "mp3", "aac", "ogg", "flac", "wav"
    }
    assert argv[-1] == "pipe:1"


@pytest.mark.asyncio
async def test_real_pipe_wav_roundtrip():
    if shutil.which("ffmpeg") is None:
        pytest.skip("FFmpeg executable unavailable")
    samples = struct.pack("<5000h", *(i % 1024 - 512 for i in range(5000)))
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(22050)
        file.writeframes(samples)
    data = buffer.getvalue()

    async def source():
        for offset in range(0, len(data), 777):
            yield data[offset:offset + 777]

    chunks = [block async for block in stream_pcm_blocks(source())]
    assert [len(block) for block in chunks] == [4096, 4096, 1808]
    assert b"".join(chunks) == samples


@pytest.mark.asyncio
async def test_pipe_source_failure_propagates():
    if shutil.which("ffmpeg") is None:
        pytest.skip("FFmpeg executable unavailable")
    closed = asyncio.Event()

    async def source():
        try:
            yield b"bad"
            raise OSError("source disconnected")
        finally:
            closed.set()

    with pytest.raises(OSError, match="source disconnected"):
        async with aclosing(stream_pcm_blocks(source())) as blocks:
            await anext(blocks)
    assert closed.is_set()


@pytest.mark.asyncio
async def test_pipe_cancel_closes_input():
    if shutil.which("ffmpeg") is None:
        pytest.skip("FFmpeg executable unavailable")
    started, closed = asyncio.Event(), asyncio.Event()

    async def source():
        try:
            started.set()
            await asyncio.Future()
            yield b""
        finally:
            closed.set()

    async def run():
        async with aclosing(stream_pcm_blocks(source())) as blocks:
            await anext(blocks)

    task = asyncio.create_task(run())
    await asyncio.wait_for(started.wait(), 5)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(task, 10)
    assert closed.is_set()


@pytest.mark.asyncio
async def test_pipe_rejects_oversize_input():
    if shutil.which("ffmpeg") is None:
        pytest.skip("FFmpeg executable unavailable")

    async def source():
        yield b"x" * 16385

    with pytest.raises(ValueError, match="input block"):
        async with aclosing(stream_pcm_blocks(source())) as blocks:
            await anext(blocks)
