"""Tests of HA WebSocket scene handlers and command registration."""
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import pytest

from custom_components.hass_ledvance.const import DOMAIN, MODE_LAN_ONLY
from custom_components.hass_ledvance.scene_storage import SceneStorage
from custom_components.hass_ledvance.scene_effects import SceneIdentity
from custom_components.hass_ledvance.scene_websocket import (
    async_register_scene_websocket, ws_decode, ws_devices, ws_encode, ws_list,
)

PAYLOAD = "010d0d0000000000000003e801f4"


def connection(admin=True):
    return SimpleNamespace(user=SimpleNamespace(is_admin=admin),
                           send_result=Mock(), send_error=Mock())


def result(conn):
    return conn.send_result.call_args.args[1]


@pytest.mark.asyncio
async def test_decode_encode_roundtrip(hass):
    conn = connection()
    ws_decode(hass, conn, {"id": 1, "payload": PAYLOAD})
    decoded = result(conn)
    assert decoded["valid"] and decoded["version"] == 1
    ws_encode(hass, conn, {"id": 2, "header": decoded["header"], "blocks": decoded["blocks"]})
    assert result(conn)["payload"] == PAYLOAD
    ws_decode(hass, conn, {"id": 3, "payload": "bad"})
    conn.send_error.assert_called_once()
    ws_encode(hass, conn, {"id": 4, "header": 256, "blocks": decoded["blocks"]})
    assert conn.send_error.call_count == 2


@pytest.mark.asyncio
async def test_non_admin_codec_and_device_access(hass):
    conn = connection(False)
    ws_decode(hass, conn, {"id": 1, "payload": PAYLOAD})
    assert result(conn)["valid"]
    decoded = result(conn)
    ws_encode(hass, conn, {"id": 2, "header": decoded["header"], "blocks": decoded["blocks"]})
    assert result(conn)["payload"] == PAYLOAD
    with patch("custom_components.hass_ledvance.scene_websocket.can_access_device", return_value=False):
        ws_list(hass, conn, {"id": 3, "entry_id": "entry", "device_id": "dev"})
    assert conn.send_error.call_args.args[1] == "unauthorized"


@pytest.mark.asyncio
async def test_scene_device_scope(hass):
    backend = SimpleNamespace(async_load=AsyncMock(return_value=None), async_save=AsyncMock())
    storage = SceneStorage(backend)
    await storage.async_load()
    scene = await storage.async_create("Read", PAYLOAD)
    device = SimpleNamespace(
        device_id="dev", name="Neonflex", device_type="light", is_online=True,
        dps_map={"switch_led": "20", "work_mode": "21", "scene_data": "25"},
        dps={"20": True, "21": "scene", "25": PAYLOAD},
        schema=[
            {"code": "switch_led", "mode": "rw"},
            {"code": "work_mode", "mode": "rw", "property": {"range": ["white", "scene", "music"]}},
            {"code": "scene_data", "mode": "rw"},
        ],
    )
    coordinator = SimpleNamespace(_stopping=False, mode=MODE_LAN_ONLY,
                                  scene_storage=storage, scene_identity=SceneIdentity(), data={"dev": device})
    hass.data[DOMAIN] = {"entry": coordinator}
    conn = connection()
    ws_devices(hass, conn, {"id": 1})
    assert len(result(conn)["devices"]) == 1
    assert not result(conn)["devices"][0]["cloud_refresh_allowed"]
    ws_list(hass, conn, {"id": 2, "entry_id": "entry", "device_id": "dev"})
    assert result(conn)["scenes"][0]["id"] == scene.id
    assert result(conn)["active_effect"] == ("Eigene - Read" if hass.config.language == "de" else "custom - Read")
    user_conn = connection(False)
    with patch("custom_components.hass_ledvance.scene_websocket.can_access_device", return_value=True), patch(
        "custom_components.hass_ledvance.scene_websocket.can_manage_shared_scenes", return_value=False
    ):
        ws_devices(hass, user_conn, {"id": 4})
        assert len(result(user_conn)["devices"]) == 1
        assert result(user_conn)["devices"][0]["can_control"]
        assert not result(user_conn)["devices"][0]["can_manage_scenes"]
        ws_list(hass, user_conn, {"id": 5, "entry_id": "entry", "device_id": "dev"})
        assert result(user_conn)["active_effect"] == ("Eigene - Read" if hass.config.language == "de" else "custom - Read")
    with patch("custom_components.hass_ledvance.scene_websocket.can_access_device", return_value=False):
        ws_devices(hass, user_conn, {"id": 6})
        assert result(user_conn)["devices"] == []
    ws_list(hass, conn, {"id": 3, "entry_id": "other", "device_id": "dev"})
    conn.send_error.assert_called_once()


@pytest.mark.asyncio
async def test_websocket_registration(hass, hass_ws_client):
    async_register_scene_websocket(hass)
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": "hass_ledvance/scenes/decode", "payload": PAYLOAD})
    response = await client.receive_json()
    assert response["success"]
    assert response["result"]["payload"] == PAYLOAD
    await client.send_json({"id": 2, "type": "hass_ledvance/scenes/encode", "header": 1, "blocks": []})
    response = await client.receive_json()
    assert not response["success"]


@pytest.mark.asyncio
async def test_native_language_independent_of_requested_catalog_language(hass):
    from custom_components.hass_ledvance.scene_catalog import load_catalog
    from custom_components.hass_ledvance.scene_effects import scene_effects
    storage = SceneStorage(SimpleNamespace(async_load=AsyncMock(return_value=None), async_save=AsyncMock()))
    await storage.async_load()
    mapping = {"switch_led": "20", "work_mode": "21", "bright_value": "22",
               "temp_value": "23", "colour_data": "24", "scene_data": "25"}
    catalog = load_catalog()
    flag = next(p for p in catalog if p.id == "ledvance:flag:ff")
    device = SimpleNamespace(device_id="dev", name="Neonflex", device_type="light",
        product_id="3auxeyb8jspjtof8", is_online=True, dps_map=mapping,
        dps={"20": True, "21": "scene", "25": flag.payload},
        schema=[{"code": code, "mode": "rw", "property": {"range": ["white", "colour", "scene"]}}
                for code in mapping])
    hass.data[DOMAIN] = {"entry": SimpleNamespace(_stopping=False, mode=MODE_LAN_ONLY,
        scene_storage=storage, scene_identity=SceneIdentity(), data={"dev": device}, oem_catalog=catalog)}
    conn = connection()
    request = {"id": 1, "entry_id": "entry", "device_id": "dev", "include_builtin": True}
    with patch.object(hass.config, "language", "de"):
        ws_list(hass, conn, {**request, "language": "en"})
        english = result(conn)
        ws_list(hass, conn, {**request, "language": "de"})
        german = result(conn)
        assert english["active_effect"] == german["active_effect"] == "OEM - Flagge - Deutschland"
        e = next(s for s in english["scenes"] if s["id"] == flag.id)
        d = next(s for s in german["scenes"] if s["id"] == flag.id)
        assert e["name"] == "Germany" and d["name"] == "Deutschland"
        assert e["effect"] == d["effect"] == german["active_effect"]
