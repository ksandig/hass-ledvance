"""Tests for explicitly requested cloud inventory, with no network I/O."""
from unittest.mock import patch

import pytest

from custom_components.hass_ledvance.api import DeviceInfo, TuyaAPI
from custom_components.hass_ledvance.exceptions import CannotConnect


@pytest.fixture
def api():
    client = TuyaAPI("test@example.invalid", "test-password", "https://example.invalid", 49)
    client.sid = "test-session"
    return client


def _device(device_id):
    return DeviceInfo(
        dev_id=device_id,
        gateway_id=device_id,
        name="Test light",
        product_id="test-product",
        is_online=True,
        local_key="test-key",
        mac="",
        schema=[],
        dps={},
    )


def test_inventory_reads_every_group_and_deduplicates(api):
    first, second = _device("one"), _device("two")
    with patch.object(api, "groups", return_value=[{"groupId": 10}, {"locationId": 20}]), \
         patch.object(api, "devices", side_effect=[[first], [first, second]]) as devices:
        assert api.device_inventory() == {"one": first, "two": second}
    assert [call.args for call in devices.call_args_list] == [("10",), ("20",)]
    assert all(call.kwargs == {"strict": True} for call in devices.call_args_list)


def test_inventory_does_not_return_partial_result(api):
    with patch.object(api, "groups", return_value=[{"groupId": 10}, {"groupId": 20}]), \
         patch.object(api, "devices", side_effect=[[_device("one")], CannotConnect("test")]):
        with pytest.raises(CannotConnect):
            api.device_inventory()


@pytest.mark.parametrize("groups", [None, {}, [None], [{}]])
def test_invalid_group_inventory_is_rejected(api, groups):
    with patch.object(api, "groups", return_value=groups):
        with pytest.raises(CannotConnect):
            api.device_inventory()


def test_empty_inventory_is_valid(api):
    with patch.object(api, "groups", return_value=[]):
        assert api.device_inventory() == {}


def test_inventory_logs_in_when_session_missing(api):
    api.sid = None
    with patch.object(api, "login") as login, patch.object(api, "groups", return_value=[]):
        assert api.device_inventory() == {}
    login.assert_called_once_with()


@pytest.mark.parametrize("raw", [None, {}, [None], [{}], [{"devId": ""}]])
def test_strict_devices_rejects_malformed_list(api, raw):
    with patch.object(api, "_api", return_value=raw):
        with pytest.raises(CannotConnect):
            api.devices("10", strict=True)


def test_strict_devices_propagates_detail_error(api):
    with patch.object(api, "_api", return_value=[{"devId": "one"}, {"devId": "two"}]), \
         patch.object(api, "_device_info", side_effect=[_device("one"), CannotConnect("test")]):
        with pytest.raises(CannotConnect):
            api.devices("10", strict=True)


def test_legacy_devices_still_skips_failed_detail(api):
    first = _device("one")
    with patch.object(api, "_api", return_value=[{"devId": "one"}, {"devId": "two"}]), \
         patch.object(api, "_device_info", side_effect=[first, CannotConnect("test")]):
        assert api.devices("10") == [first]


def test_strict_devices_rejects_mismatched_identity(api):
    with patch.object(api, "_api", return_value=[{"devId": "one"}]), \
         patch.object(api, "_device_info", return_value=_device("other")):
        with pytest.raises(CannotConnect):
            api.devices("10", strict=True)
