"""Cross-layer qualification of the music runtime; virtual output only."""
import asyncio
from time import monotonic

import pytest

from custom_components.hass_ledvance.music_effect_engine import Settings
from custom_components.hass_ledvance.music_runtime import MusicRuntime
from custom_components.hass_ledvance.music_sessions import AudioFeature, SourceKey


def feature(i, *, received=None, rms=.1):
    return AudioFeature(i, i * .05, rms, .2, .03, (.001,) * 6,
                        monotonic() if received is None else received)


@pytest.mark.asyncio
async def test_direct_reconnect_fences_old_producer_and_preserves_output():
    async def worker(*args):
        raise AssertionError("Unexpected decoder")

    runtime = MusicRuntime(worker)
    try:
        source = SourceKey("owner", "station", "direct")
        old = await runtime.attach("a", source)
        await runtime.attach("b", source)
        runtime.configure_effect("a", Settings())
        runtime.configure_effect("b", Settings(output="white", cct_mode="fixed"))
        for i in range(60):
            assert runtime.publish(old, feature(i))
        first = runtime.tick_all()
        assert set(first) == {"a", "b"}
        new = await runtime.renew_direct(old)
        assert new != old
        assert runtime.tick_all() == {}
        assert not runtime.publish(old, feature(61))
        assert runtime.publish(new, feature(0))
        assert runtime.counts == (1, 2, 0)
        # Reconnect keeps the original virtual anchors and output interval.
        assert runtime.tick_all() == {}
        await runtime.detach("a")
        assert runtime.counts == (1, 1, 0)
    finally:
        await runtime.close()
    assert not runtime.publish(new, feature(1))
    assert runtime.tick_all() == {}


@pytest.mark.asyncio
async def test_hybrid_features_reach_effects_and_stop_fences_output():
    ready = asyncio.Event()
    release = asyncio.Event()
    cleaned = asyncio.Event()

    async def worker(producer, publish):
        try:
            await release.wait()
            for i in range(10):
                assert publish(producer, feature(i))
            ready.set()
            await asyncio.Future()
        finally:
            cleaned.set()

    runtime = MusicRuntime(worker)
    try:
        source = SourceKey("owner", "station", "hybrid")
        producer = await runtime.attach("a", source)
        await runtime.attach("b", source)
        runtime.configure_effect("a", Settings())
        runtime.configure_effect("b", Settings(output="white"))
        assert not runtime.publish(producer, feature(0))
        release.set()
        await asyncio.wait_for(ready.wait(), 2)
        assert set(runtime.tick_all()) == {"a", "b"}
        await runtime.detach("a")
        assert not cleaned.is_set()
        await runtime.close()
        assert cleaned.is_set()
        assert runtime.counts == (0, 0, 0)
        assert runtime.tick_all() == {}
    finally:
        await runtime.close()


@pytest.mark.asyncio
async def test_invalid_numeric_feature_does_not_break_runtime():
    async def worker(*args):
        raise AssertionError("Unexpected decoder")

    runtime = MusicRuntime(worker)
    try:
        producer = await runtime.attach("a", SourceKey("owner", "station", "direct"))
        runtime.configure_effect("a", Settings())
        assert not runtime.publish(producer, feature(0, rms=10**1000))
        assert runtime.publish(producer, feature(0))
        assert runtime.tick_all()["a"].encode()
    finally:
        await runtime.close()
