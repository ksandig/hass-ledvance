"""Q1: real HA authorization, with isolated storage and device transport."""
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from homeassistant.auth.const import GROUP_ID_READ_ONLY
from homeassistant.auth.permissions.const import POLICY_READ, POLICY_CONTROL
from homeassistant.helpers import entity_registry as er

from custom_components.hass_ledvance.const import DOMAIN, MODE_LAN_ONLY
from custom_components.hass_ledvance.scene_effects import SceneIdentity
from custom_components.hass_ledvance.scene_services import async_register_scene_services
from custom_components.hass_ledvance.scene_storage import SceneStorage
from custom_components.hass_ledvance.scene_websocket import async_register_scene_websocket

PAYLOAD = "010d0d0000000000000003e801f4"


@pytest.mark.asyncio
async def test_readonly_scene_api(hass, hass_ws_client):
    user = await hass.auth.async_create_user(
        "Q1 readonly", group_ids=[GROUP_ID_READ_ONLY]
    )
    registry = er.async_get(hass)
    entity = registry.async_get_or_create("light", DOMAIN, "entry_dev")
    assert not user.is_admin
    assert user.permissions.check_entity(entity.entity_id, POLICY_READ)
    assert not user.permissions.check_entity(entity.entity_id, POLICY_CONTROL)

    backend = SimpleNamespace(async_load=AsyncMock(return_value=None), async_save=AsyncMock())
    storage = SceneStorage(backend)
    await storage.async_load()
    scene = await storage.async_create("Q1 existing", PAYLOAD)
    device = SimpleNamespace(
        device_id="dev", name="Q1 light", device_type="light", is_online=True,
        dps_map={"switch_led": "20", "work_mode": "21", "scene_data": "25"},
        dps={"20": True, "21": "scene", "25": PAYLOAD},
        schema=[
            {"code": "switch_led", "mode": "rw"},
            {"code": "work_mode", "mode": "rw", "property": {"range": ["white", "scene"]}},
            {"code": "scene_data", "mode": "rw"},
        ],
    )
    coordinator = SimpleNamespace(
        _stopping=False, mode=MODE_LAN_ONLY, scene_storage=storage,
        scene_identity=SceneIdentity(), data={"dev": device},
        async_apply_scene=AsyncMock(), async_update_listeners=Mock(),
        async_refresh_scene_catalog=AsyncMock(),
    )
    hass.data[DOMAIN] = {"entry": coordinator}
    async_register_scene_websocket(hass)
    async_register_scene_services(hass)
    refresh_token = await hass.auth.async_create_refresh_token(user, client_id="https://q1.example")
    client = await hass_ws_client(hass, access_token=hass.auth.async_create_access_token(refresh_token))

    async def request(message):
        await client.send_json(message)
        response = await client.receive_json()
        assert response["id"] == message["id"]
        return response

    scope = {"entry_id": "entry", "device_id": "dev"}
    devices = await request({"id": 1, "type": f"{DOMAIN}/scenes/devices"})
    assert devices["success"]
    assert len(devices["result"]["devices"]) == 1
    assert not devices["result"]["devices"][0]["can_control"]
    assert not devices["result"]["devices"][0]["can_manage_scenes"]
    listed = await request({"id": 2, "type": f"{DOMAIN}/scenes/list", **scope})
    assert listed["success"]
    assert scene.id in [item["id"] for item in listed["result"]["scenes"]]
    assert not listed["result"]["can_manage_scenes"]

    before = storage.users()
    before_dps = dict(device.dps)
    backend.async_save.reset_mock()
    entry = {"entry_id": "entry"}
    existing = {**entry, "scene_id": scene.id}
    create = {**entry, "name": "Q1 denied", "payload": PAYLOAD}
    for i, (service, data) in enumerate([
        ("apply_scene", {**scope, "scene_id": scene.id}),
        ("create_scene", create),
        ("import_scene", create),
        ("update_scene", {**existing, "name": "Q1 denied"}),
        ("delete_scene", existing),
        ("refresh_scene_catalog", scope),
    ], start=3):
        response = await request({
            "id": i, "type": "call_service", "domain": DOMAIN,
            "service": service, "service_data": data,
        })
        assert not response["success"], service
        assert "not authorized" in response["error"]["message"].lower(), response
        assert storage.users() == before
        assert device.dps == before_dps
        backend.async_save.assert_not_awaited()
        coordinator.async_apply_scene.assert_not_awaited()
        coordinator.async_refresh_scene_catalog.assert_not_awaited()
        coordinator.async_update_listeners.assert_not_called()

    # Real unprivileged user without membership in any permission group.
    denied = await hass.auth.async_create_user("Q1 no access", group_ids=[])
    assert not denied.permissions.check_entity(entity.entity_id, POLICY_READ)
    refresh_token = await hass.auth.async_create_refresh_token(denied, client_id="https://q1.example")
    client = await hass_ws_client(hass, access_token=hass.auth.async_create_access_token(refresh_token))
    devices = await request({"id": 1, "type": f"{DOMAIN}/scenes/devices"})
    assert devices["success"]
    assert devices["result"]["devices"] == []
    listed = await request({"id": 2, "type": f"{DOMAIN}/scenes/list", **scope})
    assert not listed["success"]
    assert listed["error"]["code"] == "unauthorized"
