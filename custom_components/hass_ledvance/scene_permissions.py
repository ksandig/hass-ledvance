"""Respect Home Assistant entity permissions for custom scene APIs."""
from homeassistant.auth.permissions.const import POLICY_CONTROL
from homeassistant.helpers import entity_registry as er


def entity_id_for(hass, entry_id, device_id):
    return er.async_get(hass).async_get_entity_id(
        "light", "hass_ledvance", f"{entry_id}_{device_id}"
    )


def can_access_device(hass, user, entry_id, device_id, policy):
    if user.is_admin:
        return True
    entity_id = entity_id_for(hass, entry_id, device_id)
    return bool(entity_id and user.permissions.check_entity(entity_id, policy))


def can_manage_shared_scenes(hass, user, entry_id, coordinator):
    """User scenes are shared across lights in an entry; require all controls."""
    if user.is_admin:
        return True
    lights = [device_id for device_id, device in (coordinator.data or {}).items()
              if device.device_type == "light"]
    return bool(lights) and all(
        can_access_device(hass, user, entry_id, device_id, POLICY_CONTROL)
        for device_id in lights
    )
