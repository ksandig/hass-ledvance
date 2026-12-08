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


@pytest.mark.asyncio
@pytest.mark.parametrize("offline", [False, True])
async def test_entry_unload_recovers_or_retains_pending(hass, tmp_path, monkeypatch, offline):
    monkeypatch.setattr(hass.config, "config_dir", str(tmp_path))

    async def worker(*args):
        raise AssertionError("Unexpected decoder")

    class Device:
        def __init__(self):
            self.original = {"20": False, "21": "white", "22": 298, "23": 154,
                             "24": "008002F8008D", "25": "00010203"}
            self.state = self.original.copy()
            self.offline = False

        async def read_dps(self):
            return self.state.copy()

        async def write_dps(self, values):
            if self.offline:
                raise OSError("offline")
            self.state.update(values)

    lifecycle = MusicLifecycle(hass, worker)
    device = Device()
    try:
        runtime = lifecycle.add("entry")
        await lifecycle.async_load_recovery()
        lease = await lifecycle.async_prepare_device("entry", "device", "session", device)
        await runtime.attach("device", SourceKey("owner", "station", "direct"))
        await lifecycle.controller.execute(
            lease, lambda: device.write_dps({"20": True, "21": "music"})
        )
        device.offline = offline
        await lifecycle.remove("entry")
        assert runtime.counts == (0, 0, 0)
        assert not lifecycle.recovery.permits_output(lease)
        if offline:
            assert lifecycle.recovery.pending()[0].lease == lease
            assert lifecycle.ownership.count == 1
        else:
            assert device.state == device.original
            assert lifecycle.recovery.pending() == ()
            assert lifecycle.ownership.count == 0
    finally:
        await lifecycle.close()


@pytest.mark.asyncio
async def test_startup_corrupt_journal_keeps_normal_commands_available(hass, tmp_path, monkeypatch):
    from custom_components.hass_ledvance.music_storage import HARecoveryBackend

    monkeypatch.setattr(hass.config, "config_dir", str(tmp_path))
    backend = HARecoveryBackend(hass)
    await backend.async_save({"schema": 999, "records": []})

    async def worker(*args):
        raise AssertionError("Unexpected decoder")

    lifecycle = MusicLifecycle(hass, worker)
    try:
        lifecycle.add("entry")
        await lifecycle.async_startup_recovery()
        with pytest.raises(RuntimeError):
            lifecycle.ownership.acquire("device", "entry", "session")
        calls = []

        async def command(values):
            calls.append(values)
            return "lan"

        assert await lifecycle.async_override_command(
            "device", lambda: {"20": False}, command
        ) == "lan"
        assert calls == [{"20": False}]
        assert await backend.async_load() == {"schema": 999, "records": []}
    finally:
        await lifecycle.close()


@pytest.mark.asyncio
async def test_single_device_stop_preserves_other_subscription(hass, tmp_path, monkeypatch):
    monkeypatch.setattr(hass.config, "config_dir", str(tmp_path))

    async def worker(*args):
        raise AssertionError("Unexpected decoder")

    class Device:
        def __init__(self):
            self.original = {"20": False, "21": "white", "22": 298, "23": 154,
                             "24": "008002F8008D", "25": "00010203"}
            self.state = self.original.copy()

        async def read_dps(self):
            return self.state.copy()

        async def write_dps(self, values):
            self.state.update(values)

    lifecycle = MusicLifecycle(hass, worker)
    try:
        runtime = lifecycle.add("entry")
        await lifecycle.async_load_recovery()
        first, second = Device(), Device()
        a = await lifecycle.async_prepare_device("entry", "a", "session", first)
        b = await lifecycle.async_prepare_device("entry", "b", "session", second)
        source = SourceKey("owner", "station", "direct")
        await runtime.attach("a", source)
        await runtime.attach("b", source)
        await lifecycle.controller.execute(a, lambda: first.write_dps({"21": "music"}))
        await lifecycle.async_stop_device(a)
        assert first.state == first.original
        assert runtime.counts == (1, 1, 0)
        assert lifecycle.recovery.permits_output(b)
        assert not lifecycle.recovery.permits_output(a)
    finally:
        await lifecycle.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("activation_fails", [False, True])
async def test_managed_physical_session(hass, tmp_path, monkeypatch, activation_fails):
    from time import monotonic
    from custom_components.hass_ledvance.music_effect_engine import Settings
    from custom_components.hass_ledvance.music_sessions import AudioFeature

    monkeypatch.setattr(hass.config, "config_dir", str(tmp_path))

    async def worker(*args):
        raise AssertionError("Unexpected decoder")

    class Device:
        def __init__(self):
            self.original = {"20": False, "21": "white", "22": 298, "23": 154,
                             "24": "008002F8008D", "25": "00010203"}
            self.state = self.original.copy()
            self.sent = asyncio.Event()

        async def read_dps(self):
            return self.state.copy()

        async def write_dps(self, values):
            if activation_fails and values.get("21") == "music":
                return
            self.state.update(values)

        async def send_frame(self, frame, *, expires_at):
            self.sent.set()
            return True

    lifecycle = MusicLifecycle(hass, worker)
    device = Device()
    try:
        runtime = lifecycle.add("entry")
        await lifecycle.async_load_recovery()
        args = ("entry", "device", "session", device,
                SourceKey("owner", "station", "direct"), Settings())
        if activation_fails:
            with pytest.raises(RuntimeError, match="not confirmed"):
                await lifecycle.async_start_device(*args)
        else:
            lease, producer = await lifecycle.async_start_device(*args)
            assert device.state["21"] == "music"
            assert runtime.publish(producer, AudioFeature(
                0, .05, .1, .2, .03, (.001,) * 6, monotonic()
            ))
            await asyncio.wait_for(device.sent.wait(), 2)
            await asyncio.wait_for(lifecycle.async_stop_device(lease), 2)
        assert device.state == device.original
        assert lifecycle.recovery.pending() == ()
        assert runtime.counts == (0, 0, 0)
    finally:
        await lifecycle.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("phase", ["activate", "restore"])
async def test_cancelled_device_transaction_drains(hass, tmp_path, monkeypatch, phase):
    from custom_components.hass_ledvance.music_effect_engine import Settings

    monkeypatch.setattr(hass.config, "config_dir", str(tmp_path))
    started, release = asyncio.Event(), asyncio.Event()

    async def worker(*args):
        raise AssertionError("Unexpected decoder")

    class Device:
        def __init__(self):
            self.original = {"20": False, "21": "white", "22": 298, "23": 154,
                             "24": "008002F8008D", "25": "00010203"}
            self.state = self.original.copy()

        async def read_dps(self):
            return self.state.copy()

        async def write_dps(self, values):
            if (phase == "activate" and values.get("21") == "music"
                    or phase == "restore" and values.get("21") == "white"):
                started.set()
                await release.wait()
            self.state.update(values)

        async def send_frame(self, frame, *, expires_at):
            return True

    lifecycle = MusicLifecycle(hass, worker)
    device = Device()
    task = None
    try:
        runtime = lifecycle.add("entry")
        await lifecycle.async_load_recovery()
        args = ("entry", "device", "session", device,
                SourceKey("owner", "station", "direct"), Settings())
        if phase == "activate":
            task = asyncio.create_task(lifecycle.async_start_device(*args))
        else:
            lease, _ = await lifecycle.async_start_device(*args)
            task = asyncio.create_task(lifecycle.async_stop_device(lease))
        await asyncio.wait_for(started.wait(), 2)
        task.cancel()
        await asyncio.sleep(0)
        task.cancel()
        await asyncio.sleep(0)
        assert not task.done()
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(task, 2)
        assert device.state == device.original
        assert lifecycle.recovery.pending() == ()
        assert runtime.counts == (0, 0, 0)
    finally:
        release.set()
        if task is not None:
            await asyncio.gather(task, return_exceptions=True)
        await lifecycle.close()


@pytest.mark.asyncio
async def test_managed_source_switch_drains_inflight_frame(hass, tmp_path, monkeypatch):
    from time import monotonic
    from custom_components.hass_ledvance.music_effect_engine import Settings
    from custom_components.hass_ledvance.music_sessions import AudioFeature

    monkeypatch.setattr(hass.config, "config_dir", str(tmp_path))
    started, release = asyncio.Event(), asyncio.Event()

    async def worker(*args):
        raise AssertionError("Unexpected decoder")

    class Device:
        def __init__(self):
            self.original = {"20": False, "21": "white", "22": 298, "23": 154,
                             "24": "008002F8008D", "25": "00010203"}
            self.state = self.original.copy()
            self.writes = []
            self.frames = []

        async def read_dps(self):
            return self.state.copy()

        async def write_dps(self, values):
            self.writes.append(values.copy())
            self.state.update(values)

        async def send_frame(self, frame, *, expires_at):
            started.set()
            await release.wait()
            self.frames.append(frame)
            return True

    lifecycle = MusicLifecycle(hass, worker)
    device = Device()
    switch = None
    try:
        runtime = lifecycle.add("entry")
        await lifecycle.async_load_recovery()
        lease, producer = await lifecycle.async_start_device(
            "entry", "device", "session", device, SourceKey("owner", "one", "direct"), Settings()
        )
        record = lifecycle.recovery.pending()[0]
        task = lifecycle._outputs[lease]
        assert runtime.publish(producer, AudioFeature(
            0, .05, .1, .2, .03, (.001,) * 6, monotonic()
        ))
        await asyncio.wait_for(started.wait(), 2)
        switch = asyncio.create_task(lifecycle.async_switch_source(
            lease, SourceKey("owner", "two", "direct")
        ))
        await asyncio.sleep(.02)
        assert not switch.done()
        release.set()
        replacement = await asyncio.wait_for(switch, 2)
        assert replacement != producer
        assert lifecycle.recovery.pending() == (record,)
        assert lifecycle._outputs[lease] is task
        assert device.writes == [{"21": "music", "20": True}]
        assert not runtime.publish(producer, AudioFeature(
            1, .1, .1, .2, .03, (.001,) * 6, monotonic()
        ))
        assert runtime.latest("device") is None
        assert runtime.publish(replacement, AudioFeature(
            0, .05, .1, .2, .03, (.001,) * 6, monotonic()
        ))
        await lifecycle.async_stop_device(lease)
        assert device.state == device.original
        assert lifecycle.recovery.pending() == ()
        with pytest.raises(RuntimeError):
            await lifecycle.async_switch_source(lease, SourceKey("owner", "three", "direct"))
    finally:
        release.set()
        if switch is not None:
            await asyncio.gather(switch, return_exceptions=True)
        await lifecycle.close()
