"""Async worker lifecycle regression tests."""
import asyncio

import pytest

from custom_components.hass_ledvance.music_runtime import MusicRuntime
from custom_components.hass_ledvance.music_sessions import SourceKey


@pytest.mark.asyncio
async def test_shared_worker_and_final_detach():
    started = asyncio.Event()
    stopped = asyncio.Event()

    async def worker(producer, publish):
        started.set()
        try:
            await asyncio.Future()
        finally:
            stopped.set()

    runtime = MusicRuntime(worker)
    source = SourceKey("owner", "station", "hybrid")
    try:
        first = await runtime.attach("a", source)
        assert await runtime.attach("b", source) == first
        await asyncio.wait_for(started.wait(), 1)
        assert runtime.counts == (1, 2, 1)
        await runtime.detach("a")
        assert not stopped.is_set()
        await runtime.detach("b")
        assert stopped.is_set()
        assert runtime.counts == (0, 0, 0)
    finally:
        await runtime.close()


@pytest.mark.asyncio
async def test_handover_waits_for_cleanup():
    events = []
    started = asyncio.Event()

    async def worker(producer, publish):
        events.append(producer.source.identity)
        started.set()
        try:
            await asyncio.Future()
        finally:
            await asyncio.sleep(0)
            events.append("closed")

    runtime = MusicRuntime(worker)
    try:
        await runtime.attach("a", SourceKey("owner", "first", "hybrid"))
        await asyncio.wait_for(started.wait(), 1)
        await runtime.attach("a", SourceKey("owner", "second", "direct"))
        assert events == ["first", "closed"]
        assert runtime.counts == (1, 1, 0)
    finally:
        await runtime.close()


@pytest.mark.asyncio
async def test_close_retires_all_workers():
    started = asyncio.Event()
    count = 0

    async def worker(producer, publish):
        nonlocal count
        count += 1
        if count == 2:
            started.set()
        try:
            await asyncio.Future()
        finally:
            count -= 1

    runtime = MusicRuntime(worker)
    try:
        await runtime.attach("a", SourceKey("owner", "first", "hybrid"))
        await runtime.attach("b", SourceKey("owner", "second", "hybrid"))
        await asyncio.wait_for(started.wait(), 1)
        await runtime.close()
        await runtime.close()
        assert count == 0
        assert runtime.counts == (0, 0, 0)
        with pytest.raises(RuntimeError):
            await runtime.attach("c", SourceKey("owner", "third", "direct"))
    finally:
        await runtime.close()


@pytest.mark.asyncio
async def test_worker_failure_is_observed_and_retired():
    failed = asyncio.Event()

    async def worker(producer, publish):
        failed.set()
        raise RuntimeError("simulated decoder failure")

    runtime = MusicRuntime(worker)
    try:
        await runtime.attach("a", SourceKey("owner", "first", "hybrid"))
        await asyncio.wait_for(failed.wait(), 1)
        assert runtime.counts == (1, 1, 0)
        await runtime.detach("a")
        assert runtime.counts == (0, 0, 0)
    finally:
        await runtime.close()


@pytest.mark.asyncio
async def test_failed_worker_replaced_on_explicit_attach():
    failed = asyncio.Event()

    async def worker(producer, publish):
        failed.set()
        raise RuntimeError("decoder failure")

    runtime = MusicRuntime(worker)
    source = SourceKey("owner", "station", "hybrid")
    try:
        first = await runtime.attach("a", source)
        await runtime.attach("b", source)
        await asyncio.wait_for(failed.wait(), 1)
        assert runtime.latest("a") is None
        second = await runtime.attach("a", source)
        assert second != first
        assert await runtime.attach("b", source) == second
    finally:
        await runtime.close()


@pytest.mark.asyncio
async def test_cancelled_detach_does_not_cancel_cleanup_again():
    started = asyncio.Event()
    cleaning = asyncio.Event()
    release = asyncio.Event()
    finished = asyncio.Event()

    async def worker(producer, publish):
        started.set()
        try:
            await asyncio.Future()
        finally:
            cleaning.set()
            await release.wait()
            finished.set()

    runtime = MusicRuntime(worker)
    try:
        await runtime.attach("a", SourceKey("owner", "station", "hybrid"))
        await asyncio.wait_for(started.wait(), 1)
        detach = asyncio.create_task(runtime.detach("a"))
        await asyncio.wait_for(cleaning.wait(), 1)
        detach.cancel()
        with pytest.raises(asyncio.CancelledError):
            await detach
        close = asyncio.create_task(runtime.close())
        await asyncio.sleep(0)
        release.set()
        await asyncio.wait_for(close, 1)
        assert finished.is_set()
        assert runtime.counts == (0, 0, 0)
    finally:
        release.set()
        await runtime.close()
