"""HA music lifecycle ownership and cleanup."""
import asyncio

import pytest
from homeassistant.const import EVENT_HOMEASSISTANT_STOP

from custom_components.hass_ledvance.const import DOMAIN
from custom_components.hass_ledvance.music_lifecycle import (
    MUSIC_DATA,
    MusicLifecycle,
    async_music_entry_setup,
    async_music_entry_unload,
)
from custom_components.hass_ledvance.music_sessions import SourceKey


@pytest.mark.asyncio
async def test_entry_isolation_and_reload(hass):
    marker = object()
    hass.data[DOMAIN] = {"a": marker}
    first = async_music_entry_setup(hass, "a")
    second = async_music_entry_setup(hass, "b")
    assert first is async_music_entry_setup(hass, "a")
    assert first is not second
    assert hass.data[DOMAIN] == {"a": marker}
    source = SourceKey("owner", "station", "direct")
    await first.attach("light", source)
    await second.attach("light", source)
    await async_music_entry_unload(hass, "a")
    assert first.counts == (0, 0, 0)
    assert second.counts == (1, 1, 0)
    replacement = async_music_entry_setup(hass, "a")
    assert replacement is not first
    assert replacement.counts == (0, 0, 0)
    await hass.data[MUSIC_DATA].close()


@pytest.mark.asyncio
async def test_ha_stop_closes_all_entries(hass):
    first = async_music_entry_setup(hass, "a")
    second = async_music_entry_setup(hass, "b")
    source = SourceKey("owner", "station", "direct")
    await first.attach("light", source)
    await second.attach("light", source)
    hass.bus.async_fire(EVENT_HOMEASSISTANT_STOP)
    await hass.async_block_till_done()
    assert first.counts == second.counts == (0, 0, 0)
    with pytest.raises(RuntimeError):
        async_music_entry_setup(hass, "c")


@pytest.mark.asyncio
async def test_cancelled_unload_cleanup(hass):
    started = asyncio.Event()
    cleaning = asyncio.Event()
    release = asyncio.Event()

    async def worker(producer, publish):
        started.set()
        try:
            await asyncio.Future()
        finally:
            cleaning.set()
            await release.wait()

    lifecycle = MusicLifecycle(hass, worker)
    runtime = lifecycle.add("a")
    try:
        await runtime.attach("light", SourceKey("owner", "station", "hybrid"))
        await asyncio.wait_for(started.wait(), 2)
        task = asyncio.create_task(lifecycle.remove("a"))
        await asyncio.wait_for(cleaning.wait(), 2)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert lifecycle.get("a") is None
        with pytest.raises(RuntimeError):
            lifecycle.add("a")
        release.set()
        await asyncio.wait_for(lifecycle.remove("a"), 2)
        assert runtime.counts == (0, 0, 0)
        assert lifecycle.add("a") is not runtime
    finally:
        release.set()
        await lifecycle.close()
