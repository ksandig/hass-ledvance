"""Virtual session integration tests; no device operations."""
from time import monotonic

import pytest

from custom_components.hass_ledvance.music_effect_engine import Settings
from custom_components.hass_ledvance.music_effect_session import EffectSession
from custom_components.hass_ledvance.music_runtime import MusicRuntime
from custom_components.hass_ledvance.music_sessions import AudioFeature, Producer, SourceKey


def feature(i, now, audio=None):
    return AudioFeature(i, i * .05 if audio is None else audio, .1, .2, .03,
                        (.001, .002, .003, .004, .005, .006), now)


@pytest.mark.asyncio
async def test_shared_source_independent_effects():
    async def worker(*args):
        raise AssertionError("Direct does not use a worker")

    runtime = MusicRuntime(worker)
    source = SourceKey("owner", "station", "direct")
    try:
        producer = await runtime.attach("rgb", source)
        assert await runtime.attach("white", source) == producer
        runtime.configure_effect("rgb", Settings())
        runtime.configure_effect("white", Settings(output="white", cct_mode="fixed"))
        now = monotonic()
        for i in range(10):
            assert runtime.publish(producer, feature(i, now))
        rgb = runtime.tick_effect("rgb", now)
        white = runtime.tick_effect("white", now)
        assert rgb is not None and rgb.saturation == 1000
        assert white is not None and white.temperature == 500
        assert runtime.tick_effect("rgb", now) is None
        await runtime.detach("rgb")
        assert runtime.tick_effect("rgb", now + .3) is None
        assert runtime.counts == (1, 1, 0)
    finally:
        await runtime.close()


def test_gap_and_generation_continuity():
    settings = Settings(suppress=False)
    effect = EffectSession(settings)
    old = Producer(SourceKey("owner", "station", "direct"), "old")
    new = Producer(SourceKey("owner", "other", "direct"), "new")
    now = monotonic()
    for i in range(60):
        assert effect.accept(old, feature(i, now))
    anchor = effect.tick(old, now)
    assert anchor is not None
    assert effect.tick(old, now + 2) is None
    assert effect.tick(new, now + .3) is None
    fresh = monotonic()
    assert effect.accept(new, feature(0, fresh))
    result = effect.tick(new, max(fresh, now + .3))
    assert result is not None
    assert abs((result.hue - anchor.hue + 180) % 360 - 180) <= 4


def test_stale_features_and_duplicate_suppression():
    effect = EffectSession(Settings(output="white", cct_mode="fixed", minimum=200, maximum=200))
    producer = Producer(SourceKey("owner", "station", "direct"), "one")
    now = monotonic()
    assert not effect.accept(producer, feature(0, now - 2))
    assert effect.tick(producer, now) is None
    assert effect.accept(producer, feature(1, now))
    assert effect.tick(producer, now) is not None
    assert effect.accept(producer, feature(2, now))
    assert effect.tick(producer, now + .3) is None
