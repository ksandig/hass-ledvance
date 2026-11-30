"""Device registry metadata must not impose vendor room assignments.

Replaces the legacy fuzzy room matching tests; HA owns area assignment.
"""
from dataclasses import replace

from custom_components.hass_ledvance.const import DOMAIN
from custom_components.hass_ledvance.coordinator import (
    CoordinatorDeviceData,
    build_device_info,
)


def test_device_info_preserves_identity_without_suggesting_vendor_area():
    device = CoordinatorDeviceData(
        device_id="test-device",
        gateway_id="test-device",
        name="Test light",
        product_id="test-product",
        device_type="light",
        schema=[],
        dps_map={},
        dps={},
        local_key="test-only",
        mac="",
        is_online=False,
        room_name="Vendor room",
    )
    info = build_device_info(device)
    changed = build_device_info(replace(device, room_name="Different vendor room"))

    assert info["identifiers"] == {(DOMAIN, "test-device")}
    assert changed == info
    assert "suggested_area" not in info
