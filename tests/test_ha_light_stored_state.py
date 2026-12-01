"""Regression coverage for independent reported light settings."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from custom_components.hass_ledvance.light import LedvanceTuyaLight
from custom_components.hass_ledvance.const import (
    HA_COLOUR_TEMP_MIN_KELVIN, HA_COLOUR_TEMP_MAX_KELVIN,
)


@pytest.fixture
def entity():
    light = object.__new__(LedvanceTuyaLight)
    light._device_id = "test"
    light._bright_dps = "22"
    light._temp_dps = "23"
    light._colour_dps = "24"
    light._mode_dps = "21"
    light._bright_min, light._bright_max = 10, 1000
    light._temp_min, light._temp_max = 0, 1000
    light.coordinator = Mock()
    light.coordinator.data = {"test": SimpleNamespace(
        dps={"20": True, "21": "white", "22": 350, "23": 500,
             "24": "007803e80320"},
        schema=[{"id": 21, "code": "work_mode", "mode": "rw",
                 "property": {"range": ["white", "colour", "scene", "music"]}}],
    )}
    return light


@pytest.mark.parametrize("mode,on", [
    ("white", True), ("colour", True), ("scene", True),
    ("music", True), ("white", False), ("colour", False),
    ("scene", False),
])
def test_independent_settings(entity, mode, on):
    entity.coordinator.data["test"].dps.update({"20": on, "21": mode})
    assert entity.extra_state_attributes == {
        "brightness_white": 89,
        "brightness_colour": 204,
        "stored_color_temp_kelvin": round(
            (HA_COLOUR_TEMP_MIN_KELVIN + HA_COLOUR_TEMP_MAX_KELVIN) / 2),
        "stored_hs_color": (120.0, 100.0),
        "work_mode": mode,
    }


def test_missing_device(entity):
    entity.coordinator.data.clear()
    assert entity.extra_state_attributes == {}


def test_missing_or_invalid_dps(entity):
    entity.coordinator.data["test"].dps = {
        "21": "unknown", "22": True, "23": 1001, "24": "invalid"}
    assert entity.extra_state_attributes == {}


def test_legacy_rgb_has_no_independent_hsv_brightness(entity):
    entity.coordinator.data["test"].dps = {"24": "ff0000"}
    assert entity.extra_state_attributes == {"stored_hs_color": (0.0, 100.0)}


def test_unsupported_fields_omitted(entity):
    entity._bright_dps = None
    entity._temp_dps = None
    entity._colour_dps = None
    entity._mode_dps = None
    assert entity.extra_state_attributes == {}


def test_attributes_follow_updated_dps(entity):
    entity.coordinator.data["test"].dps.update({"22": 800, "24": "012c03e8015e"})
    assert entity.extra_state_attributes["brightness_white"] == 204
    assert entity.extra_state_attributes["brightness_colour"] == 89
    assert entity.extra_state_attributes["stored_hs_color"] == (300.0, 100.0)


def test_uninitialized_coordinator(entity):
    entity.coordinator.data = None
    assert entity.extra_state_attributes == {}


@pytest.mark.parametrize("raw", ["+10000", "-10000", "0000+0010000", "0000 0010000"])
def test_non_hex_colour_omitted(entity, raw):
    entity.coordinator.data["test"].dps = {"24": raw}
    assert entity.extra_state_attributes == {}
