"""E3c.2e: combined 0.5.3 dashboard and music entry lifecycle."""
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD

from custom_components import hass_ledvance as integration
from custom_components.hass_ledvance.const import CONF_REGION, DOMAIN
from custom_components.hass_ledvance.frontend import CARD_URL
from custom_components.hass_ledvance.music_lifecycle import MUSIC_DATA
from tests.test_bundled_frontend import setup_storage


@pytest.mark.parametrize("card_failure", [False, True])
async def test_combined_entry_lifecycle(hass, monkeypatch, card_failure):
    """Both features survive reload; a dashboard failure cannot disable music."""
    entry = SimpleNamespace(
        entry_id="entry", data={CONF_EMAIL: "test@example.invalid",
                                CONF_PASSWORD: "unused", CONF_REGION: "EU"},
        options={}, runtime_data=None,
    )
    coordinator = Mock()
    coordinator.async_load_device_cache = AsyncMock()
    coordinator.async_load_scene_storage = AsyncMock()
    coordinator.async_config_entry_first_refresh = AsyncMock()
    coordinator.async_shutdown = AsyncMock()
    monkeypatch.setattr(integration, "TuyaAPI", Mock())
    monkeypatch.setattr(integration, "LedvanceTuyaCoordinator", Mock(return_value=coordinator))
    monkeypatch.setattr(type(hass.config_entries), "async_forward_entry_setups", AsyncMock())
    monkeypatch.setattr(type(hass.config_entries), "async_unload_platforms", AsyncMock(return_value=True))
    legacy = {"id": "legacy", "url": "/local/lovelace-ledvance-lights.js", "type": "module"}
    items = [legacy.copy()]
    collection = setup_storage(hass, items)
    if card_failure:
        hass.http.async_register_static_paths.side_effect = OSError("test failure")

    try:
        assert await integration.async_setup_entry(hass, entry)
        lifecycle = hass.data[MUSIC_DATA]
        runtime = lifecycle.get(entry.entry_id)
        assert runtime is not None and runtime.counts == (0, 0, 0)
        assert lifecycle.recovery_enabled
        assert entry.runtime_data is coordinator
        assert hass.services.has_service(DOMAIN, "apply_scene")
        expected = [legacy] if card_failure else [legacy, {"id": "new", "url": CARD_URL, "type": "module"}]
        assert items == expected

        async def shutdown():
            assert lifecycle.get(entry.entry_id) is None

        coordinator.async_shutdown.side_effect = shutdown
        assert await integration.async_unload_entry(hass, entry)
        assert items == expected  # Unloading is not deleting the account.
        assert await integration.async_setup_entry(hass, entry)
        replacement = lifecycle.get(entry.entry_id)
        assert replacement is not None and replacement is not runtime
        assert replacement.counts == (0, 0, 0)
        assert items == expected
        assert await integration.async_unload_entry(hass, entry)
        # Other accounts protect the shared resource; the final removal only
        # deletes the resource this integration actually created.
        entries = Mock(return_value=[SimpleNamespace(entry_id="other")])
        monkeypatch.setattr(type(hass.config_entries), "async_entries", entries)
        await integration.async_remove_entry(hass, entry)
        assert items == expected
        entries.return_value = []
        await integration.async_remove_entry(hass, entry)
        assert items == [legacy]
        collection.async_update_item.assert_not_awaited()
        if card_failure:
            collection.async_delete_item.assert_not_awaited()
        else:
            collection.async_create_item.assert_awaited_once()
            collection.async_delete_item.assert_awaited_once_with("new")
    finally:
        if MUSIC_DATA in hass.data:
            await hass.data[MUSIC_DATA].close()
