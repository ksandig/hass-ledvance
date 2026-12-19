"""Serve the verified bundled dashboard card and manage its resource."""
from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from urllib.parse import urlsplit

from homeassistant.components.http import StaticPathConfig
from homeassistant.components.lovelace.const import LOVELACE_DATA
from homeassistant.components.lovelace.resources import ResourceStorageCollection
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)
CARD_FILE = "lovelace-ledvance-lights.js"
CARD_PATH = f"/{DOMAIN}/{CARD_FILE}"
CARD_SHA256 = "f3475953a9c3d8ab1a0889ff5df4cdd40011c8ae174af8dfb032fd5e32692c9a"
CARD_URL = f"{CARD_PATH}?v={CARD_SHA256[:16]}"
LEGACY_PATHS = frozenset({
    f"/hacsfiles/lovelace-ledvance-lights/{CARD_FILE}",
    f"/local/community/lovelace-ledvance-lights/{CARD_FILE}",
    f"/local/{CARD_FILE}",
})
_STATE = f"{DOMAIN}_frontend"


def _path(url: str) -> str:
    parsed = urlsplit(url)
    return parsed.path if not parsed.scheme and not parsed.netloc else ""


def _owner_store(hass: HomeAssistant) -> Store:
    return Store(hass, 1, f"{DOMAIN}.frontend_resource", private=True)


async def _owned_item(store: Store, items: list[dict]) -> dict | None:
    """Only trust a recorded ID with the exact last-written URL and type."""
    try:
        record = await store.async_load()
    except Exception:
        _LOGGER.warning("Dashboard resource ownership unavailable; existing resources protected")
        return None
    if not isinstance(record, dict):
        return None
    resource_id = record.get("resource_id")
    url = record.get("url")
    if not isinstance(resource_id, str) or not isinstance(url, str) or _path(url) != CARD_PATH:
        return None
    return next(
        (item for item in items if item.get("id") == resource_id
         and item.get("url") == url and item.get("type") == "module"),
        None,
    )


async def _save_owner(store: Store, item: dict) -> None:
    await store.async_save({"resource_id": item["id"], "url": item["url"]})


async def async_register_card(hass: HomeAssistant) -> None:
    """Register one exact static file, then reconcile dashboard resources."""
    state = hass.data.setdefault(_STATE, {"lock": asyncio.Lock(), "served": False})
    async with state["lock"]:
        lovelace = hass.data.get(LOVELACE_DATA)
        if lovelace is None or hass.http is None:
            return
        if not state["served"]:
            file = Path(__file__).parent / "www" / CARD_FILE
            if not await hass.async_add_executor_job(file.is_file):
                _LOGGER.error("Bundled LEDVANCE card is missing; existing resources unchanged")
                return
            await hass.http.async_register_static_paths([
                StaticPathConfig(CARD_PATH, str(file), False)
            ])
            state["served"] = True
        resources = lovelace.resources
        await resources.async_get_info()
        if not isinstance(resources, ResourceStorageCollection):
            if not any(item.get("url") == CARD_URL for item in resources.async_items()):
                _LOGGER.warning("YAML resources: configure %s as the sole LEDVANCE module", CARD_URL)
            return
        items = list(resources.async_items())
        if not state.get("legacy_warned") and any(
            _path(item.get("url", "")) in LEGACY_PATHS for item in items
        ):
            _LOGGER.warning(
                "Legacy LEDVANCE dashboard resource detected; uninstall the standalone "
                "card through HACS or remove its manual registration. Existing resources unchanged"
            )
            state["legacy_warned"] = True
        await _async_reconcile(resources, _owner_store(hass))


async def _async_reconcile(resources: ResourceStorageCollection, store: Store) -> None:
    """Register our module without adopting or rewriting foreign resources."""
    items = list(resources.async_items())
    owned = await _owned_item(store, items)
    matches = [item for item in items if _path(item.get("url", "")) == CARD_PATH]
    if owned is not None:
        if owned["url"] != CARD_URL:
            updated = await resources.async_update_item(
                owned["id"], {"url": CARD_URL, "res_type": "module"}
            )
            await _save_owner(store, updated)
        return
    if matches:
        if not any(item.get("url") == CARD_URL and item.get("type") == "module"
                   for item in matches):
            _LOGGER.warning(
                "Existing LEDVANCE dashboard resource is not managed by the integration; "
                "configure %s as type module manually", CARD_URL
            )
        return
    created = await resources.async_create_item({"url": CARD_URL, "res_type": "module"})
    await _save_owner(store, created)


async def async_remove_card(hass: HomeAssistant) -> None:
    """Remove only the proven owned resource when the last account is removed."""
    state = hass.data.setdefault(_STATE, {"lock": asyncio.Lock(), "served": False})
    async with state["lock"]:
        lovelace = hass.data.get(LOVELACE_DATA)
        if lovelace is None or not isinstance(lovelace.resources, ResourceStorageCollection):
            return
        resources = lovelace.resources
        await resources.async_get_info()
        store = _owner_store(hass)
        owned = await _owned_item(store, list(resources.async_items()))
        if owned is not None:
            await resources.async_delete_item(owned["id"])
            await store.async_remove()
