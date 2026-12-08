"""Recovery journal durability contract using an injected memory backend."""
import asyncio
from copy import deepcopy

import pytest

from custom_components.hass_ledvance.music_ownership import DeviceOwnership
from custom_components.hass_ledvance.music_recovery import RecoveryJournal, Snapshot


class Backend:
    def __init__(self):
        self.data = None
        self.fail = False

    async def async_load(self):
        return deepcopy(self.data)

    async def async_save(self, data):
        if self.fail:
            raise OSError("simulated storage failure")
        self.data = deepcopy(data)


def snapshot():
    return Snapshot(False, "white", 298, 154, "008002F8008D", "00010203")


@pytest.mark.asyncio
async def test_prepare_before_output_and_restart_blocks_new_lease():
    backend = Backend()
    ownership = DeviceOwnership()
    journal = RecoveryJournal(backend, ownership)
    await journal.async_load()
    lease = ownership.acquire("device", "entry", "session")
    assert not journal.permits_output(lease)
    await journal.prepare(lease, snapshot())
    assert journal.permits_output(lease)
    restored = RecoveryJournal(backend, DeviceOwnership())
    await restored.async_load()
    assert restored.pending()[0].snapshot == snapshot()
    assert not restored.permits_output(lease)


@pytest.mark.asyncio
async def test_pending_record_cannot_be_overwritten():
    backend = Backend()
    ownership = DeviceOwnership()
    journal = RecoveryJournal(backend, ownership)
    await journal.async_load()
    lease = ownership.acquire("device", "entry", "session")
    await journal.prepare(lease, snapshot())
    with pytest.raises(RuntimeError, match="Pending"):
        await journal.prepare(lease, snapshot())
    with pytest.raises(RuntimeError):
        await journal.resolve(journal.pending()[0], verified=True)
    ownership.begin_retire(lease)
    with pytest.raises(RuntimeError):
        await journal.resolve(journal.pending()[0], verified=False)
    await journal.resolve(journal.pending()[0], verified=True)
    assert ownership.release(lease)
    assert journal.pending() == ()


@pytest.mark.asyncio
async def test_failed_save_fails_closed():
    backend = Backend()
    ownership = DeviceOwnership()
    journal = RecoveryJournal(backend, ownership)
    await journal.async_load()
    lease = ownership.acquire("device", "entry", "session")
    backend.fail = True
    with pytest.raises(OSError):
        await journal.prepare(lease, snapshot())
    assert not journal.permits_output(lease)
    with pytest.raises(RuntimeError):
        journal.pending()
    await journal.async_load()
    assert journal.pending() == ()


@pytest.mark.asyncio
async def test_supersede_survives_reload():
    backend = Backend()
    ownership = DeviceOwnership()
    journal = RecoveryJournal(backend, ownership)
    await journal.async_load()
    lease = ownership.acquire("device", "entry", "session")
    await journal.prepare(lease, snapshot())
    await journal.supersede(lease)
    assert not journal.permits_output(lease)
    restarted = RecoveryJournal(backend, DeviceOwnership())
    await restarted.async_load()
    assert restarted.pending()[0].disposition == "superseded"


@pytest.mark.asyncio
async def test_corrupt_schema_fails_closed():
    backend = Backend()
    backend.data = {"schema": 2, "records": []}
    journal = RecoveryJournal(backend, DeviceOwnership())
    with pytest.raises(ValueError):
        await journal.async_load()
    with pytest.raises(RuntimeError):
        journal.pending()


@pytest.mark.asyncio
async def test_repeated_cancellation_does_not_interrupt_save():
    started = asyncio.Event()
    release = asyncio.Event()

    class SlowBackend(Backend):
        async def async_save(self, data):
            started.set()
            await release.wait()
            await super().async_save(data)

    backend = SlowBackend()
    ownership = DeviceOwnership()
    journal = RecoveryJournal(backend, ownership)
    await journal.async_load()
    lease = ownership.acquire("device", "entry", "session")
    task = asyncio.create_task(journal.prepare(lease, snapshot()))
    try:
        await asyncio.wait_for(started.wait(), 2)
        task.cancel()
        await asyncio.sleep(0)
        task.cancel()
        assert not journal.permits_output(lease)
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert journal.pending()[0].snapshot == snapshot()
    finally:
        release.set()
        await asyncio.gather(task, return_exceptions=True)


def test_incomplete_snapshot_rejected():
    with pytest.raises(KeyError):
        Snapshot.from_dps({"20": False})
    with pytest.raises(ValueError):
        Snapshot(True, "music", 100, 100, "0000", "0000")
