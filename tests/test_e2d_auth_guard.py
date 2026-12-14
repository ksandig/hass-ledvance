"""Regression coverage for the E2d security boundary."""
from unittest.mock import Mock

import pytest

from custom_components.hass_ledvance.api import TuyaAPI
from custom_components.hass_ledvance.exceptions import InvalidAuthentication
from custom_components.hass_ledvance.sensor import DIAG_SENSOR_DESCRIPTIONS


def test_local_key_is_not_a_sensor():
    assert "local_key" not in {desc.key for desc in DIAG_SENSOR_DESCRIPTIONS}


def test_rejected_login_blocks_all_later_network_requests():
    api = TuyaAPI("test@example.invalid", "old", "https://example.invalid", 49)
    api.on_auth_rejected = Mock()
    api.session.post = Mock()
    api.session.post.return_value.json.return_value = {
        "success": False, "errorCode": "USER_PASSWD_WRONG",
    }
    api.sid = "old-session"
    api.refresh_token = "old-refresh"
    with pytest.raises(InvalidAuthentication):
        api.groups()
    assert api.auth_rejected
    assert api.sid is None
    assert api.refresh_token == ""
    for operation in (api.login, api.groups, api.device_inventory):
        with pytest.raises(InvalidAuthentication):
            operation()
    assert api.session.post.call_count == 1
    api.on_auth_rejected.assert_called_once_with()


def test_rejected_refresh_does_not_fall_back_to_password():
    api = TuyaAPI("test@example.invalid", "old", "https://example.invalid", 49)
    api.refresh_token = "old-refresh"
    api._refresh_session = Mock(side_effect=InvalidAuthentication)
    api._login_once = Mock()
    with pytest.raises(InvalidAuthentication):
        api.login()
    assert api.auth_rejected
    api._login_once.assert_not_called()


def test_new_client_can_authenticate_after_reauth():
    api = TuyaAPI("test@example.invalid", "new", "https://example.invalid", 49)
    api._login_once = Mock()
    api.login()
    api._login_once.assert_called_once_with()
    assert not api.auth_rejected
