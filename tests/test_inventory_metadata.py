"""Manual inventory synchronization must not overwrite live device state."""
import asyncio
from dataclasses import replace
from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.exceptions import HomeAssistantError

from custom_components.hass_ledvance.api import DeviceInfo
from custom_components.hass_ledvance.exceptions import CannotConnect
from custom_components.hass_ledvance.const import MODE_CLOUD_ONLY, MODE_HYBRID, MODE_LAN_ONLY
from custom_components.hass_ledvance.coordinator import (
    CoordinatorDeviceData,
    LedvanceTuyaCoordinator,
    merge_inventory_metadata,
)

SCHEMA = [
    {"id": 20, "code": "switch_led", "type": "Boolean", "mode": "rw"},
    {"id": 21, "code": "work_mode", "type": "Enum", "mode": "rw"},
]


def _cloud(key="one", **changes):
    return replace(
        DeviceInfo(
            dev_id=key, gateway_id=key, name="Cloud light", product_id="test-product",
            is_online=True, local_key="new-key", mac="", schema=SCHEMA,
            dps={"20": False}, ip="203.0.113.1", version="9.9", fw_version="2",
        ),
        **changes,
    )


def _known(key="one"):
    return CoordinatorDeviceData(
        device_id=key, gateway_id=key, name="Old name", product_id="test-product",
        device_type="light", schema=SCHEMA, dps_map={"switch_led": "20", "work_mode": "21"},
        dps={"20": True}, local_key="old-key", mac="00:11:22:33:44:55",
        is_online=True, lan_ip="192.0.2.10", version="3.3",
        lan_reachable=True, dps_seen={"20": 12.0},
    )


@pytest.mark.parametrize("mode", [MODE_LAN_ONLY, MODE_HYBRID, MODE_CLOUD_ONLY])
def test_refresh_metadata_without_importing_live_state(mode):
    old = _known()
    result = merge_inventory_metadata({"one": old}, {"one": _cloud()}, mode=mode)
    updated = result["one"]
    assert updated.device_id == old.device_id
    assert updated.name == "Cloud light"
    assert updated.local_key == "new-key"
    assert updated.lan_ip == old.lan_ip
    assert updated.version == "3.3"
    assert updated.mac == old.mac
    assert updated.fw_version == "2"
    assert updated.dps == {}
    assert not updated.is_online and not updated.lan_reachable
    assert updated.dps_seen == {}
    assert old.dps == {"20": True}
    assert old.is_online and old.lan_reachable
    assert old.local_key == "old-key"


def test_new_device_and_missing_device_are_preserved():
    known = {"one": _known(), "missing": _known("missing")}
    result = merge_inventory_metadata(
        known, {"one": _cloud(), "new": _cloud("new")}, mode=MODE_LAN_ONLY
    )
    assert set(result) == {"one", "missing", "new"}
    assert result["missing"].local_key == known["missing"].local_key
    assert result["missing"].lan_ip == known["missing"].lan_ip
    assert result["missing"].dps == {}
    assert result["new"].local_key == "new-key"
    assert result["new"].device_type == "light"
    assert result["new"].dps_map["switch_led"] == "20"
    assert result["new"].lan_ip is None
    assert result["new"].version is None
    assert set(known) == {"one", "missing"}


def test_empty_inventory_keeps_known_devices():
    known = {"one": _known()}
    result = merge_inventory_metadata(known, {}, mode=MODE_LAN_ONLY)
    assert set(result) == {"one"}
    assert result["one"].local_key == known["one"].local_key


def test_empty_cloud_key_cannot_erase_working_local_key():
    result = merge_inventory_metadata(
        {"one": _known()}, {"one": _cloud(local_key="")}, mode=MODE_LAN_ONLY
    )
    assert result["one"].local_key == "old-key"


def test_new_device_without_key_is_rejected_in_lan_only():
    with pytest.raises(ValueError, match="Local key"):
        merge_inventory_metadata({}, {"new": _cloud("new", local_key="")}, mode=MODE_LAN_ONLY)


@pytest.mark.parametrize("mode", [MODE_HYBRID, MODE_CLOUD_ONLY])
def test_cloud_capable_modes_accept_device_without_local_key(mode):
    result = merge_inventory_metadata({}, {"new": _cloud("new", local_key="")}, mode=mode)
    assert result["new"].local_key == ""


@pytest.mark.parametrize("invalid", [
    _cloud("other"), _cloud(name=""), _cloud(gateway_id=""),
    _cloud(schema=[]), _cloud(schema=[None]), _cloud(schema=[{"id": 20}]),
])
def test_invalid_metadata_aborts_without_changing_original(invalid):
    original = _known()
    known = {"one": original}
    with pytest.raises(ValueError):
        merge_inventory_metadata(
            known, {"new": _cloud("new"), "one": invalid}, mode=MODE_LAN_ONLY
        )
    assert known == {"one": original}
    assert original.local_key == "old-key"
    assert original.dps == {"20": True}


def test_changed_schema_rebuilds_dps_mapping():
    schema = [{"id": 7, "code": "switch", "type": "Boolean", "mode": "rw"}]
    result = merge_inventory_metadata(
        {"one": _known()}, {"one": _cloud(schema=schema)}, mode=MODE_HYBRID
    )
    assert result["one"].dps_map == {"switch": "7"}
    assert result["one"].device_type == "switch"


@pytest.fixture
def sync_coordinator(hass):
    api = MagicMock()
    api.rate_limit_events = 0
    coordinator = LedvanceTuyaCoordinator(hass, api, "test-entry", mode=MODE_LAN_ONLY)
    coordinator.data = {"one": _known(), "missing": _known("missing")}
    coordinator._saved_devices = dict(coordinator.data)
    coordinator._startup_pending = False
    coordinator._store = MagicMock()
    coordinator._store.async_save = AsyncMock()
    return coordinator


async def test_manual_sync_saves_metadata_without_publishing_live_state(sync_coordinator):
    c = sync_coordinator
    c.api.device_inventory.return_value = {"one": _cloud(), "new": _cloud("new")}
    old_data = c.data
    result = await c.async_sync_device_inventory()
    assert result == {"added": 1, "refreshed": 1, "retained": 1}
    c.api.device_inventory.assert_called_once_with()
    c._store.async_save.assert_awaited_once()
    payload = c._store.async_save.await_args.args[0]["devices"]
    assert set(payload) == {"one", "new", "missing"}
    assert payload["one"]["local_key"] == "new-key"
    assert payload["one"]["dps"] == {}
    assert payload["one"]["is_online"] is False
    assert "dps_seen" not in payload["one"]
    assert c.data is old_data
    assert c.data["one"].local_key == "old-key"
    assert c.mode == MODE_LAN_ONLY
    assert c._sync_pending_reload


async def test_stale_cache_write_cannot_overwrite_staged_inventory(sync_coordinator):
    c = sync_coordinator
    c.api.device_inventory.return_value = {"new": _cloud("new")}
    await c.async_sync_device_inventory()
    assert not await c._async_save_device_cache(c.data)
    assert await c._async_update_data() is c.data
    c._store.async_save.assert_awaited_once()
    with pytest.raises(HomeAssistantError):
        await c.async_sync_device_inventory()
    c.api.device_inventory.assert_called_once_with()


async def test_failed_inventory_leaves_cache_untouched(sync_coordinator):
    c = sync_coordinator
    old_saved = c._saved_devices
    c.api.device_inventory.side_effect = CannotConnect("test")
    with pytest.raises(CannotConnect):
        await c.async_sync_device_inventory()
    assert c._saved_devices is old_saved
    assert not c._sync_pending_reload
    c._store.async_save.assert_not_awaited()


async def test_invalid_metadata_does_not_write_cache(sync_coordinator):
    c = sync_coordinator
    c.api.device_inventory.return_value = {"one": _cloud(schema=[])}
    with pytest.raises(ValueError):
        await c.async_sync_device_inventory()
    assert not c._sync_pending_reload
    c._store.async_save.assert_not_awaited()


async def test_storage_failure_leaves_previous_inventory_active(sync_coordinator):
    c = sync_coordinator
    old_saved = c._saved_devices
    old_data = c.data
    c.api.device_inventory.return_value = {"new": _cloud("new")}
    c._store.async_save.side_effect = OSError("test")
    with pytest.raises(HomeAssistantError):
        await c.async_sync_device_inventory()
    assert c.data is old_data
    assert c._saved_devices is old_saved
    assert not c._sync_pending_reload
    assert c._saved_payload is None


async def test_lan_only_periodic_update_never_fetches_inventory(sync_coordinator):
    c = sync_coordinator
    assert await c._async_update_data() is c.data
    c.api.device_inventory.assert_not_called()
    c._store.async_save.assert_not_awaited()


async def test_stopping_integration_rejects_explicit_sync(sync_coordinator):
    c = sync_coordinator
    c._stopping = True
    with pytest.raises(HomeAssistantError):
        await c.async_sync_device_inventory()
    c.api.device_inventory.assert_not_called()


async def test_concurrent_refresh_and_cache_write_cannot_replace_manual_inventory(sync_coordinator):
    c = sync_coordinator
    c.mode = MODE_HYBRID
    c.api.device_inventory.return_value = {"new": _cloud("new")}
    started = asyncio.Event()
    release = asyncio.Event()

    async def slow_save(payload):
        started.set()
        await release.wait()

    c._store.async_save.side_effect = slow_save
    sync = asyncio.create_task(c.async_sync_device_inventory())
    tasks = [sync]
    try:
        await asyncio.wait_for(started.wait(), timeout=5)
        stale_write = asyncio.create_task(c._async_save_device_cache(c.data))
        refresh = asyncio.create_task(c._async_update_data())
        tasks.extend([stale_write, refresh])
        await asyncio.sleep(0)
        assert not stale_write.done()
        assert not refresh.done()
        release.set()
        result, write_result, refreshed_data = await asyncio.wait_for(
            asyncio.gather(*tasks), timeout=5
        )
        assert result == {"added": 1, "refreshed": 0, "retained": 2}
        assert write_result is False
        assert refreshed_data is c.data
        assert set(c._saved_devices) == {"one", "missing", "new"}
        c._store.async_save.assert_awaited_once()
        c.api.device_inventory.assert_called_once_with()
        c.api.groups.assert_not_called()
    finally:
        release.set()
        await asyncio.gather(*tasks, return_exceptions=True)


@pytest.mark.parametrize("mode", [MODE_LAN_ONLY, MODE_HYBRID, MODE_CLOUD_ONLY])
async def test_synchronized_metadata_survives_coordinator_recreation(sync_coordinator, mode):
    c = sync_coordinator
    c.mode = mode
    c.api.device_inventory.return_value = {"one": _cloud(), "new": _cloud("new")}
    await c.async_sync_device_inventory()
    payload = c._store.async_save.await_args.args[0]
    restored = LedvanceTuyaCoordinator(c.hass, c.api, "test-entry", mode=mode)
    restored._store = MagicMock()
    restored._store.async_load = AsyncMock(return_value=payload)
    await restored.async_load_device_cache()
    assert set(restored._saved_devices) == {"one", "missing", "new"}
    assert restored._saved_devices["one"].local_key == "new-key"
    assert restored._saved_devices["one"].lan_ip == c.data["one"].lan_ip
    assert restored._saved_devices["one"].version == c.data["one"].version
    assert all(not dev.is_online and dev.dps == {} for dev in restored._saved_devices.values())
    assert restored.mode == mode
    assert not restored._sync_pending_reload
    c.api.device_inventory.assert_called_once_with()
