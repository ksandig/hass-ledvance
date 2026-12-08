"""Domain admission across independent runtime instances."""
import asyncio

import pytest

from custom_components.hass_ledvance.music_quota import MusicQuota
from custom_components.hass_ledvance.music_runtime import MusicRuntime
from custom_components.hass_ledvance.music_sessions import SourceKey


@pytest.mark.asyncio
async def test_global_subscription_limit_and_release():
    async def worker(*args):
        raise AssertionError("Unexpected decoder")

    quota = MusicQuota(sources=2, lights=2, workers=1)
    a, b = MusicRuntime(worker, quota=quota), MusicRuntime(worker, quota=quota)
    source = SourceKey("owner", "one", "direct")
    try:
        await a.attach("a", source)
        await b.attach("b", source)
        with pytest.raises(RuntimeError, match="Domain"):
            await b.attach("c", source)
        assert quota.counts == (2, 2, 0)
        assert b.counts == (1, 1, 0)
        await a.close()
        await b.attach("c", source)
        assert quota.counts == (1, 2, 0)
    finally:
        await a.close()
        await b.close()
    assert quota.counts == (0, 0, 0)


@pytest.mark.asyncio
async def test_shared_source_and_global_decoder_admission():
    started = asyncio.Event()

    async def worker(*args):
        started.set()
        await asyncio.Future()

    quota = MusicQuota(sources=8, lights=32, workers=1)
    a, b = MusicRuntime(worker, quota=quota), MusicRuntime(worker, quota=quota)
    source = SourceKey("owner", "one", "hybrid")
    try:
        await a.attach("a", source)
        await a.attach("b", source)
        await asyncio.wait_for(started.wait(), 2)
        assert quota.counts == (1, 2, 1)
        with pytest.raises(RuntimeError, match="Domain"):
            await b.attach("c", source)
        assert b.counts == (0, 0, 0)
        await a.detach("a")
        assert quota.counts == (1, 1, 1)
        await a.detach("b")
        await b.attach("c", source)
        assert quota.counts == (1, 1, 1)
    finally:
        await a.close()
        await b.close()
    assert quota.counts == (0, 0, 0)


def test_retiring_worker_slot_not_reused_early():
    quota = MusicQuota(workers=1)
    old, new = object(), object()
    quota.start_worker(old)
    with pytest.raises(RuntimeError, match="decoder"):
        quota.start_worker(new)
    quota.finish_worker(old)
    quota.start_worker(new)
    quota.finish_worker(new)
    assert quota.counts == (0, 0, 0)
