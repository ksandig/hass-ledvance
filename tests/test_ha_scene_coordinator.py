"""Coordinator scene regression tests with mocked transport and real storage."""
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import pytest
from homeassistant.exceptions import HomeAssistantError

from custom_components.hass_ledvance.const import MODE_LAN_ONLY, MODE_HYBRID, MODE_CLOUD_ONLY
from custom_components.hass_ledvance.coordinator import LedvanceTuyaCoordinator, CoordinatorDeviceData
from custom_components.hass_ledvance.scene_storage import SceneStorage

PAYLOAD = "010d0d0000000000000003e801f4"
TARGET = {"20": True, "21": "scene", "25": PAYLOAD}


async def make_coordinator(hass, mode):
    api = Mock(rate_limit_events=0)
    coordinator = LedvanceTuyaCoordinator(hass, api, "scene-test", mode=mode)
    device = CoordinatorDeviceData(
        device_id="dev", gateway_id="dev", name="Neonflex", product_id="test",
        device_type="light", local_key="test-key", mac="", is_online=True,
        lan_ip="192.0.2.1", version="3.3",
        dps_map={"switch_led": "20", "work_mode": "21", "scene_data": "25"},
        dps={"20": False},
        schema=[
            {"id": 20, "code": "switch_led", "mode": "rw"},
            {"id": 21, "code": "work_mode", "mode": "rw", "property": {"range": ["white", "scene"]}},
            {"id": 25, "code": "scene_data", "mode": "rw"},
        ],
    )
    coordinator.data = {"dev": device}
    backend = SimpleNamespace(async_load=AsyncMock(return_value=None), async_save=AsyncMock())
    coordinator.scene_storage = SceneStorage(backend)
    await coordinator.scene_storage.async_load()
    return coordinator


@pytest.mark.asyncio
@pytest.mark.parametrize("mode,allow_lan,allow_cloud", [
    (MODE_LAN_ONLY, True, False), (MODE_HYBRID, True, True),
    (MODE_CLOUD_ONLY, False, True),
])
async def test_scene_command_transport_policy(hass, mode, allow_lan, allow_cloud):
    coordinator = await make_coordinator(hass, mode)
    transport = AsyncMock(return_value="lan" if allow_lan else "cloud")
    with patch("custom_components.hass_ledvance.local_control.async_send_command", transport), patch.object(
        coordinator, "_schedule_cloud_confirmation"
    ) as confirm:
        await coordinator.async_apply_scene("dev", PAYLOAD)
    args, kwargs = transport.await_args
    assert args[3] == TARGET
    assert kwargs.get("allow_lan", True) is allow_lan
    assert kwargs.get("allow_cloud", True) is allow_cloud
    if mode == MODE_CLOUD_ONLY:
        confirm.assert_called_once()
        assert coordinator.data["dev"].dps == {"20": False}
    else:
        assert coordinator.data["dev"].dps["25"] == PAYLOAD
    await coordinator.async_shutdown()


@pytest.mark.asyncio
async def test_lan_only_catalog_never_calls_cloud(hass):
    coordinator = await make_coordinator(hass, MODE_LAN_ONLY)
    with pytest.raises(HomeAssistantError, match="LAN-only"):
        await coordinator.async_refresh_scene_catalog("dev")
    coordinator.api.scene_catalog.assert_not_called()
    await coordinator.async_shutdown()


@pytest.mark.asyncio
async def test_cloud_catalog_keeps_last_good_on_empty_response(hass):
    coordinator = await make_coordinator(hass, MODE_HYBRID)
    coordinator.api.scene_catalog.return_value = [{"dpCode": "scene_data", "data": [
        {"id": 120, "name": "Read", "sceneData": PAYLOAD}
    ]}]
    result = await coordinator.async_refresh_scene_catalog("dev")
    assert len(result.presets) == 1
    coordinator.api.scene_catalog.return_value = []
    await coordinator.async_refresh_scene_catalog("dev")
    assert coordinator.scene_storage.catalog("dev") == result.presets
    await coordinator.async_shutdown()


@pytest.mark.asyncio
async def test_scene_calls_rejected_after_shutdown(hass):
    coordinator = await make_coordinator(hass, MODE_HYBRID)
    await coordinator.async_shutdown()
    with pytest.raises(HomeAssistantError, match="reloading"):
        await coordinator.async_apply_scene("dev", PAYLOAD)
    with pytest.raises(HomeAssistantError, match="reloading"):
        await coordinator.async_refresh_scene_catalog("dev")
    coordinator.api.scene_catalog.assert_not_called()

@pytest.mark.asyncio
async def test_duplicate_scene_selection_and_failed_command(hass):
    coordinator = await make_coordinator(hass, MODE_LAN_ONLY)
    first = await coordinator.scene_storage.async_create("One", PAYLOAD)
    second = await coordinator.scene_storage.async_create("Two", PAYLOAD)
    from custom_components.hass_ledvance.scene_effects import scene_effects, active_effect
    effects = scene_effects(coordinator.scene_storage, "dev", ["scene"])
    with patch("custom_components.hass_ledvance.local_control.async_send_command", AsyncMock(return_value="lan")):
        for scene in (first, second):
            await coordinator.async_apply_scene("dev", PAYLOAD, scene_id=scene.id)
            assert active_effect(PAYLOAD, effects, coordinator.scene_identity.preferred("dev", effects, PAYLOAD)) == f"custom - {scene.name}"
    with patch("custom_components.hass_ledvance.local_control.async_send_command", AsyncMock(return_value=False)):
        with pytest.raises(HomeAssistantError):
            await coordinator.async_apply_scene("dev", PAYLOAD, scene_id=first.id)
    assert coordinator.scene_identity.preferred("dev", effects, PAYLOAD) == second.id
    await coordinator.async_shutdown()
