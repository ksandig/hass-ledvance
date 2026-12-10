"""Test bridge cancellation and deadline without physical I/O."""
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from custom_components.hass_ledvance import music_testbridge as bridge


@pytest.mark.asyncio
@pytest.mark.parametrize("disconnect", [True, False])
async def test_bridge_fences_and_stops(monkeypatch, disconnect):
    grant = dict(user_id="u", entry_id="e", device_id="d",
                 expires=bridge.time()+100, allow_write=True)
    monkeypatch.setattr(bridge, "authorized", AsyncMock(return_value=grant))
    monkeypatch.setattr(bridge, "MAX_RUN_SECONDS", .05 if not disconnect else 20)
    entered = asyncio.Event()
    runtime = Mock(counts=(0,0,0))
    def publish(*args):
        entered.set()
        return True
    runtime.publish.side_effect = publish
    adapter = SimpleNamespace(read_dps=AsyncMock(return_value={"20": False}))
    lifecycle = Mock()
    lifecycle.get.return_value = runtime
    lifecycle.recovery.pending.return_value = ()
    lifecycle.recovery.permits_output.return_value = True
    lifecycle.async_start_device = AsyncMock(return_value=("lease", "producer"))
    lifecycle.async_stop_device = AsyncMock()
    coordinator = Mock()
    coordinator.music_lan_adapter.return_value = adapter
    hass = SimpleNamespace(data={bridge.MUSIC_DATA:lifecycle, bridge.DOMAIN:{"e":coordinator}})
    connection = SimpleNamespace(user=SimpleNamespace(id="u"), subscriptions={},
                                 send_error=Mock(), send_result=Mock())
    # Decorated HA async_response schedules the coroutine; use wrapped function.
    handler = bridge.smoke
    import inspect
    handler = inspect.unwrap(handler)
    task = asyncio.create_task(handler(hass, connection, {"id":1,"confirm":True}))
    await asyncio.wait_for(entered.wait(), 1)
    if disconnect:
        connection.subscriptions[1]()
        with pytest.raises(asyncio.CancelledError):
            await task
    else:
        await asyncio.wait_for(task, 1)
        connection.send_error.assert_called_once()
    lifecycle.async_stop_device.assert_awaited_once_with("lease")
    assert bridge.BUSY not in hass.data
    assert not connection.subscriptions
    connection.send_result.assert_not_called()
