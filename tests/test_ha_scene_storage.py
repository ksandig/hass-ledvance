"""Native HA Store integration tests; no device or cloud I/O."""
from unittest.mock import Mock

import pytest
from homeassistant.helpers.storage import Store

from custom_components.hass_ledvance.const import DOMAIN, MODE_HYBRID, MODE_LAN_ONLY, MODE_CLOUD_ONLY
from custom_components.hass_ledvance.coordinator import LedvanceTuyaCoordinator
from custom_components.hass_ledvance.scene_storage_ha import create_scene_storage

PAYLOAD = "010d0d0000000000000003e801f4"


@pytest.mark.asyncio
async def test_storage_survives_mode_changes(hass):
    entry = "scene-reload"
    api = Mock(rate_limit_events=0)
    first = LedvanceTuyaCoordinator(hass, api, entry, mode=MODE_HYBRID)
    await first.async_load_scene_storage(entry)
    scene = await first.scene_storage.async_create("Read", PAYLOAD)
    catalog = await first.scene_storage.async_cache_catalog("dev", [
        {"dpCode": "scene_data", "data": [{"id": 120, "name": "Read", "sceneData": PAYLOAD}]}
    ])
    await first.async_shutdown()
    for mode in (MODE_LAN_ONLY, MODE_CLOUD_ONLY, MODE_HYBRID):
        restored = LedvanceTuyaCoordinator(hass, api, entry, mode=mode)
        await restored.async_load_scene_storage(entry)
        assert restored.scene_storage.users() == (scene,)
        assert restored.scene_storage.catalog("dev") == catalog.presets
        assert restored.scene_storage.catalog("other") == ()
        await restored.async_shutdown()
    api.scene_catalog.assert_not_called()
    api.login.assert_not_called()


@pytest.mark.asyncio
async def test_native_store_entry_isolation(hass):
    a = create_scene_storage(hass, "scene-a")
    b = create_scene_storage(hass, "scene-b")
    await a.async_load()
    await b.async_load()
    scene = await a.async_create("Read", PAYLOAD)
    assert b.users() == ()
    restored = create_scene_storage(hass, "scene-a")
    await restored.async_load()
    assert restored.users() == (scene,)
    await restored.async_delete(scene.id)
    final = create_scene_storage(hass, "scene-a")
    await final.async_load()
    assert final.users() == ()


@pytest.mark.asyncio
async def test_invalid_scene_schema_does_not_overwrite_storage(hass):
    entry = "scene-invalid"
    backend = Store(hass, 1, f"{DOMAIN}.{entry}.scenes", private=True)
    original = {"schema": 999, "users": [], "catalogs": {}}
    await backend.async_save(original)
    coordinator = LedvanceTuyaCoordinator(hass, Mock(rate_limit_events=0), entry)
    await coordinator.async_load_scene_storage(entry)
    assert coordinator.scene_storage is None
    assert await Store(hass, 1, f"{DOMAIN}.{entry}.scenes", private=True).async_load() == original
    await coordinator.async_shutdown()
