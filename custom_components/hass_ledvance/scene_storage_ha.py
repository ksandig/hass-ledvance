"""Home Assistant persistence adapter for the scene engine."""
from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import DOMAIN
from .scene_storage import SceneStorage


def create_scene_storage(hass: HomeAssistant, entry_id: str) -> SceneStorage:
    """Create an independent store; caller must await async_load before use."""
    return SceneStorage(Store(hass, 1, f"{DOMAIN}.{entry_id}.scenes", private=True))
