"""Automatic virtual output scheduling regressions."""
import asyncio
from time import monotonic

import pytest

from custom_components.hass_ledvance.music_effect_engine import Settings
from custom_components.hass_ledvance.music_runtime import MusicRuntime
from custom_components.hass_ledvance.music_scheduler import OutputScheduler
from custom_components.hass_ledvance.music_sessions import AudioFeature, SourceKey


def test_overrun_skips_expired_deadlines():
    deadline, skipped = OutputScheduler.advance(1.0, 1.26, .05)
    assert deadline == pytest.approx(1.30)
    assert skipped == 5


@pytest.mark.asyncio
async def test_scheduler_stops_and_cannot_restart():
    delivered = asyncio.Event()
    calls = []

    def poll():
        calls.append(monotonic())
        return {"virtual": None}

    scheduler = OutputScheduler(poll, lambda frames: delivered.set())
    try:
        scheduler.start()
        scheduler.start()
        await asyncio.wait_for(delivered.wait(), 2)
    finally:
        await scheduler.close()
    count = len(calls)
    await asyncio.sleep(.1)
    assert len(calls) == count
    with pytest.raises(RuntimeError):
        scheduler.start()


@pytest.mark.asyncio
async def test_runtime_automatic_output_freshness_and_shutdown():
    async def worker(*args):
        raise AssertionError("Unexpected decoder")

    runtime = MusicRuntime(worker)
    delivered = asyncio.Event()
    frames = []

    def sink(batch):
        frames.append((monotonic(), batch))
        delivered.set()

    try:
        producer = await runtime.attach("a", SourceKey("owner", "station", "direct"))
        runtime.configure_effect("a", Settings(interval_ms=100, suppress=False))
        received = monotonic()
        assert runtime.publish(producer, AudioFeature(
            0, .05, .1, .2, .03, (.001,) * 6, received
        ))
        runtime.start_virtual_output(sink)
        await asyncio.wait_for(delivered.wait(), 2)
        await asyncio.sleep(.65)
        assert frames
        assert all(t - received <= .51 for t, _ in frames)
        assert all(b[0] - a[0] >= .099 for a, b in zip(frames, frames[1:]))
        count = len(frames)
        await asyncio.sleep(.1)
        assert len(frames) == count
    finally:
        await runtime.close()
    await asyncio.sleep(.1)
    assert runtime.counts == (0, 0, 0)


@pytest.mark.asyncio
async def test_virtual_sink_failure_stops_scheduler():
    failed = asyncio.Event()
    calls = []

    def sink(batch):
        calls.append(batch)
        failed.set()
        raise RuntimeError("virtual sink failure")

    scheduler = OutputScheduler(lambda: {"virtual": None}, sink)
    try:
        scheduler.start()
        await asyncio.wait_for(failed.wait(), 2)
        await asyncio.sleep(.1)
        assert len(calls) == 1
        with pytest.raises(RuntimeError, match="virtual sink failure"):
            scheduler.start()
    finally:
        await scheduler.close()
