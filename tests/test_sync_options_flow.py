"""Tests for the explicit device synchronization options flow."""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant import data_entry_flow
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.hass_ledvance.const import (
    CONF_CONNECTION_MODE, CONF_REGION, DOMAIN, MODE_LAN_ONLY,
)
from custom_components.hass_ledvance.exceptions import CannotConnect


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Enable custom integrations."""


@pytest.fixture
def entry(hass):
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_EMAIL: "test@example.invalid", CONF_PASSWORD: "test", CONF_REGION: "EU"},
        options={CONF_CONNECTION_MODE: MODE_LAN_ONLY},
    )
    entry.add_to_hass(hass)
    entry.runtime_data = MagicMock()
    entry.runtime_data.async_sync_device_inventory = AsyncMock(
        return_value={"added": 1, "refreshed": 2, "retained": 3}
    )
    return entry


async def _open_sync(hass, entry):
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] == data_entry_flow.FlowResultType.MENU
    assert result["menu_options"] == ["operating_mode", "sync_devices"]
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={"next_step_id": "sync_devices"}
    )
    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "sync_devices"
    entry.runtime_data.async_sync_device_inventory.assert_not_awaited()
    return result


async def test_sync_requires_confirmation_and_preserves_mode(hass, entry):
    result = await _open_sync(hass, entry)
    with patch("homeassistant.config_entries.ConfigEntries.async_reload",
               new_callable=AsyncMock, return_value=True) as reload:
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], user_input={}
        )
    assert result["type"] == data_entry_flow.FlowResultType.ABORT
    assert result["reason"] == "sync_complete"
    assert result["description_placeholders"] == {
        "added": "1", "refreshed": "2", "retained": "3",
    }
    entry.runtime_data.async_sync_device_inventory.assert_awaited_once()
    reload.assert_awaited_once_with(entry.entry_id)
    assert entry.options == {CONF_CONNECTION_MODE: MODE_LAN_ONLY}


async def test_sync_cloud_failure_does_not_reload(hass, entry):
    result = await _open_sync(hass, entry)
    entry.runtime_data.async_sync_device_inventory.side_effect = CannotConnect("test")
    with patch("homeassistant.config_entries.ConfigEntries.async_reload",
               new_callable=AsyncMock) as reload:
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], user_input={}
        )
    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["errors"] == {"base": "sync_cannot_connect"}
    reload.assert_not_awaited()


async def test_reload_failure_is_distinguished_from_sync_failure(hass, entry):
    result = await _open_sync(hass, entry)
    with patch("homeassistant.config_entries.ConfigEntries.async_reload",
               new_callable=AsyncMock, return_value=False):
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], user_input={}
        )
    assert result["type"] == data_entry_flow.FlowResultType.ABORT
    assert result["reason"] == "sync_reload_failed"
    assert entry.options == {CONF_CONNECTION_MODE: MODE_LAN_ONLY}


async def test_operating_mode_menu_does_not_contact_cloud(hass, entry):
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={"next_step_id": "operating_mode"}
    )
    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "operating_mode"
    entry.runtime_data.async_sync_device_inventory.assert_not_awaited()
