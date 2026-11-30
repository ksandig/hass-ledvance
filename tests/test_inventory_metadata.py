"""Manual inventory synchronization must not overwrite live device state."""
from dataclasses import replace

import pytest

from custom_components.hass_ledvance.api import DeviceInfo
from custom_components.hass_ledvance.const import MODE_CLOUD_ONLY, MODE_HYBRID, MODE_LAN_ONLY
from custom_components.hass_ledvance.coordinator import (
    CoordinatorDeviceData,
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
