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

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)
CARD_FILE = "lovelace-ledvance-lights.js"
CARD_PATH = f"/{DOMAIN}/{CARD_FILE}"
CARD_SHA256 = "dea278671cbfabb1b71bb616f82268ff5b8a80cb4008edc78009536d04b7d3f8"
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


def _known(item: dict) -> bool:
    return _path(item.get("url", "")) in LEGACY_PATHS | {CARD_PATH}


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
        await _async_reconcile(resources)


async def _async_reconcile(resources: ResourceStorageCollection) -> None:
    """Migrate only known local card paths; preserve unrelated resource IDs."""
    matches = [item for item in resources.async_items() if _known(item)]
    if not matches:
        await resources.async_create_item({"url": CARD_URL, "res_type": "module"})
        return
    keep = next((item for item in matches if _path(item["url"]) == CARD_PATH), matches[0])
    if keep["url"] != CARD_URL or keep.get("type") != "module":
        await resources.async_update_item(keep["id"], {"url": CARD_URL, "res_type": "module"})
    for item in matches:
        if item["id"] != keep["id"]:
            await resources.async_delete_item(item["id"])


async def async_remove_card(hass: HomeAssistant) -> None:
    """Remove only the bundled resource, on permanent removal of the last entry."""
    state = hass.data.setdefault(_STATE, {"lock": asyncio.Lock(), "served": False})
    async with state["lock"]:
        lovelace = hass.data.get(LOVELACE_DATA)
        if lovelace is None or not isinstance(lovelace.resources, ResourceStorageCollection):
            return
        resources = lovelace.resources
        await resources.async_get_info()
        for item in list(resources.async_items()):
            if _path(item.get("url", "")) == CARD_PATH:
                await resources.async_delete_item(item["id"])
