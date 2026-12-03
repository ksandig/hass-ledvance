"""Home Assistant actions for stored LEDVANCE scenes."""
from __future__ import annotations

from dataclasses import asdict

import voluptuous as vol
from homeassistant.auth.permissions.const import POLICY_CONTROL
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv

from .const import DOMAIN
from .scene_catalog import resolve_scene
from .scene_permissions import can_access_device, can_manage_shared_scenes

_ENTRY = {vol.Required("entry_id"): cv.string}
_DEVICE = {**_ENTRY, vol.Required("device_id"): cv.string}
_SCENE = {**_ENTRY, vol.Required("scene_id"): cv.string}
_CREATE = {**_ENTRY, vol.Required("name"): cv.string, vol.Required("payload"): cv.string}
SCHEMAS = {
    "apply_scene": vol.Schema({**_DEVICE, vol.Required("scene_id"): cv.string}),
    "create_scene": vol.Schema(_CREATE),
    "import_scene": vol.Schema(_CREATE),
    "update_scene": vol.Schema({**_SCENE, vol.Optional("name"): cv.string,
                               vol.Optional("payload"): cv.string}),
    "delete_scene": vol.Schema(_SCENE),
    "refresh_scene_catalog": vol.Schema(_DEVICE),
}


async def async_handle_scene_service(hass: HomeAssistant, call: ServiceCall) -> dict:
    """Resolve the current entry at call time, never retain an unloaded coordinator."""
    data = call.data
    coordinator = hass.data.get(DOMAIN, {}).get(data["entry_id"])
    if coordinator is None or coordinator._stopping:
        raise HomeAssistantError("LEDVANCE config entry is not available")
    # Userless contexts are trusted internal HA automation calls.
    if call.context.user_id is not None:
        user = await hass.auth.async_get_user(call.context.user_id)
        if user is None or not user.is_active:
            raise HomeAssistantError("Scene operation not authorized")
        if call.service in ("apply_scene", "refresh_scene_catalog"):
            allowed = can_access_device(hass, user, data["entry_id"], data["device_id"], POLICY_CONTROL)
        else:
            allowed = can_manage_shared_scenes(hass, user, data["entry_id"], coordinator)
        if not allowed:
            raise HomeAssistantError("Scene operation not authorized")
    # Authorization lookup can yield while an entry unloads.
    if coordinator._stopping or hass.data.get(DOMAIN, {}).get(data["entry_id"]) is not coordinator:
        raise HomeAssistantError("LEDVANCE config entry is not available")
    storage = coordinator.scene_storage
    if storage is None:
        raise HomeAssistantError("Scene storage unavailable")
    service = call.service
    try:
        if service == "apply_scene":
            device_id = data["device_id"]
            scene_id = data["scene_id"]
            scene = resolve_scene(coordinator, device_id, scene_id)
            if scene is None:
                raise HomeAssistantError("Scene not found")
            await coordinator.async_apply_scene(device_id, scene.payload, scene_id=scene.id)
            return {"scene_id": scene.id}
        if service in ("create_scene", "import_scene"):
            scene = await storage.async_create(
                data["name"], data["payload"], imported=service == "import_scene"
            )
            result = asdict(scene)
        elif service == "update_scene":
            if not data["scene_id"].startswith("user:"):
                raise HomeAssistantError("Only user scenes are editable")
            scene = await storage.async_update(
                data["scene_id"], name=data.get("name"), payload=data.get("payload")
            )
            result = asdict(scene)
        elif service == "delete_scene":
            if not data["scene_id"].startswith("user:"):
                raise HomeAssistantError("Only user scenes are deletable")
            await storage.async_delete(data["scene_id"])
            result = {"scene_id": data["scene_id"]}
        elif service == "refresh_scene_catalog":
            imported = await coordinator.async_refresh_scene_catalog(data["device_id"])
            result = {"received": len(imported.presets), "errors": list(imported.errors),
                      "cached": bool(imported.presets and not imported.errors)}
        else:
            raise HomeAssistantError("Unknown scene action")
    except (ValueError, KeyError, OSError, RuntimeError) as exc:
        raise HomeAssistantError("Scene operation failed: " + str(exc)) from exc

    # Notify listeners without changing availability, DPS or poll scheduling.
    if not coordinator._stopping:
        coordinator.async_update_listeners()
    return result


@callback
def async_register_scene_services(hass: HomeAssistant) -> None:
    """Register once per domain, not once per account."""
    async def handle(call: ServiceCall) -> dict:
        return await async_handle_scene_service(hass, call)

    for name, schema in SCHEMAS.items():
        if not hass.services.has_service(DOMAIN, name):
            hass.services.async_register(DOMAIN, name, handle, schema=schema,
                                         supports_response=SupportsResponse.OPTIONAL)


@callback
def async_unregister_scene_services(hass: HomeAssistant) -> None:
    if hass.data.get(DOMAIN):
        return
    for name in SCHEMAS:
        if hass.services.has_service(DOMAIN, name):
            hass.services.async_remove(DOMAIN, name)
