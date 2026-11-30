"""Verify entity permission checks and fail-closed shared library access."""
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
from homeassistant.auth.permissions.const import POLICY_READ, POLICY_CONTROL
from custom_components.hass_ledvance.scene_permissions import (
    can_access_device, can_manage_shared_scenes,
)


@pytest.mark.asyncio
async def test_entity_permissions(hass):
    user = SimpleNamespace(is_admin=False, permissions=Mock())
    user.permissions.check_entity.side_effect = lambda entity, policy: (
        entity == "light.allowed" and policy == POLICY_READ
    )
    with patch("custom_components.hass_ledvance.scene_permissions.entity_id_for",
               side_effect=lambda hass, entry, dev: {"a": "light.allowed"}.get(dev)):
        assert can_access_device(hass, user, "entry", "a", POLICY_READ)
        assert not can_access_device(hass, user, "entry", "a", POLICY_CONTROL)
        assert not can_access_device(hass, user, "entry", "missing", POLICY_READ)


@pytest.mark.asyncio
async def test_shared_library_requires_all_lights(hass):
    user = SimpleNamespace(is_admin=False, permissions=Mock())
    user.permissions.check_entity.side_effect = lambda entity, policy: entity == "light.a"
    light = SimpleNamespace(device_type="light")
    switch = SimpleNamespace(device_type="switch")
    coordinator = SimpleNamespace(data={"a": light, "b": light, "s": switch})
    with patch("custom_components.hass_ledvance.scene_permissions.entity_id_for",
               side_effect=lambda hass, entry, dev: f"light.{dev}"):
        assert not can_manage_shared_scenes(hass, user, "entry", coordinator)
        del coordinator.data["b"]
        assert can_manage_shared_scenes(hass, user, "entry", coordinator)
        del coordinator.data["a"]
        assert not can_manage_shared_scenes(hass, user, "entry", coordinator)
