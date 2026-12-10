"""LAN adapter protocol and cancellation tests with a simulated client."""
import asyncio
from threading import Event, Lock
from time import monotonic

import pytest

from custom_components.hass_ledvance.music_codec import MusicFrame
from custom_components.hass_ledvance.music_lan import MusicLANAdapter


class Client:
    def __init__(self):
        self.calls = []
        self.result = None

    def add_dps_to_request(self, ids):
        self.calls.append(ids)

    def status(self):
        return {"dps": {"20": False, "21": "white"}}

    def set_multiple_values(self, values, *, nowait):
        self.calls.append((values, nowait))
        return self.result


@pytest.mark.asyncio
async def test_dp27_unconfirmed_and_expired(hass):
    client = Client()
    adapter = MusicLANAdapter(hass, lambda: client, Lock())
    frame = MusicFrame(1, 120)
    assert await adapter.send_frame(frame, expires_at=monotonic() + 5)
    assert client.calls == [({"27": frame.encode()}, True)]
    assert not await adapter.send_frame(frame, expires_at=monotonic() - 1)
    assert len(client.calls) == 1


@pytest.mark.asyncio
async def test_error_no_replay(hass):
    client = Client()
    client.result = {"Error": "offline", "Err": "901"}
    adapter = MusicLANAdapter(hass, lambda: client, Lock())
    with pytest.raises(OSError):
        await adapter.send_frame(MusicFrame(1, 120), expires_at=monotonic() + 5)
    assert len(client.calls) == 1


@pytest.mark.asyncio
async def test_readback_and_recovery_commands(hass):
    client = Client()
    client.result = {"dps": {"20": False}}
    adapter = MusicLANAdapter(hass, lambda: client, Lock())
    assert await adapter.read_dps() == {"20": False, "21": "white"}
    await adapter.write_dps({"20": False})
    assert client.calls[-1] == ({"20": False}, False)
    with pytest.raises(ValueError):
        await adapter.write_dps({"27": "invalid"})


@pytest.mark.asyncio
async def test_cancellation_drains_executor(hass):
    started, release = Event(), Event()
    loop = asyncio.get_running_loop()
    ready = asyncio.Event()

    class SlowClient(Client):
        def set_multiple_values(self, values, *, nowait):
            started.set()
            loop.call_soon_threadsafe(ready.set)
            if not release.wait(5):
                raise TimeoutError("test release missing")
            return None

    adapter = MusicLANAdapter(hass, SlowClient, Lock())
    task = asyncio.create_task(adapter.send_frame(MusicFrame(1, 120), expires_at=monotonic() + 5))
    try:
        await asyncio.wait_for(ready.wait(), 2)
        assert started.is_set()
        task.cancel()
        await asyncio.sleep(0)
        task.cancel()
        await asyncio.sleep(0)
        assert not task.done()
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await task
    finally:
        release.set()
        await asyncio.gather(task, return_exceptions=True)


@pytest.mark.asyncio
async def test_external_mode_change_never_sends_frame(hass):
    from custom_components.hass_ledvance.music_recovery_controller import ExternalDeviceChange

    client = Client()
    adapter = MusicLANAdapter(hass, lambda: client, Lock(), monitor_mode=True)
    with pytest.raises(ExternalDeviceChange):
        await adapter.send_frame(MusicFrame(1, 120), expires_at=monotonic() + 5)
    assert client.calls == [[20, 21]]


@pytest.mark.asyncio
async def test_invalid_metadata_blocks_before_client_creation(hass):
    def validate():
        raise OSError("changed metadata")

    def factory():
        raise AssertionError("Must not create client")

    adapter = MusicLANAdapter(hass, factory, Lock(), validate=validate)
    with pytest.raises(OSError, match="changed metadata"):
        await adapter.read_dps()
    with pytest.raises(OSError, match="changed metadata"):
        await adapter.send_frame(MusicFrame(1, 120), expires_at=monotonic() + 5)


@pytest.mark.asyncio
async def test_common_transport_logs_only_actual_music_writes(hass, caplog):
    import logging

    client = Client()
    adapter = MusicLANAdapter(hass, lambda: client, Lock())
    frame = MusicFrame(1, 120)
    logger = "custom_components.hass_ledvance.local_control"
    with caplog.at_level(logging.DEBUG, logger=logger):
        assert not await adapter.send_frame(frame, expires_at=monotonic() - 1)
        assert not [r for r in caplog.records if r.name == logger]
        assert await adapter.send_frame(frame, expires_at=monotonic() + 5)
        client.result = {"dps": {"21": "white"}}
        await adapter.write_dps({"21": "white"})
    messages = [r.getMessage() for r in caplog.records if r.name == logger]
    assert f"LAN write attempt (nowait=True): {{'27': '{frame.encode()}'}}" in messages
    assert "LAN write attempt (nowait=False): {'21': 'white'}" in messages
    assert client.calls == [({"27": frame.encode()}, True), ({"21": "white"}, False)]


@pytest.mark.asyncio
async def test_common_transport_rejected_music_write_is_not_replayed(hass, caplog):
    import logging

    client = Client()
    client.result = {"Err": "901", "Error": "offline"}
    adapter = MusicLANAdapter(hass, lambda: client, Lock())
    with caplog.at_level(logging.DEBUG, logger="custom_components.hass_ledvance.local_control"):
        with pytest.raises(OSError):
            await adapter.send_frame(MusicFrame(1, 120), expires_at=monotonic() + 5)
    assert len(client.calls) == 1
    assert "LAN write attempt (nowait=True)" in caplog.text
