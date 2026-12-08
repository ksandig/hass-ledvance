"""Integrated output pump with real runtime and simulated transport."""
import pytest
from time import monotonic

from custom_components.hass_ledvance.music_output import DeviceOutput
from custom_components.hass_ledvance.music_watchdog import Health, SessionWatchdog
from custom_components.hass_ledvance.music_runtime import MusicRuntime
from custom_components.hass_ledvance.music_sessions import SourceKey, AudioFeature
from custom_components.hass_ledvance.music_effect_engine import Settings
from custom_components.hass_ledvance.music_ownership import DeviceOwnership
from custom_components.hass_ledvance.music_recovery import RecoveryJournal, Snapshot
from custom_components.hass_ledvance.music_recovery_controller import RecoveryController


class Backend:
    data = None

    async def async_load(self):
        return self.data

    async def async_save(self, data):
        self.data = data


class Device:
    def __init__(self):
        self.state = Snapshot(False, "white", 298, 154, "008002F8008D", "00010203").dps()
        self.frames = []
        self.fail = False

    async def read_dps(self):
        return self.state.copy()

    async def write_dps(self, values):
        self.state.update(values)

    async def send_frame(self, frame, *, expires_at):
        if self.fail:
            raise OSError("offline")
        self.frames.append(frame)
        return True


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", [False, True])
async def test_integrated_output_and_terminal_stop(failure):
    async def worker(*args):
        raise AssertionError("Unexpected decoder")

    runtime = MusicRuntime(worker)
    owner = DeviceOwnership()
    journal = RecoveryJournal(Backend(), owner)
    owner.set_acquisition_guard(journal.can_acquire)
    await journal.async_load()
    controller = RecoveryController(owner, journal)
    device = Device()
    lease = await controller.prepare("device", "entry", "session", device)
    await controller.execute(lease, lambda: device.write_dps({"21": "music", "20": True}))
    producer = await runtime.attach("device", SourceKey("owner", "station", "direct"))
    runtime.configure_effect("device", Settings())
    stopped = []

    async def stop(current):
        stopped.append(current)
        await runtime.detach(current.device_id)
        await controller.restore(current.device_id, device, expected_lease=current)

    now = monotonic()
    clock = [now]
    pump = DeviceOutput(runtime, controller, lease, device, stop,
                        clock=lambda: clock[0], watchdog=SessionWatchdog(now - 1))
    try:
        assert runtime.publish(producer, AudioFeature(0, .05, .1, .2, .03, (.001,) * 6, now))
        device.fail = failure
        health = await pump.step()
        if failure:
            assert health == Health.STOP
            assert pump.attempted == 0
        else:
            assert health == Health.LIVE
            assert pump.attempted == 1
            assert pump.last_attempted == device.frames[0]
            clock[0] += 2
            assert await pump.step() == Health.HOLD
            assert len(device.frames) == 1
            clock[0] += 90
            assert await pump.step() == Health.STOP
        assert stopped == [lease]
        assert journal.pending() == ()
        assert device.state["21"] == "white"
        assert await pump.step() == Health.STOP
        assert stopped == [lease]
    finally:
        await runtime.close()
