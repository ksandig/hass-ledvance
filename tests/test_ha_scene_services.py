"""HA service registration and routing tests."""
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import pytest
from homeassistant.exceptions import HomeAssistantError
from homeassistant.core import Context

from custom_components.hass_ledvance.const import DOMAIN
from custom_components.hass_ledvance.scene_services import (
    async_register_scene_services, async_unregister_scene_services,
)
from custom_components.hass_ledvance.scene_storage import SceneStorage

PAYLOAD = "010d0d0000000000000003e801f4"


async def make_coordinator():
    backend = SimpleNamespace(async_load=AsyncMock(return_value=None), async_save=AsyncMock())
    storage = SceneStorage(backend)
    await storage.async_load()
    return SimpleNamespace(
        _stopping=False, scene_storage=storage,
        async_apply_scene=AsyncMock(), async_update_listeners=Mock(),
        async_refresh_scene_catalog=AsyncMock(),
    )


@pytest.mark.asyncio
async def test_scene_service_crud_and_apply(hass):
    a = await make_coordinator()
    b = await make_coordinator()
    hass.data[DOMAIN] = {"a": a, "b": b}
    async_register_scene_services(hass)

    async def call(service, data):
        return await hass.services.async_call(
            DOMAIN, service, data, blocking=True, return_response=True
        )

    result = await call("create_scene", {"entry_id": "a", "name": "Read", "payload": PAYLOAD})
    sid = result["id"]
    assert a.scene_storage.users()[0].id == sid
    assert b.scene_storage.users() == ()
    a.async_update_listeners.assert_called_once()
    await call("apply_scene", {"entry_id": "a", "device_id": "dev", "scene_id": sid})
    a.async_apply_scene.assert_awaited_once_with("dev", PAYLOAD, scene_id=sid)
    with pytest.raises(HomeAssistantError):
        await call("apply_scene", {"entry_id": "b", "device_id": "dev", "scene_id": sid})
    result = await call("update_scene", {"entry_id": "a", "scene_id": sid, "name": "Renamed"})
    assert result["name"] == "Renamed"
    await call("delete_scene", {"entry_id": "a", "scene_id": sid})
    assert a.scene_storage.users() == ()


@pytest.mark.asyncio
async def test_scene_service_lifecycle(hass):
    hass.data[DOMAIN] = {"a": await make_coordinator(), "b": await make_coordinator()}
    async_register_scene_services(hass)
    async_register_scene_services(hass)
    del hass.data[DOMAIN]["a"]
    async_unregister_scene_services(hass)
    assert hass.services.has_service(DOMAIN, "apply_scene")
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            DOMAIN, "delete_scene", {"entry_id": "a", "scene_id": "unknown"}, blocking=True
        )
    del hass.data[DOMAIN]["b"]
    async_unregister_scene_services(hass)
    assert not hass.services.has_service(DOMAIN, "apply_scene")


@pytest.mark.asyncio
async def test_import_preserves_unknown_payload(hass):
    coordinator = await make_coordinator()
    hass.data[DOMAIN] = {"a": coordinator}
    async_register_scene_services(hass)
    payload = "fffffeff" + "ffff" * 5
    data = {"entry_id": "a", "name": "Unknown", "payload": payload}
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(DOMAIN, "create_scene", data, blocking=True)
    result = await hass.services.async_call(
        DOMAIN, "import_scene", data, blocking=True, return_response=True
    )
    assert result["payload"] == payload


@pytest.mark.asyncio
async def test_user_permissions_for_shared_scenes_and_device(hass):
    coordinator = await make_coordinator()
    hass.data[DOMAIN] = {"a": coordinator}
    async_register_scene_services(hass)
    user = SimpleNamespace(is_active=True, is_admin=False)
    context = Context(user_id="test-user")
    data = {"entry_id": "a", "name": "Read", "payload": PAYLOAD}

    async def call(service, data):
        return await hass.services.async_call(
            DOMAIN, service, data, blocking=True, return_response=True, context=context
        )

    with patch.object(hass.auth, "async_get_user", AsyncMock(return_value=user)), patch(
        "custom_components.hass_ledvance.scene_services.can_manage_shared_scenes", return_value=False
    ), patch("custom_components.hass_ledvance.scene_services.can_access_device", return_value=False):
        with pytest.raises(HomeAssistantError, match="not authorized"):
            await call("create_scene", data)
        with pytest.raises(HomeAssistantError, match="not authorized"):
            await call("apply_scene", {"entry_id": "a", "device_id": "dev", "scene_id": "unknown"})
        with pytest.raises(HomeAssistantError, match="not authorized"):
            await call("refresh_scene_catalog", {"entry_id": "a", "device_id": "dev"})
    assert coordinator.scene_storage.users() == ()
    coordinator.async_apply_scene.assert_not_awaited()
    coordinator.async_refresh_scene_catalog.assert_not_awaited()

    with patch.object(hass.auth, "async_get_user", AsyncMock(return_value=user)), patch(
        "custom_components.hass_ledvance.scene_services.can_manage_shared_scenes", return_value=True
    ), patch("custom_components.hass_ledvance.scene_services.can_access_device", return_value=True):
        scene = await call("create_scene", data)
        await call("apply_scene", {"entry_id": "a", "device_id": "dev", "scene_id": scene["id"]})
    coordinator.async_apply_scene.assert_awaited_once_with("dev", PAYLOAD, scene_id=scene["id"])
