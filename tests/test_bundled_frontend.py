"""E2d.B resource lifecycle, with no external network requests."""
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from copy import deepcopy

import pytest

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
        item = {"id": "new", "url": data["url"], "type": data["res_type"]}
        items.append(item)
        return item

    async def update(item_id, data):
        item = next(i for i in items if i["id"] == item_id)
        item.update(url=data["url"], type=data["res_type"])
        return item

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


@pytest.mark.parametrize("paths", [
    ["/hacsfiles/lovelace-ledvance-lights/"],
    ["/local/community/lovelace-ledvance-lights/"],
    ["/local/"],
    ["/hacsfiles/lovelace-ledvance-lights/", "/local/community/lovelace-ledvance-lights/", "/local/"],
])
async def test_legacy_and_foreign_resources_untouched(hass, paths):
    items = [
        {"id": str(i), "url": prefix + "lovelace-ledvance-lights.js?v=old", "type": "module"}
        for i, prefix in enumerate(paths)
    ]
    items += [
        {"id": "other", "url": "/local/other.js", "type": "module"},
        {"id": "remote", "url": "https://example.invalid" + CARD_PATH, "type": "module"},
    ]
    original = deepcopy(items)
    collection = setup_storage(hass, items)
    await async_register_card(hass)
    await async_register_card(hass)
    assert items == original + [{"id": "new", "url": CARD_URL, "type": "module"}]
    collection.async_create_item.assert_awaited_once()
    collection.async_update_item.assert_not_awaited()
    await async_remove_card(hass)
    assert items == original
    collection.async_delete_item.assert_awaited_once_with("new")


@pytest.mark.parametrize("url", [CARD_URL, CARD_PATH + "?v=old"])
async def test_existing_unowned_resource_is_not_adopted(hass, url):
    items = [{"id": "existing", "url": url, "type": "module"}]
    original = deepcopy(items)
    collection = setup_storage(hass, items)
    await async_register_card(hass)
    await async_remove_card(hass)
    assert items == original
    collection.async_create_item.assert_not_awaited()
    collection.async_update_item.assert_not_awaited()
    collection.async_delete_item.assert_not_awaited()


async def test_owned_resource_survives_reload_and_updates(hass, monkeypatch):
    from custom_components.hass_ledvance import frontend

    items = []
    collection = setup_storage(hass, items)
    await async_register_card(hass)
    new_url = CARD_PATH + "?v=next"
    monkeypatch.setattr(frontend, "CARD_URL", new_url)
    await async_register_card(hass)
    assert items == [{"id": "new", "url": new_url, "type": "module"}]
    collection.async_update_item.assert_awaited_once()
    await async_remove_card(hass)
    assert not items


@pytest.mark.parametrize("change", [
    {"url": "/local/other.js"}, {"url": CARD_PATH + "?v=manual"}, {"type": "css"},
])
async def test_user_changed_owned_item_is_protected(hass, change):
    items = []
    collection = setup_storage(hass, items)
    await async_register_card(hass)
    items[0].update(change)
    original = deepcopy(items[0])
    # Removal must not touch the changed item, even if its ID was recorded.
    await async_remove_card(hass)
    assert items == [original]
    collection.async_delete_item.assert_not_awaited()


async def test_invalid_ownership_record_is_not_adopted(hass):
    from custom_components.hass_ledvance.frontend import _owner_store

    items = [{"id": "existing", "url": CARD_URL, "type": "module"}]
    collection = setup_storage(hass, items)
    await _owner_store(hass).async_save({"resource_id": "existing", "url": "/local/other.js"})
    await async_register_card(hass)
    await async_remove_card(hass)
    assert len(items) == 1
    collection.async_delete_item.assert_not_awaited()
    collection.async_update_item.assert_not_awaited()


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
