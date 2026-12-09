"""Offline live analysis worker qualification."""
import asyncio
import struct
from time import monotonic

import pytest

from custom_components.hass_ledvance.music_live_worker import LiveAnalysisWorker
from custom_components.hass_ledvance.music_runtime import MusicRuntime
from custom_components.hass_ledvance.music_sessions import Producer, SourceKey

URL = "https://radio.example.org/live"
SOURCE = SourceKey("owner", "station", "hybrid")
PCM = struct.pack("<4096h", *([1000] * 4096))


@pytest.mark.asyncio
async def test_live_reconnect_preserves_order_and_closes_old_decoder():
    events, features = [], []

    async def blocks(url):
        assert url == URL
        events.append("open")
        try:
            yield PCM
        finally:
            events.append("close")

    worker = LiveAnalysisWorker(lambda _: URL, blocks=blocks, delays=(0,))
    with pytest.raises(OSError, match="ended"):
        await worker(Producer(SOURCE, "generation"), lambda _, f: features.append(f) or True)
    assert events == ["open", "close", "open", "close"]
    assert len(features) == 4
    assert [f.sequence for f in features] == [1, 2, 3, 4]
    assert features[2].audio_time - features[1].audio_time > 1
    assert all(b.received - a.received >= .045 for a, b in ((features[0], features[1]), (features[2], features[3])))


@pytest.mark.asyncio
async def test_live_policy_failure_not_retried():
    calls = []

    async def blocks(url):
        calls.append(url)
        raise ValueError("Stream policy rejected")
        yield b""

    worker = LiveAnalysisWorker(lambda _: URL, blocks=blocks, delays=(0, 0))
    with pytest.raises(ValueError, match="policy"):
        await worker(Producer(SOURCE, "generation"), lambda *_: True)
    assert calls == [URL]


@pytest.mark.asyncio
async def test_runtime_shares_live_worker_and_cancels_last_subscription():
    started, closed = asyncio.Event(), asyncio.Event()

    async def blocks(url):
        try:
            yield PCM
            started.set()
            await asyncio.Future()
        finally:
            closed.set()

    runtime = MusicRuntime(LiveAnalysisWorker(lambda _: URL, blocks=blocks, delays=()))
    try:
        producer = await runtime.attach("a", SOURCE)
        assert await runtime.attach("b", SOURCE) == producer
        await asyncio.wait_for(started.wait(), 2)
        assert runtime.counts == (1, 2, 1)
        assert runtime.latest("a") is not None
        await runtime.detach("a")
        assert not closed.is_set()
        await runtime.detach("b")
        assert closed.is_set()
        assert runtime.counts == (0, 0, 0)
    finally:
        await runtime.close()


@pytest.mark.asyncio
async def test_late_windows_dropped_instead_of_burst():
    now = monotonic()
    features = []

    def clock():
        return now

    async def sleep(delay):
        nonlocal now
        now += delay

    async def blocks(url):
        nonlocal now
        yield PCM
        now += .8
        yield PCM

    worker = LiveAnalysisWorker(lambda _: URL, blocks=blocks, delays=(), clock=clock, sleep=sleep)
    with pytest.raises(OSError):
        await worker(Producer(SOURCE, "generation"), lambda _, f: features.append(f) or True)
    assert len(features) == 2
    assert features[1].received - features[0].received >= .049 - 1e-8
