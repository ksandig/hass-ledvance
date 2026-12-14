"""Test the E1b command contract without real LAN or cloud traffic."""
from __future__ import annotations

from dataclasses import dataclass, field
from threading import Lock
from unittest.mock import MagicMock, patch

import pytest

from custom_components.hass_ledvance.local_control import async_send_command


@dataclass
class FakeDevice:
    device_id: str = "dev001"
    gateway_id: str = "dev001"
    name: str = "Test device"
    lan_ip: str | None = "192.0.2.10"
    local_key: str | None = "test-only"
    version: str | None = "3.3"
    dps_map: dict = field(default_factory=dict)


@pytest.fixture
def cloud():
    api = MagicMock()
    api.set_dps.return_value = True
    return api


@pytest.fixture
def lan():
    device = MagicMock()
    device.set_multiple_values.return_value = {"dps": {"1": True}}
    device.updatedps.return_value = {}
    device.status.return_value = {}
    module = MagicMock()
    module.OutletDevice.return_value = device
    with patch.dict("sys.modules", {"tinytuya": module}):
        yield module, device


async def test_confirmed_lan_write(hass, cloud, lan):
    _, device = lan
    assert await async_send_command(hass, cloud, FakeDevice(), {"1": True}, Lock()) == "lan"
    device.set_multiple_values.assert_called_once_with({"1": True}, nowait=False)
    device.set_status.assert_not_called()
    device.set_socketTimeout.assert_called_once_with(3)
    cloud.set_dps.assert_not_called()


async def test_readback_confirms_without_repeating_write(hass, cloud, lan):
    _, device = lan
    device.set_multiple_values.return_value = {}
    device.updatedps.return_value = {"dps": {"1": True}}
    assert await async_send_command(hass, cloud, FakeDevice(), {"1": True}, Lock()) == "lan"
    device.set_multiple_values.assert_called_once()
    device.updatedps.assert_called_once_with([1])
    cloud.set_dps.assert_not_called()


@pytest.mark.parametrize("outcome", [None, {}, {"Error": "timeout"}, {"dps": {"1": False}}])
async def test_uncertain_write_never_replayed_to_cloud(hass, cloud, lan, outcome):
    _, device = lan
    device.set_multiple_values.return_value = outcome
    assert await async_send_command(hass, cloud, FakeDevice(), {"1": True}, Lock()) is False
    device.set_multiple_values.assert_called_once()
    cloud.set_dps.assert_not_called()


async def test_write_exception_never_replayed_to_cloud(hass, cloud, lan):
    _, device = lan
    device.set_multiple_values.side_effect = TimeoutError
    assert await async_send_command(hass, cloud, FakeDevice(), {"1": True}, Lock()) is False
    device.set_multiple_values.assert_called_once()
    cloud.set_dps.assert_not_called()


async def test_confirmed_connection_failure_allows_fallback(hass, cloud, lan):
    _, device = lan
    device.set_multiple_values.return_value = {"Error": "connect", "Err": "901"}
    assert await async_send_command(hass, cloud, FakeDevice(), {"1": True}, Lock()) == "cloud"
    cloud.set_dps.assert_called_once_with("dev001", "dev001", {"1": True})


async def test_setup_failure_allows_fallback(hass, cloud, lan):
    module, _ = lan
    module.OutletDevice.side_effect = OSError
    assert await async_send_command(hass, cloud, FakeDevice(), {"1": True}, Lock()) == "cloud"
    cloud.set_dps.assert_called_once()


@pytest.mark.parametrize("field_name", ["lan_ip", "local_key", "version"])
async def test_missing_lan_metadata_uses_cloud(hass, cloud, lan, field_name):
    module, _ = lan
    fake = FakeDevice()
    setattr(fake, field_name, None)
    assert await async_send_command(hass, cloud, fake, {"1": True}, Lock()) == "cloud"
    module.OutletDevice.assert_not_called()
    cloud.set_dps.assert_called_once()


async def test_lan_only_disables_cloud_fallback(hass, cloud, lan):
    _, device = lan
    device.set_multiple_values.return_value = {"Error": "connect", "Err": "901"}
    assert await async_send_command(hass, cloud, FakeDevice(), {"1": True}, Lock(), allow_cloud=False) is False
    cloud.set_dps.assert_not_called()


async def test_cloud_only_never_opens_lan(hass, cloud, lan):
    module, _ = lan
    assert await async_send_command(hass, cloud, FakeDevice(), {"1": True}, Lock(), allow_lan=False) == "cloud"
    module.OutletDevice.assert_not_called()
    cloud.set_dps.assert_called_once()


async def test_cloud_rejection(hass, cloud, lan):
    cloud.set_dps.return_value = False
    assert await async_send_command(hass, cloud, FakeDevice(lan_ip=None), {"1": True}, Lock()) is False


async def test_cloud_exception(hass, cloud, lan):
    cloud.set_dps.side_effect = OSError
    assert await async_send_command(hass, cloud, FakeDevice(lan_ip=None), {"1": True}, Lock()) is False


async def test_hex_data_confirmation_is_case_insensitive(hass, cloud, lan):
    _, device = lan
    fake = FakeDevice(dps_map={"colour_data": "24"})
    device.set_multiple_values.return_value = {"dps": {"24": "00AB00CD00EF"}}
    assert await async_send_command(hass, cloud, fake, {"24": "00ab00cd00ef"}, Lock()) == "lan"
    device.updatedps.assert_not_called()
    cloud.set_dps.assert_not_called()


@pytest.mark.parametrize("allow_cloud", [True, False])
async def test_reauth_pending_preserves_confirmed_lan(hass, cloud, lan, allow_cloud):
    cloud.auth_rejected = True
    _, device = lan
    assert await async_send_command(
        hass, cloud, FakeDevice(), {"1": True}, Lock(), allow_cloud=allow_cloud
    ) == "lan"
    device.set_multiple_values.assert_called_once()
    cloud.set_dps.assert_not_called()


async def test_reauth_pending_blocks_failed_lan_fallback(hass, cloud, lan):
    cloud.auth_rejected = True
    _, device = lan
    device.set_multiple_values.return_value = {"Error": "connect", "Err": "901"}
    assert await async_send_command(hass, cloud, FakeDevice(), {"1": True}, Lock()) is False
    cloud.set_dps.assert_not_called()


async def test_reauth_pending_cloud_only_never_uses_lan(hass, cloud, lan):
    cloud.auth_rejected = True
    module, _ = lan
    assert await async_send_command(
        hass, cloud, FakeDevice(), {"1": True}, Lock(), allow_lan=False
    ) is False
    module.OutletDevice.assert_not_called()
    cloud.set_dps.assert_not_called()
