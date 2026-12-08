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
