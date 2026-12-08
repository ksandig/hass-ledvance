"""Paced local analysis worker and capacity regression."""
import asyncio
from pathlib import Path

import pytest

from custom_components.hass_ledvance.music_runtime import MusicRuntime
from custom_components.hass_ledvance.music_sessions import Producer, SourceKey
from custom_components.hass_ledvance.music_worker import LocalAnalysisWorker


@pytest.mark.asyncio
async def test_retry_resets_analysis_but_preserves_order():
    pytest.importorskip("numpy")
    calls = 0
    frames = []

    async def blocks(path):
        nonlocal calls
        calls += 1
        yield bytes(4096)
        if calls == 1:
            raise OSError("simulated failure")

    worker = LocalAnalysisWorker(lambda _: Path("/trusted.wav"), delays=(0,), blocks=blocks)
    producer = Producer(SourceKey("owner", "file", "hybrid"), "generation")
    await worker(producer, lambda p, f: frames.append(f) or True)
    assert calls == 2
    assert [f.sequence for f in frames] == [1, 2]
    assert frames[1].audio_time - frames[0].audio_time > .5


@pytest.mark.asyncio
async def test_retry_exhaustion():
    pytest.importorskip("numpy")
    calls = 0

    async def blocks(path):
        nonlocal calls
        calls += 1
        if calls:
            raise OSError("simulated failure")
        yield b""

    worker = LocalAnalysisWorker(lambda _: Path("/trusted.wav"), delays=(0, 0), blocks=blocks)
    with pytest.raises(OSError):
        await worker(Producer(SourceKey("owner", "file", "hybrid"), "generation"), lambda p, f: True)
    assert calls == 3


@pytest.mark.asyncio
async def test_retired_producer_closes_pcm_generator():
    pytest.importorskip("numpy")
    closed = asyncio.Event()

    async def blocks(path):
        try:
            yield bytes(4096)
            await asyncio.Future()
        finally:
            closed.set()

    worker = LocalAnalysisWorker(lambda _: Path("/trusted.wav"), blocks=blocks)
    await worker(Producer(SourceKey("owner", "file", "hybrid"), "generation"), lambda p, f: False)
    assert closed.is_set()


@pytest.mark.asyncio
async def test_capacity_rejects_without_mutating_subscriptions():
    async def worker(*args):
        raise AssertionError("Unexpected decoder")

    runtime = MusicRuntime(worker, max_sources=1, max_lights=2)
    try:
        source = SourceKey("owner", "one", "direct")
        await runtime.attach("a", source)
        await runtime.attach("b", source)
        with pytest.raises(RuntimeError, match="capacity"):
            await runtime.attach("c", source)
        with pytest.raises(RuntimeError, match="capacity"):
            await runtime.attach("a", SourceKey("owner", "two", "direct"))
        assert runtime.counts == (1, 2, 0)
    finally:
        await runtime.close()
