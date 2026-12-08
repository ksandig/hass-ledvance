"""Real filesystem recovery and cross-entry ownership gate."""
import json

import pytest

from custom_components.hass_ledvance.music_lifecycle import MusicLifecycle
from custom_components.hass_ledvance.music_ownership import DeviceOwnership
from custom_components.hass_ledvance.music_recovery import RecoveryJournal, Snapshot
from custom_components.hass_ledvance.music_storage import HARecoveryBackend


@pytest.fixture(autouse=True)
def isolated_recovery_config(hass, tmp_path, monkeypatch):
    """Keep actual disk writes local to each test, including corruption tests."""
    monkeypatch.setattr(hass.config, "config_dir", str(tmp_path))


async def worker(*args):
    raise AssertionError("Unexpected decoder")


@pytest.mark.asyncio
async def test_filesystem_restart_and_pending_gate(hass):
    backend = HARecoveryBackend(hass)
    assert await backend.async_load() is None
    ownership = DeviceOwnership()
    journal = RecoveryJournal(backend, ownership)
    ownership.set_acquisition_guard(journal.can_acquire)
    with pytest.raises(RuntimeError, match="recovery"):
        ownership.acquire("device", "entry", "session")
    await journal.async_load()
    lease = ownership.acquire("device", "entry", "session")
    snapshot = Snapshot(False, "white", 298, 154, "008002F8008D", "00010203")
    await journal.prepare(lease, snapshot)
    assert journal.permits_output(lease)
    other = DeviceOwnership()
    restarted = RecoveryJournal(HARecoveryBackend(hass), other)
    other.set_acquisition_guard(restarted.can_acquire)
    await restarted.async_load()
    assert restarted.pending()[0].snapshot == snapshot
    with pytest.raises(RuntimeError, match="recovery"):
        other.acquire("device", "another-entry", "new-session")
    await restarted.resolve(restarted.pending()[0], verified=True)
    assert other.acquire("device", "another-entry", "new-session")
    final = RecoveryJournal(HARecoveryBackend(hass), DeviceOwnership())
    await final.async_load()
    assert final.pending() == ()


@pytest.mark.asyncio
async def test_corrupt_file_never_treated_as_empty(hass):
    backend = HARecoveryBackend(hass)
    await backend.async_save({"schema": 1, "records": []})

    def corrupt():
        backend.path.write_text("{bad", encoding="utf-8")

    await hass.async_add_executor_job(corrupt)
    owner = DeviceOwnership()
    journal = RecoveryJournal(backend, owner)
    owner.set_acquisition_guard(journal.can_acquire)
    with pytest.raises(json.JSONDecodeError):
        await journal.async_load()
    with pytest.raises(RuntimeError, match="recovery"):
        owner.acquire("device", "entry", "session")
    assert await hass.async_add_executor_job(backend.path.read_text) == "{bad"


@pytest.mark.asyncio
async def test_lifecycle_guard_initially_closed(hass):
    assert await HARecoveryBackend(hass).async_load() is None
    lifecycle = MusicLifecycle(hass, worker)
    try:
        lifecycle.add("entry")
        with pytest.raises(RuntimeError, match="recovery"):
            lifecycle.ownership.acquire("device", "entry", "session")
        await lifecycle.async_load_recovery()
        assert lifecycle.ownership.acquire("device", "entry", "session")
    finally:
        await lifecycle.close()
