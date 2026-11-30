"""Read-only, versioned WebSocket contract for the scene editor."""
from __future__ import annotations

from dataclasses import asdict

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN, MODE_LAN_ONLY
from .scene_codec import Scene, SceneBlock, decode_scene, encode_scene
from .scene_commands import build_scene_command
from .scene_effects import scene_effects, active_effect
from .scene_validator import validate_scene
from .schema_parser import get_enum_range

VERSION = 1
_PREFIX = f"{DOMAIN}/scenes"
_SAMPLE = "010d0d0000000000000003e801f4"
_BLOCK_FIELDS = (
    "timing_a", "timing_b", "transition", "hue", "saturation",
    "value", "white_brightness", "white_temperature",
)


def _describe(payload: str) -> dict:
    scene = decode_scene(payload)
    issues = validate_scene(scene)
    return {
        "payload": encode_scene(scene),
        "header": scene.header,
        "blocks": [asdict(block) for block in scene.blocks],
        "valid": not any(not issue.warning for issue in issues),
        "issues": [asdict(issue) for issue in issues],
    }


def _supports_scene(device) -> bool:
    try:
        build_scene_command(device, _SAMPLE)
    except ValueError:
        return False
    return True


@callback
def _authorized(connection, msg: dict) -> bool:
    if connection.user.is_admin:
        return True
    connection.send_error(msg["id"], "unauthorized", "Administrator access required")
    return False


@websocket_api.websocket_command({vol.Required("type"): f"{_PREFIX}/devices"})
@callback
def ws_devices(hass: HomeAssistant, connection, msg: dict) -> None:
    if not _authorized(connection, msg):
        return
    registry = er.async_get(hass)
    devices = []
    for entry_id, coordinator in hass.data.get(DOMAIN, {}).items():
        if coordinator._stopping:
            continue
        for device_id, device in (coordinator.data or {}).items():
            if not _supports_scene(device):
                continue
            devices.append({
                "entry_id": entry_id,
                "device_id": device_id,
                "entity_id": registry.async_get_entity_id("light", DOMAIN, f"{entry_id}_{device_id}"),
                "name": device.name,
                "available": device.is_online,
                "mode": coordinator.mode,
                "storage_available": coordinator.scene_storage is not None,
                "cloud_refresh_allowed": coordinator.mode != MODE_LAN_ONLY,
            })
    connection.send_result(msg["id"], {"version": VERSION, "devices": devices})


@websocket_api.websocket_command({
    vol.Required("type"): f"{_PREFIX}/list",
    vol.Required("entry_id"): str,
    vol.Required("device_id"): str,
})
@callback
def ws_list(hass: HomeAssistant, connection, msg: dict) -> None:
    if not _authorized(connection, msg):
        return
    coordinator = hass.data.get(DOMAIN, {}).get(msg["entry_id"])
    if coordinator is None or coordinator._stopping:
        connection.send_error(msg["id"], "not_found", "Config entry unavailable")
        return
    device = (coordinator.data or {}).get(msg["device_id"])
    if device is None or not _supports_scene(device):
        connection.send_error(msg["id"], "not_found", "Compatible device unavailable")
        return
    storage = coordinator.scene_storage
    if storage is None:
        connection.send_error(msg["id"], "storage_unavailable", "Scene storage unavailable")
        return
    effects = scene_effects(storage, device.device_id, get_enum_range(device.schema, "work_mode"))
    effect_names = {effect.id: name for name, effect in effects.items()}
    scenes = [
        {"id": p.id, "name": p.name, "source": "tuya", "category": p.category,
         "effect": effect_names.get(p.id), **_describe(p.payload)}
        for p in storage.catalog(device.device_id)
    ] + [
        {"id": p.id, "name": p.name, "source": "user", "category": "",
         "effect": effect_names.get(p.id), **_describe(p.payload)}
        for p in storage.users()
    ]
    mapping = device.dps_map
    raw = device.dps.get(str(mapping["scene_data"]))
    mode = device.dps.get(str(mapping["work_mode"]))
    current = None
    if isinstance(raw, str):
        try:
            current = _describe(raw)
        except ValueError:
            pass
    connection.send_result(msg["id"], {
        "version": VERSION, "scenes": scenes,
        "current": current, "work_mode": mode,
        "active_effect": active_effect(raw, effects) if mode == "scene" else None,
        "is_on": device.dps.get(str(mapping["switch_led"])),
    })


@websocket_api.websocket_command({
    vol.Required("type"): f"{_PREFIX}/decode",
    vol.Required("payload"): str,
})
@callback
def ws_decode(hass: HomeAssistant, connection, msg: dict) -> None:
    if not _authorized(connection, msg):
        return
    try:
        result = _describe(msg["payload"])
    except ValueError as exc:
        connection.send_error(msg["id"], "invalid_scene", str(exc))
        return
    connection.send_result(msg["id"], {"version": VERSION, **result})


@websocket_api.websocket_command({
    vol.Required("type"): f"{_PREFIX}/encode",
    vol.Required("header"): int,
    vol.Required("blocks"): [{vol.Required(field): int for field in _BLOCK_FIELDS}],
})
@callback
def ws_encode(hass: HomeAssistant, connection, msg: dict) -> None:
    if not _authorized(connection, msg):
        return
    try:
        scene = Scene(msg["header"], tuple(SceneBlock(**b) for b in msg["blocks"]))
        result = _describe(encode_scene(scene))
    except ValueError as exc:
        connection.send_error(msg["id"], "invalid_scene", str(exc))
        return
    connection.send_result(msg["id"], {"version": VERSION, **result})


@callback
def async_register_scene_websocket(hass: HomeAssistant) -> None:
    """Register once during integration setup; handlers resolve entries dynamically."""
    for handler in (ws_devices, ws_list, ws_decode, ws_encode):
        websocket_api.async_register_command(hass, handler)
