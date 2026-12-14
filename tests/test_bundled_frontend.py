"""E2d.B resource lifecycle, with no external network requests."""
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

from homeassistant.components.lovelace.const import LOVELACE_DATA
from homeassistant.components.lovelace.resources import ResourceStorageCollection, ResourceYAMLCollection

from custom_components.hass_ledvance.frontend import (
    CARD_PATH, CARD_URL, async_register_card, async_remove_card,
)


def setup_storage(hass, items):
    collection = Mock(spec=ResourceStorageCollection)
    collection.async_get_info = AsyncMock()
    collection.async_items.return_value = items

    async def create(data):
        items.append({"id": "new", "url": data["url"], "type": data["res_type"]})

    async def update(item_id, data):
        item = next(i for i in items if i["id"] == item_id)
        item.update(url=data["url"], type=data["res_type"])

    async def delete(item_id):
        items[:] = [item for item in items if item["id"] != item_id]

    collection.async_create_item = AsyncMock(side_effect=create)
    collection.async_update_item = AsyncMock(side_effect=update)
    collection.async_delete_item = AsyncMock(side_effect=delete)
    hass.data[LOVELACE_DATA] = SimpleNamespace(resources=collection)
    hass.http = SimpleNamespace(async_register_static_paths=AsyncMock())
    return collection


async def test_fresh_setup_and_reload(hass):
    items = []
    collection = setup_storage(hass, items)
    await async_register_card(hass)
    await async_register_card(hass)
    assert items == [{"id": "new", "url": CARD_URL, "type": "module"}]
    collection.async_create_item.assert_awaited_once()
    hass.http.async_register_static_paths.assert_awaited_once()
    route = hass.http.async_register_static_paths.call_args.args[0][0]
    assert route.url_path == CARD_PATH
    assert route.cache_headers is False


async def test_migrate_known_paths_keep_unrelated(hass):
    unrelated = {"id": "other", "url": "/local/other.js", "type": "module"}
    remote = {"id": "remote", "url": "https://example.invalid/local/lovelace-ledvance-lights.js", "type": "module"}
    items = [
        {"id": "legacy", "url": "/hacsfiles/lovelace-ledvance-lights/lovelace-ledvance-lights.js?v=1", "type": "module"},
        {"id": "duplicate", "url": "/local/lovelace-ledvance-lights.js", "type": "module"},
        unrelated, remote,
    ]
    collection = setup_storage(hass, items)
    await async_register_card(hass)
    assert items == [{"id": "legacy", "url": CARD_URL, "type": "module"}, unrelated, remote]
    collection.async_create_item.assert_not_awaited()
    await async_register_card(hass)
    collection.async_update_item.assert_awaited_once()
    await async_remove_card(hass)
    assert items == [unrelated, remote]


async def test_existing_bundled_resource_updates_cache_key(hass):
    items = [{"id": "existing", "url": CARD_PATH + "?v=old", "type": "module"}]
    collection = setup_storage(hass, items)
    await async_register_card(hass)
    assert items == [{"id": "existing", "url": CARD_URL, "type": "module"}]
    collection.async_create_item.assert_not_awaited()


async def test_yaml_not_mutated(hass):
    items = [{"url": "/local/lovelace-ledvance-lights.js", "type": "module"}]
    collection = ResourceYAMLCollection(items)
    hass.data[LOVELACE_DATA] = SimpleNamespace(resources=collection)
    hass.http = SimpleNamespace(async_register_static_paths=AsyncMock())
    await async_register_card(hass)
    await async_remove_card(hass)
    assert items == [{"url": "/local/lovelace-ledvance-lights.js", "type": "module"}]
    hass.http.async_register_static_paths.assert_awaited_once()


async def test_headless_setup(hass):
    await async_register_card(hass)
    await async_remove_card(hass)
