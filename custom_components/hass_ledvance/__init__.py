"""Ledvance / Tuya Home Assistant integration."""
from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.typing import ConfigType

from .api import TuyaAPI
from .const import (CONF_REGION, DOMAIN, PLATFORMS, REGIONS,
                    CONF_CONNECTION_MODE, MODE_HYBRID, CONF_CLOUD_POLL_INTERVAL)
from .coordinator import LedvanceTuyaCoordinator
from .frontend import async_register_card, async_remove_card
from .music_connection import close_entry
from .music_websocket import register_music
from .music_lifecycle import async_music_entry_setup, async_music_entry_unload, async_music_startup
from .scene_services import async_register_scene_services, async_unregister_scene_services
from .scene_websocket import async_register_scene_websocket

_LOGGER = logging.getLogger(__name__)
_CONF_SID = "_sid"
_CONF_REFRESH_TOKEN = "_refresh_token"
_CONF_REAUTH_REQUIRED = "_reauth_required"
LedvanceTuyaConfigEntry = ConfigEntry[LedvanceTuyaCoordinator]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the domain WebSocket API once per HA lifetime."""
    async_register_scene_websocket(hass)
    register_music(hass)
    from .music_testbridge import register
    register(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: LedvanceTuyaConfigEntry) -> bool:
    """Set up Ledvance/Tuya from a config entry."""
    region_cfg = REGIONS[entry.data[CONF_REGION]]

    original_password = entry.data[CONF_PASSWORD]

    @callback
    def _save_tokens(new_sid: str, new_refresh: str) -> None:
        if api.auth_rejected or entry.data[CONF_PASSWORD] != original_password:
            return
        hass.config_entries.async_update_entry(
            entry, data={**entry.data, _CONF_SID: new_sid, _CONF_REFRESH_TOKEN: new_refresh}
        )

    def _persist_tokens(new_sid: str, new_refresh: str) -> None:
        hass.loop.call_soon_threadsafe(_save_tokens, new_sid, new_refresh)
        _LOGGER.debug("Persisted new SID and refresh token")

    api = TuyaAPI(
        email=entry.data[CONF_EMAIL],
        password=entry.data[CONF_PASSWORD],
        endpoint=region_cfg["endpoint"],
        country_code=region_cfg["country_code"],
        on_tokens_updated=_persist_tokens,
    )
    @callback
    def _start_reauth() -> None:
        if entry.data[CONF_PASSWORD] != original_password:
            return
        data = dict(entry.data)
        data.pop(_CONF_SID, None)
        data.pop(_CONF_REFRESH_TOKEN, None)
        data[_CONF_REAUTH_REQUIRED] = True
        hass.config_entries.async_update_entry(entry, data=data)
        entry.async_start_reauth(hass)

    api.on_auth_rejected = lambda: hass.loop.call_soon_threadsafe(_start_reauth)
    cached_sid = entry.data.get(_CONF_SID)
    api.refresh_token = entry.data.get(_CONF_REFRESH_TOKEN, "")
    if cached_sid:
        api.sid = cached_sid
        _LOGGER.debug("Restored cached SID")

    # Authentication is attempted by the coordinator, allowing cached LAN startup.
    coordinator = LedvanceTuyaCoordinator(
        hass, api, entry.entry_id,
        mode=entry.options.get(CONF_CONNECTION_MODE, MODE_HYBRID),
        cloud_poll_interval=entry.options.get(CONF_CLOUD_POLL_INTERVAL),
    )
    await coordinator.async_load_device_cache()
    await coordinator.async_load_scene_storage(entry.entry_id)
    if entry.data.get(_CONF_REAUTH_REQUIRED):
        api.auth_rejected = True
        api.sid = None
        api.refresh_token = ""
        if coordinator.mode != "lan_only":
            entry.async_start_reauth(hass)
    try:
        await coordinator.async_config_entry_first_refresh()
    except Exception as exc:
        if api.auth_rejected:
            raise ConfigEntryAuthFailed("Reauthentication required") from exc
        raise

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    entry.runtime_data = coordinator
    await async_music_startup(hass)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    async_register_scene_services(hass)
    async_music_entry_setup(hass, entry.entry_id)
    try:
        await async_register_card(hass)
    except Exception as exc:
        _LOGGER.warning("Dashboard card registration failed (%s); device control remains available", type(exc).__name__)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: LedvanceTuyaConfigEntry) -> bool:
    """Unload a config entry."""
    await close_entry(hass, entry.entry_id)
    await async_music_entry_unload(hass, entry.entry_id)
    coordinator = hass.data[DOMAIN].get(entry.entry_id)
    if coordinator:
        await coordinator.async_shutdown()
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        hass.data[DOMAIN].pop(entry.entry_id, None)
        async_unregister_scene_services(hass)
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: LedvanceTuyaConfigEntry) -> None:
    """Remove the shared resource only when the final account is deleted."""
    if any(other.entry_id != entry.entry_id
           for other in hass.config_entries.async_entries(DOMAIN)):
        return
    try:
        await async_remove_card(hass)
    except Exception as exc:
        _LOGGER.warning("Dashboard resource removal failed (%s)", type(exc).__name__)
