"""Real local subprocess tests; no network or hardware required."""
import asyncio
import sys

import pytest

from custom_components.hass_ledvance.music_decoder import decoder_process, read_pcm


@pytest.mark.asyncio
async def test_exact_pcm_and_eof():
    async with decoder_process(
        [sys.executable, "-c", "import sys; sys.stdout.buffer.write(b'abcd')"]
    ) as process:
        assert await read_pcm(process, 4) == b"abcd"
        with pytest.raises(asyncio.IncompleteReadError):
            await read_pcm(process, 1)
    assert process.returncode is not None


@pytest.mark.asyncio
async def test_timeout_and_cleanup():
    async with decoder_process(
        [sys.executable, "-c", "import time; time.sleep(60)"], grace=1
    ) as process:
        with pytest.raises(TimeoutError):
            await read_pcm(process, 2, timeout=0.05)
    assert process.returncode is not None


@pytest.mark.asyncio
async def test_cancel_running_decoder():
    ready = asyncio.Event()
    processes = []

    async def worker():
        async with decoder_process(
            [sys.executable, "-c", "import time; time.sleep(60)"], grace=1
        ) as process:
            processes.append(process)
            ready.set()
            await read_pcm(process, 2)

    task = asyncio.create_task(worker())
    await asyncio.wait_for(ready.wait(), 5)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(task, 5)
    assert processes[0].returncode is not None


@pytest.mark.asyncio
async def test_spawn_failure():
    with pytest.raises(FileNotFoundError):
        async with decoder_process(["/nonexistent-ledvance-decoder"]):
            pytest.fail("Unexpected process")
