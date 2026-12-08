"""Coordinator music adapter eligibility and shared transport lock."""
from dataclasses import replace
from unittest.mock import Mock, patch

import pytest
from homeassistant.exceptions import HomeAssistantError

from custom_components.hass_ledvance.const import MODE_CLOUD_ONLY, MODE_HYBRID, MODE_LAN_ONLY
from custom_components.hass_ledvance.coordinator import CoordinatorDeviceData, LedvanceTuyaCoordinator
from custom_components.hass_ledvance.music_lan import MusicLANAdapter

MAPPING = {"switch_led": "20", "work_mode": "21", "bright_value": "22",
           "temp_value": "23", "colour_data": "24", "scene_data": "25", "music_data": "27"}


def coordinator_with_device(hass, mode):
    coordinator = LedvanceTuyaCoordinator(hass, Mock(rate_limit_events=0), "entry", mode=mode)
    device = CoordinatorDeviceData(
        device_id="dev", gateway_id="dev", name="Test light", product_id="test",
        device_type="light", schema=[
            {"code": "work_mode", "property": {"range": ["white", "colour", "scene", "music"]}}
        ], dps_map=MAPPING.copy(), dps={}, local_key="test-key", mac="", is_online=True,
        lan_ip="192.0.2.1", version="3.3",
    )
    coordinator.data = {"dev": device}
    return coordinator


@pytest.mark.parametrize("mode", [MODE_LAN_ONLY, MODE_HYBRID])
def test_music_adapter_shares_coordinator_lock(hass, mode):
    coordinator = coordinator_with_device(hass, mode)
    client_factory = Mock()
    with patch("custom_components.hass_ledvance.music_lan.tiny_tuya_factory",
               return_value=client_factory) as factory:
        adapter = coordinator.music_lan_adapter("dev")
    assert isinstance(adapter, MusicLANAdapter)
    assert adapter._io_lock is coordinator._device_io_lock("dev")
    assert adapter._factory is client_factory
    factory.assert_called_once_with("dev", "192.0.2.1", "test-key", "3.3")
    client_factory.assert_not_called()


@pytest.mark.parametrize("case", ["cloud", "missing", "key", "mapping", "mode", "stopping", "reload", "identity"])
def test_music_adapter_rejects_unsupported_devices(hass, case):
    coordinator = coordinator_with_device(hass, MODE_CLOUD_ONLY if case == "cloud" else MODE_HYBRID)
    device = coordinator.data["dev"]
    if case == "missing":
        coordinator.data = {}
    elif case == "key":
        coordinator.data["dev"] = replace(device, local_key="")
    elif case == "mapping":
        coordinator.data["dev"] = replace(device, dps_map={**MAPPING, "music_data": "28"})
    elif case == "mode":
        coordinator.data["dev"] = replace(device, schema=[])
    elif case == "stopping":
        coordinator._stopping = True
    elif case == "reload":
        coordinator._sync_pending_reload = True
    elif case == "identity":
        coordinator.data["dev"] = replace(device, device_id="other")
    with patch("custom_components.hass_ledvance.music_lan.tiny_tuya_factory") as factory:
        with pytest.raises(HomeAssistantError):
            coordinator.music_lan_adapter("dev")
        factory.assert_not_called()


@pytest.mark.asyncio
async def test_cross_entry_and_reload_share_lan_lock(hass):
    first = coordinator_with_device(hass, MODE_LAN_ONLY)
    second = LedvanceTuyaCoordinator(hass, Mock(rate_limit_events=0), "other", mode=MODE_HYBRID)
    try:
        assert first._device_io_lock("dev") is second._device_io_lock("dev")
        await first.async_shutdown()
        replacement = coordinator_with_device(hass, MODE_LAN_ONLY)
        try:
            assert replacement._device_io_lock("dev") is second._device_io_lock("dev")
        finally:
            await replacement.async_shutdown()
    finally:
        await second.async_shutdown()


@pytest.mark.asyncio
async def test_coordinator_adapter_managed_activation_and_override(hass, tmp_path, monkeypatch):
    import asyncio
    from time import monotonic
    from unittest.mock import AsyncMock

    from custom_components.hass_ledvance.music_effect_engine import Settings
    from custom_components.hass_ledvance.music_lifecycle import MUSIC_DATA, MusicLifecycle
    from custom_components.hass_ledvance.music_sessions import AudioFeature, SourceKey

    monkeypatch.setattr(hass.config, "config_dir", str(tmp_path))
    coordinator = coordinator_with_device(hass, MODE_LAN_ONLY)
    original = {"20": False, "21": "white", "22": 298, "23": 154,
                "24": "008002F8008D", "25": "00010203"}
    state = original.copy()
    frames = []

    class Client:
        def add_dps_to_request(self, ids):
            pass

        def status(self):
            return {"dps": state.copy()}

        def set_multiple_values(self, values, *, nowait):
            if nowait:
                frames.append(values["27"])
                return None
            state.update(values)
            return {"dps": state.copy()}

    async def worker(*args):
        raise AssertionError("Unexpected decoder")

    lifecycle = MusicLifecycle(hass, worker)
    hass.data[MUSIC_DATA] = lifecycle
    try:
        runtime = lifecycle.add("entry")
        await lifecycle.async_load_recovery()
        with patch("custom_components.hass_ledvance.music_lan.tiny_tuya_factory",
                   return_value=Client):
            adapter = coordinator.music_lan_adapter("dev")
        lease, producer = await lifecycle.async_start_device(
            "entry", "dev", "session", adapter, SourceKey("owner", "radio", "direct"), Settings()
        )
        assert state["21"] == "music"
        assert runtime.publish(producer, AudioFeature(
            0, .05, .1, .2, .03, (.001,) * 6, monotonic()
        ))

        async def wait_frame():
            while not frames:
                await asyncio.sleep(.01)

        await asyncio.wait_for(wait_frame(), 2)

        async def command(hass_arg, api, device, values, lock, **kwargs):
            assert lock is adapter._io_lock
            assert lifecycle.recovery.pending()[0].disposition == "superseded"
            state.update(values)
            return "lan"

        with patch("custom_components.hass_ledvance.local_control.async_send_command",
                   AsyncMock(side_effect=command)):
            await coordinator.async_execute_command("dev", {"20": False, "21": "white"})
        assert state["20"] is False
        assert state["21"] == "white"
        assert not lifecycle.recovery.permits_output(lease)
        assert lifecycle.recovery.pending() == ()
        assert runtime.counts == (0, 0, 0)
        count = len(frames)
        await asyncio.sleep(.1)
        assert len(frames) == count
    finally:
        await lifecycle.close()
        hass.data.pop(MUSIC_DATA, None)
        await coordinator.async_shutdown()


@pytest.mark.asyncio
async def test_existing_adapter_rejects_changed_connection(hass):
    coordinator = coordinator_with_device(hass, MODE_LAN_ONLY)
    try:
        with patch("custom_components.hass_ledvance.music_lan.tiny_tuya_factory") as factory:
            adapter = coordinator.music_lan_adapter("dev")
            coordinator.data["dev"] = replace(coordinator.data["dev"], lan_ip="192.0.2.2")
            with pytest.raises(OSError, match="metadata changed"):
                await adapter.read_dps()
            factory.return_value.assert_not_called()
    finally:
        await coordinator.async_shutdown()
