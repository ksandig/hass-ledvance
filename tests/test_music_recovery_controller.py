"""Recovery controller with simulated device I/O and persistent journal contract."""
import asyncio
from copy import deepcopy

import pytest

from custom_components.hass_ledvance.music_ownership import DeviceOwnership
from custom_components.hass_ledvance.music_recovery import RecoveryJournal, Snapshot
from custom_components.hass_ledvance.music_recovery_controller import RecoveryController


class Backend:
    data = None

    async def async_load(self):
        return deepcopy(self.data)

    async def async_save(self, data):
        self.data = deepcopy(data)


class Device:
    def __init__(self):
        self.original = Snapshot(False, "white", 298, 154, "008002F8008D", "00010203").dps()
        self.state = self.original.copy()
        self.writes = []
        self.fail = False
        self.ignore = False

    async def read_dps(self):
        return self.state.copy()

    async def write_dps(self, values):
        self.writes.append(values.copy())
        if self.fail:
            raise OSError("offline")
        if not self.ignore:
            self.state.update(values)


async def setup():
    owner = DeviceOwnership()
    backend = Backend()
    journal = RecoveryJournal(backend, owner)
    owner.set_acquisition_guard(journal.can_acquire)
    await journal.async_load()
    return owner, backend, journal, RecoveryController(owner, journal), Device()


@pytest.mark.asyncio
async def test_verified_restore_and_stale_lease():
    owner, _, journal, controller, device = await setup()
    lease = await controller.prepare("device", "entry", "session", device)
    await controller.execute(lease, lambda: device.write_dps({"20": True, "21": "music"}))
    await controller.restore("device", device, expected_lease=lease)
    assert device.state == device.original
    assert device.writes[-4:] == [
        {"20": False}, {k: device.original[k] for k in ("22", "23", "24", "25")},
        {"21": "white"}, {"20": False},
    ]
    assert journal.pending() == ()
    assert owner.count == 0
    with pytest.raises(RuntimeError):
        await controller.execute(lease, lambda: device.write_dps({"20": True}))


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", ["offline", "mismatch"])
async def test_restore_failure_preserves_record(failure):
    owner, _, journal, controller, device = await setup()
    lease = await controller.prepare("device", "entry", "session", device)
    device.state["21"] = "music"
    device.fail = failure == "offline"
    device.ignore = failure == "mismatch"
    with pytest.raises((OSError, ValueError, RuntimeError)):
        await controller.restore("device", device, expected_lease=lease)
    assert journal.pending()[0].lease == lease
    assert not journal.permits_output(lease)
    with pytest.raises(RuntimeError):
        owner.acquire("device", "other", "new")
    device.fail = device.ignore = False
    await controller.restore("device", device, expected_lease=lease)
    assert journal.pending() == ()


@pytest.mark.asyncio
async def test_restart_explicit_restore():
    _, backend, journal, controller, device = await setup()
    lease = await controller.prepare("device", "entry", "session", device)
    device.state["21"] = "music"
    new_owner = DeviceOwnership()
    new_journal = RecoveryJournal(backend, new_owner)
    new_owner.set_acquisition_guard(new_journal.can_acquire)
    await new_journal.async_load()
    restarted = RecoveryController(new_owner, new_journal)
    await restarted.restore("device", device, expected_lease=lease)
    assert device.state == device.original
    assert new_journal.pending() == ()


@pytest.mark.asyncio
async def test_superseded_never_restored():
    _, _, journal, controller, device = await setup()
    lease = await controller.prepare("device", "entry", "session", device)
    await journal.supersede(lease)
    with pytest.raises(RuntimeError, match="superseded"):
        await controller.restore("device", device, expected_lease=lease)
    assert device.writes == []


@pytest.mark.asyncio
async def test_restore_waits_for_inflight_operation():
    _, _, journal, controller, device = await setup()
    lease = await controller.prepare("device", "entry", "session", device)
    started = asyncio.Event()
    release = asyncio.Event()

    async def operation():
        started.set()
        await release.wait()
        await device.write_dps({"21": "music"})

    running = asyncio.create_task(controller.execute(lease, operation))
    restore = None
    try:
        await asyncio.wait_for(started.wait(), 2)
        restore = asyncio.create_task(controller.restore("device", device, expected_lease=lease))
        await asyncio.sleep(0)
        assert not restore.done()
        release.set()
        await asyncio.gather(running, restore)
        assert device.state == device.original
        assert journal.pending() == ()
    finally:
        release.set()
        await asyncio.gather(running, *([restore] if restore else []), return_exceptions=True)


@pytest.mark.asyncio
async def test_incomplete_snapshot_releases_unused_reservation():
    owner, _, journal, controller, device = await setup()
    del device.state["25"]
    with pytest.raises(KeyError):
        await controller.prepare("device", "entry", "session", device)
    assert owner.count == 0
    assert journal.pending() == ()
    assert device.writes == []


@pytest.mark.asyncio
async def test_override_supersedes_before_command_and_releases():
    owner, _, journal, controller, device = await setup()
    lease = await controller.prepare("device", "entry", "session", device)

    async def command():
        assert journal.pending()[0].disposition == "superseded"
        assert not journal.permits_output(lease)
        await device.write_dps({"20": True, "21": "colour"})

    await controller.override("device", command)
    assert device.state["21"] == "colour"
    assert journal.pending() == ()
    assert owner.count == 0
    with pytest.raises(RuntimeError):
        await controller.restore("device", device, expected_lease=lease)


@pytest.mark.asyncio
async def test_failed_override_retains_superseded_record():
    owner, _, journal, controller, device = await setup()
    lease = await controller.prepare("device", "entry", "session", device)

    async def command():
        raise OSError("uncertain command outcome")

    with pytest.raises(OSError):
        await controller.override("device", command)
    assert journal.pending()[0].disposition == "superseded"
    assert not journal.permits_output(lease)
    with pytest.raises(RuntimeError):
        await controller.restore("device", device, expected_lease=lease)
    await controller.override("device", lambda: device.write_dps({"20": False}))
    assert journal.pending() == ()
    assert owner.count == 0


@pytest.mark.asyncio
async def test_override_after_restart_does_not_restore_old_state():
    _, backend, _, controller, device = await setup()
    await controller.prepare("device", "entry", "session", device)
    owner = DeviceOwnership()
    journal = RecoveryJournal(backend, owner)
    owner.set_acquisition_guard(journal.can_acquire)
    await journal.async_load()
    restarted = RecoveryController(owner, journal)
    await restarted.override("device", lambda: device.write_dps({"21": "scene"}))
    assert device.state["21"] == "scene"
    assert journal.pending() == ()


@pytest.mark.asyncio
async def test_override_waits_for_inflight_music():
    _, _, journal, controller, device = await setup()
    lease = await controller.prepare("device", "entry", "session", device)
    started, release = asyncio.Event(), asyncio.Event()

    async def music():
        started.set()
        await release.wait()
        await device.write_dps({"21": "music"})

    running = asyncio.create_task(controller.execute(lease, music))
    override = None
    try:
        await asyncio.wait_for(started.wait(), 2)
        override = asyncio.create_task(controller.override(
            "device", lambda: device.write_dps({"21": "colour"})
        ))
        await asyncio.sleep(0)
        assert not override.done()
        release.set()
        await asyncio.gather(running, override)
        assert device.state["21"] == "colour"
        assert journal.pending() == ()
    finally:
        release.set()
        await asyncio.gather(running, *([override] if override else []), return_exceptions=True)


@pytest.mark.asyncio
@pytest.mark.parametrize("result", ["lan", "cloud", None])
async def test_override_command_outcome(result):
    owner, _, journal, controller, device = await setup()
    lease = await controller.prepare("device", "entry", "session", device)
    calls = []

    async def detach(current):
        assert current == lease
        assert journal.pending()[0].disposition == "superseded"
        assert not journal.permits_output(lease)
        calls.append("detach")

    async def command(values):
        assert values == {"20": False}
        calls.append("command")
        return result

    assert await controller.override_command(
        "device", lambda: {"20": False}, command, detach
    ) == result
    assert calls == ["detach", "command"]
    if result == "lan":
        assert journal.pending() == ()
        assert owner.count == 0
    else:
        assert journal.pending()[0].disposition == "superseded"
        assert owner.count == 1


@pytest.mark.asyncio
async def test_empty_command_does_not_interrupt_music():
    _, _, journal, controller, device = await setup()
    lease = await controller.prepare("device", "entry", "session", device)

    async def unexpected(*args):
        raise AssertionError("No-op must not detach or write")

    assert await controller.override_command(
        "device", lambda: {}, unexpected, unexpected
    ) is None
    assert journal.permits_output(lease)
    assert journal.pending()[0].disposition == "restore"


@pytest.mark.asyncio
@pytest.mark.parametrize("state,expected", [
    ("original", "already_restored"),
    ("changed", "conflict"),
    ("music", "unverified"),
    ("superseded", "superseded"),
])
async def test_startup_reconciliation_never_writes(state, expected):
    _, backend, journal, controller, device = await setup()
    lease = await controller.prepare("device", "entry", "session", device)
    if state == "changed":
        device.state["22"] = 500
    elif state == "music":
        device.state["21"] = "music"
    elif state == "superseded":
        await journal.supersede(lease)
    owner = DeviceOwnership()
    restarted = RecoveryJournal(backend, owner)
    owner.set_acquisition_guard(restarted.can_acquire)
    await restarted.async_load()
    controller = RecoveryController(owner, restarted)
    assert await controller.reconcile("device", device) == expected
    assert device.writes == []
    assert restarted.can_acquire("device") == (state == "original")


@pytest.mark.asyncio
async def test_external_change_supersedes_and_blocks_restore():
    from custom_components.hass_ledvance.music_recovery_controller import ExternalDeviceChange

    _, _, journal, controller, device = await setup()
    lease = await controller.prepare("device", "entry", "session", device)

    async def observed_change():
        raise ExternalDeviceChange("external power off")

    with pytest.raises(ExternalDeviceChange):
        await controller.execute(lease, observed_change)
    assert journal.pending()[0].disposition == "superseded"
    assert not journal.permits_output(lease)
    with pytest.raises(RuntimeError, match="superseded"):
        await controller.restore("device", device, expected_lease=lease)
    assert device.writes == []
