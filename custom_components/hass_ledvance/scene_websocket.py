"""Read-only, versioned WebSocket contract for the scene editor."""
from __future__ import annotations

from dataclasses import asdict

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.auth.permissions.const import POLICY_READ, POLICY_CONTROL
from .scene_permissions import entity_id_for, can_access_device, can_manage_shared_scenes

from .const import DOMAIN, MODE_LAN_ONLY
from .scene_codec import Scene, SceneBlock, decode_scene, encode_scene
from .scene_commands import supports_scene
from .scene_catalog import builtins_for, device_profile
from .scene_effects import scene_effects, active_effect
from .scene_validator import validate_scene
from .schema_parser import get_enum_range

VERSION = 1
_PREFIX = f"{DOMAIN}/scenes"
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


@websocket_api.websocket_command({vol.Required("type"): f"{_PREFIX}/devices"})
@callback
def ws_devices(hass: HomeAssistant, connection, msg: dict) -> None:
    devices = []
    for entry_id, coordinator in hass.data.get(DOMAIN, {}).items():
        if coordinator._stopping:
            continue
        for device_id, device in (coordinator.data or {}).items():
            if not supports_scene(device) or not can_access_device(hass, connection.user, entry_id, device_id, POLICY_READ):
                continue
            devices.append({
                "entry_id": entry_id,
                "device_id": device_id,
                "entity_id": entity_id_for(hass, entry_id, device_id),
                "name": device.name,
                "available": device.is_online,
                "mode": coordinator.mode,
                "storage_available": coordinator.scene_storage is not None,
                "builtin_catalog_profile": device_profile(device) if builtins_for(coordinator, device) else None,
                "cloud_refresh_allowed": coordinator.mode != MODE_LAN_ONLY and can_access_device(hass, connection.user, entry_id, device_id, POLICY_CONTROL),
                "can_control": can_access_device(hass, connection.user, entry_id, device_id, POLICY_CONTROL),
                "can_manage_scenes": can_manage_shared_scenes(hass, connection.user, entry_id, coordinator),
            })
    connection.send_result(msg["id"], {"version": VERSION, "devices": devices})


@websocket_api.websocket_command({
    vol.Required("type"): f"{_PREFIX}/list",
    vol.Required("entry_id"): str,
    vol.Required("device_id"): str,
    vol.Optional("include_builtin", default=False): bool,
    vol.Optional("language", default="en"): str,
})
@callback
def ws_list(hass: HomeAssistant, connection, msg: dict) -> None:
    if not can_access_device(hass, connection.user, msg["entry_id"], msg["device_id"], POLICY_READ):
        connection.send_error(msg["id"], "unauthorized", "Light read permission required")
        return
    coordinator = hass.data.get(DOMAIN, {}).get(msg["entry_id"])
    if coordinator is None or coordinator._stopping:
        connection.send_error(msg["id"], "not_found", "Config entry unavailable")
        return
    device = (coordinator.data or {}).get(msg["device_id"])
    if device is None or not supports_scene(device):
        connection.send_error(msg["id"], "not_found", "Compatible device unavailable")
        return
    storage = coordinator.scene_storage
    if storage is None:
        connection.send_error(msg["id"], "storage_unavailable", "Scene storage unavailable")
        return
    builtins = builtins_for(coordinator, device)
    effects = scene_effects(storage, device.device_id, [m for m in get_enum_range(device.schema, "work_mode") if m not in ("white", "colour")], builtins,
                            language=getattr(hass.config, "language", "en"))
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
    if msg.get("include_builtin", False):
        scenes.extend({"id": p.id, "name": p.name_for(msg.get("language", "en")),
                       "source": "builtin", "category": p.category,
                       "effect": effect_names.get(p.id), **_describe(p.payload)}
                      for p in builtins)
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
        "can_control": can_access_device(hass, connection.user, msg["entry_id"], msg["device_id"], POLICY_CONTROL),
        "can_manage_scenes": can_manage_shared_scenes(hass, connection.user, msg["entry_id"], coordinator),
        "current": current, "work_mode": mode,
        "active_effect": active_effect(raw, effects, coordinator.scene_identity.preferred(device.device_id, effects, raw)) if mode == "scene" else None,
        "is_on": device.dps.get(str(mapping["switch_led"])),
    })


@websocket_api.websocket_command({
    vol.Required("type"): f"{_PREFIX}/decode",
    vol.Required("payload"): str,
})
@callback
def ws_decode(hass: HomeAssistant, connection, msg: dict) -> None:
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
