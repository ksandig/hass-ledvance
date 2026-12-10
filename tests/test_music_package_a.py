"""Package A: delivery budget and failed admission cleanup."""
import asyncio
from time import monotonic

import pytest

from custom_components.hass_ledvance.music_runtime import MusicRuntime
from custom_components.hass_ledvance.music_quota import MusicQuota
from custom_components.hass_ledvance.music_sessions import SourceKey, AudioFeature
from custom_components.hass_ledvance.music_effect_engine import Settings
from custom_components.hass_ledvance.music_codec import MusicFrame


@pytest.mark.asyncio
@pytest.mark.parametrize("output", ["rgb", "white"])
async def test_attempt_retains_fractional_credit(output):
    async def worker(*args):
        raise AssertionError("Unexpected decoder")
    runtime = MusicRuntime(worker)
    try:
        producer = await runtime.attach("a", SourceKey("owner", "station", "direct"))
        runtime.configure_effect("a", Settings(output=output))
        now = monotonic()
        runtime.publish(producer, AudioFeature(0, .05, .1, .2, .03, (.001,)*6, now))
        candidate = runtime.output_candidate("a", now)
        effect = candidate[0]
        # Explicit proposal with remaining fractional movement budget.
        proposal = (effect, producer, candidate[2], .37, effect.epoch)
        runtime.commit_attempt("a", proposal, now)
        assert effect.policy.credit == .37
        assert effect.policy.last == candidate[2]
    finally:
        await runtime.close()


@pytest.mark.asyncio
async def test_worker_admission_failure_does_not_leak_subscription():
    quota = MusicQuota(workers=1)
    occupied = object()
    quota.start_worker(occupied)
    async def worker(*args):
        raise AssertionError("Unexpected decoder")
    runtime = MusicRuntime(worker, quota=quota)
    try:
        with pytest.raises(RuntimeError, match="decoder"):
            await runtime.attach("a", SourceKey("owner", "station", "hybrid"))
        assert runtime.counts == (0, 0, 0)
        assert quota.counts == (0, 0, 1)
    finally:
        quota.finish_worker(occupied)
        await runtime.close()
    assert quota.counts == (0, 0, 0)
