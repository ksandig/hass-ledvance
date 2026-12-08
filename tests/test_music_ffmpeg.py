"""FFmpeg transport contract and actual local WAV decode."""
from contextlib import aclosing
from pathlib import Path
import shutil
import struct
import wave

import pytest

from custom_components.hass_ledvance.music_ffmpeg import (
    SAMPLE_RATE,
    consume_pcm,
    pcm_blocks,
    pcm_command,
)


def test_command_is_local_and_fixed_format(tmp_path):
    source = tmp_path / "input with spaces.wav"
    argv = pcm_command(source)
    assert argv[0] == "ffmpeg"
    assert argv[argv.index("-i") + 1] == str(source)
    assert argv[argv.index("-protocol_whitelist") + 1] == "file,pipe"
    assert argv[-1] == "pipe:1"
    assert argv[argv.index("-ar") + 1] == "22050"
    assert argv[argv.index("-ac") + 1] == "1"
    with pytest.raises(ValueError):
        pcm_command(Path("relative.wav"))
    with pytest.raises(ValueError):
        pcm_command("https://example.invalid/radio")


@pytest.mark.asyncio
async def test_invalid_block_size(tmp_path):
    with pytest.raises(ValueError):
        async with aclosing(pcm_blocks(tmp_path / "test.wav", block_samples=0)) as blocks:
            await anext(blocks)


@pytest.mark.asyncio
async def test_missing_executable(tmp_path):
    with pytest.raises(FileNotFoundError):
        async with aclosing(pcm_blocks(tmp_path / "test.wav", executable=str(tmp_path / "missing"))) as blocks:
            await anext(blocks)


@pytest.mark.asyncio
async def test_real_ffmpeg_pcm_roundtrip(tmp_path):
    if shutil.which("ffmpeg") is None:
        pytest.skip("FFmpeg executable unavailable")
    source = tmp_path / "test.wav"
    samples = struct.pack("<5000h", *(i % 1024 - 512 for i in range(5000)))
    with wave.open(str(source), "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(SAMPLE_RATE)
        file.writeframes(samples)
    chunks = []

    async def consume(block):
        chunks.append(block)

    await consume_pcm(source, consume)
    assert [len(block) for block in chunks] == [4096, 4096, 1808]
    assert b"".join(chunks) == samples


@pytest.mark.asyncio
async def test_real_ffmpeg_bad_input(tmp_path):
    if shutil.which("ffmpeg") is None:
        pytest.skip("FFmpeg executable unavailable")
    source = tmp_path / "invalid.wav"
    source.write_bytes(b"not audio")
    with pytest.raises(RuntimeError, match="FFmpeg exited"):
        async with aclosing(pcm_blocks(source)) as blocks:
            await anext(blocks)
