
"""Light platform for Ledvance/Tuya integration."""
from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_COLOR_TEMP_KELVIN,
    ATTR_EFFECT,
    ATTR_HS_COLOR,
    ColorMode,
    LightEntity,
    LightEntityFeature,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util.color import color_RGB_to_hs

from .const import (
    DOMAIN,
    DPS_BRIGHT_VALUE,
    DPS_BRIGHT_VALUE_V2,
    DPS_COLOUR_DATA,
    DPS_COLOUR_DATA_V2,
    DPS_SCENE_DATA,
    DPS_SCENE_DATA_V2,
    DPS_SWITCH_LED,
    DPS_TEMP_VALUE,
    DPS_WORK_MODE,
    HA_COLOUR_TEMP_MAX_KELVIN,
    HA_COLOUR_TEMP_MIN_KELVIN,
)
from .coordinator import (
    CoordinatorDeviceData,
    LedvanceTuyaCoordinator,
    build_device_info,
)
from .schema_parser import get_enum_range, get_integer_range
from .scene_effects import scene_effects, scene_effect_aliases, active_effect
from .scene_catalog import builtins_for
from .scene_commands import build_scene_command, supports_scene

_COLOUR_WORK_MODES = {"white", "colour"}

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Ledvance/Tuya light entities."""
    coordinator: LedvanceTuyaCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities = [
        LedvanceTuyaLight(coordinator, entry, dev_id)
        for dev_id, dev in coordinator.data.items()
        if dev.device_type == "light"
    ]
    _LOGGER.debug("Setting up %d light entities", len(entities))
    async_add_entities(entities)


class LedvanceTuyaLight(CoordinatorEntity[LedvanceTuyaCoordinator], LightEntity):
    """Representation of a Ledvance/Tuya light."""

    _attr_has_entity_name = True
    _attr_name = None

    def __init__(
        self,
        coordinator: LedvanceTuyaCoordinator,
        entry: ConfigEntry,
        device_id: str,
    ) -> None:
        super().__init__(coordinator)
        self._device_id = device_id
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_{device_id}"

        dev = self._device_data
        self._attr_device_info = build_device_info(dev)

        # Determine supported colour modes from schema
        codes = {item.get("code") for item in dev.schema}

        self._switch_dps = dev.dps_map.get(DPS_SWITCH_LED) or next(
            (v for k, v in dev.dps_map.items() if k.startswith("switch")),
            None,
        )

        self._bright_dps = (
            dev.dps_map.get(DPS_BRIGHT_VALUE)
            or dev.dps_map.get(DPS_BRIGHT_VALUE_V2)
        )

        self._temp_dps = dev.dps_map.get(DPS_TEMP_VALUE)

        self._colour_dps = (
            dev.dps_map.get(DPS_COLOUR_DATA)
            or dev.dps_map.get(DPS_COLOUR_DATA_V2)
        )

        self._mode_dps = dev.dps_map.get(DPS_WORK_MODE)

        # Determine brightness and temperature ranges
        bright_code = (
            DPS_BRIGHT_VALUE
            if DPS_BRIGHT_VALUE in codes
            else DPS_BRIGHT_VALUE_V2
        )

        self._bright_min, self._bright_max = get_integer_range(
            dev.schema, bright_code
        )

        self._temp_min, self._temp_max = get_integer_range(
            dev.schema, DPS_TEMP_VALUE
        )

        # Build supported colour modes
        supported: set[ColorMode] = set()

        if self._colour_dps:
            supported.add(ColorMode.HS)

        if self._temp_dps:
            supported.add(ColorMode.COLOR_TEMP)

        if self._bright_dps and not supported:
            supported.add(ColorMode.BRIGHTNESS)

        if not supported:
            supported.add(ColorMode.ONOFF)

        self._attr_supported_color_modes = supported

        # Default colour mode
        if ColorMode.HS in supported:
            self._attr_color_mode = ColorMode.HS
        elif ColorMode.COLOR_TEMP in supported:
            self._attr_color_mode = ColorMode.COLOR_TEMP
        elif ColorMode.BRIGHTNESS in supported:
            self._attr_color_mode = ColorMode.BRIGHTNESS
        else:
            self._attr_color_mode = ColorMode.ONOFF

        self._attr_min_color_temp_kelvin = HA_COLOUR_TEMP_MIN_KELVIN
        self._attr_max_color_temp_kelvin = HA_COLOUR_TEMP_MAX_KELVIN

        # Scene / effect support
        self._scene_dps = (
            dev.dps_map.get(DPS_SCENE_DATA)
            or dev.dps_map.get(DPS_SCENE_DATA_V2)
        )

        work_mode_values = get_enum_range(dev.schema, DPS_WORK_MODE)

        effect_modes = [
            m for m in work_mode_values
            if m not in _COLOUR_WORK_MODES
        ]

        if effect_modes:
            self._effect_modes: list[str] = effect_modes
            self._attr_effect_list = effect_modes
            self._attr_supported_features = LightEntityFeature.EFFECT
        else:
            self._effect_modes = []

    # ------------------------------------------------------------------
    # Device state
    # ------------------------------------------------------------------

    @property
    def _device_data(self) -> CoordinatorDeviceData:
        return self.coordinator.data[self._device_id]

    @property
    def available(self) -> bool:
        return (
            super().available
            and self._device_id in self.coordinator.data
            and self._device_data.is_online
        )

    @property
    def is_on(self) -> bool | None:
        if self._switch_dps is None:
            return None

        return bool(
            self._device_data.dps.get(self._switch_dps)
        )

    @property
    def brightness(self) -> int | None:
        """Return brightness according to the active colour mode."""

        # Colour mode: brightness is stored in HSV value (DP24).
        if self.color_mode == ColorMode.HS:
            hsv = self._get_current_hsv()

            if hsv is not None:
                return self._hsv_to_ha_brightness(hsv[2])

        # White mode: brightness is stored in bright_value (DP22).
        if self._bright_dps is None:
            return None

        raw = self._device_data.dps.get(self._bright_dps)

        if raw is None:
            return None

        return self._tuya_to_ha_brightness(int(raw))

    @property
    def color_temp_kelvin(self) -> int | None:
        if self._temp_dps is None:
            return None

        raw = self._device_data.dps.get(self._temp_dps)

        if raw is None:
            return None

        return self._tuya_to_ha_color_temp(int(raw))

    @property
    def hs_color(self) -> tuple[float, float] | None:
        if self._colour_dps is None:
            return None

        raw = self._device_data.dps.get(self._colour_dps)

        if not raw:
            return None

        return self._parse_colour_data(str(raw))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose reported settings independently of the active light mode.

        Missing or malformed data is omitted, never replaced with a default.
        Values reflect the coordinator's last reported DPS, not a new poll.
        """
        attributes: dict[str, Any] = {}
        device = (self.coordinator.data or {}).get(self._device_id)
        if device is None:
            return attributes

        dps = device.dps
        for key, dp, minimum, maximum, convert in (
            ("brightness_white", self._bright_dps, self._bright_min,
             self._bright_max, self._tuya_to_ha_brightness),
            ("stored_color_temp_kelvin", self._temp_dps, self._temp_min,
             self._temp_max, self._tuya_to_ha_color_temp),
        ):
            raw = dps.get(dp) if dp is not None else None
            if type(raw) is int and minimum <= raw <= maximum:
                attributes[key] = convert(raw)

        raw_colour = dps.get(self._colour_dps) if self._colour_dps is not None else None
        if isinstance(raw_colour, str) and all(c in "0123456789abcdefABCDEF" for c in raw_colour.strip()):
            hsv = self._parse_hsv_data(raw_colour)
            if hsv is not None:
                attributes["brightness_colour"] = self._hsv_to_ha_brightness(hsv[2])
                attributes["stored_hs_color"] = (float(hsv[0]), hsv[1] / 10.0)
            else:
                hs = self._parse_colour_data(raw_colour)
                if hs is not None:
                    attributes["stored_hs_color"] = hs

        mode = dps.get(self._mode_dps) if self._mode_dps is not None else None
        if isinstance(mode, str) and mode in get_enum_range(device.schema, DPS_WORK_MODE):
            attributes["work_mode"] = mode
        return attributes

    def _stored_effects(self, *, aliases=False):
        if getattr(self.coordinator, "_stopping", False) or "scene" not in self._effect_modes or self._device_id not in self.coordinator.data:
            return {}
        device = self._device_data
        if not supports_scene(device):
            return {}
        storage = getattr(self.coordinator, "scene_storage", None)
        builtins = builtins_for(self.coordinator, device)
        if aliases:
            return scene_effect_aliases(storage, self._device_id, self._effect_modes, builtins)
        return scene_effects(storage, self._device_id, self._effect_modes, builtins,
                             language=getattr(self.coordinator.hass.config, "language", "en"))

    @property
    def effect_list(self) -> list[str] | None:
        return [*self._effect_modes, *self._stored_effects()] or None

    @property
    def effect(self) -> str | None:
        """Return the active effect or None."""

        if not self._effect_modes or self._mode_dps is None:
            return None

        mode = self._device_data.dps.get(self._mode_dps)

        if mode == "scene" and self._scene_dps:
            raw = self._device_data.dps.get(self._scene_dps)
            effects = self._stored_effects()
            preferred = self.coordinator.scene_identity.preferred(self._device_id, effects, raw)
            return active_effect(raw, effects, preferred)
        return mode if mode in self._effect_modes else None

    @property
    def color_mode(self) -> ColorMode:
        """Return current colour mode based on work_mode DPS."""

        if self._mode_dps is None:
            return self._attr_color_mode

        mode = self._device_data.dps.get(self._mode_dps)

        if (
            mode == "colour"
            and ColorMode.HS in self._attr_supported_color_modes
        ):
            return ColorMode.HS

        if mode == "white":
            if ColorMode.COLOR_TEMP in self._attr_supported_color_modes:
                return ColorMode.COLOR_TEMP

            if ColorMode.BRIGHTNESS in self._attr_supported_color_modes:
                return ColorMode.BRIGHTNESS

        return self._attr_color_mode

    # ------------------------------------------------------------------
    # Light control
    # ------------------------------------------------------------------

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn on light and apply requested changes."""

        selected = None
        def command():
            nonlocal selected
            effect = self._stored_effects(aliases=True).get(kwargs.get(ATTR_EFFECT))
            selected = effect.id if effect else None
            return self._build_turn_on_dps(**kwargs)
        await self.coordinator.async_execute_command(self._device_id, command, scene_id=lambda: selected)

    def _build_turn_on_dps(self, **kwargs: Any) -> dict:
        dps_dict: dict[str, Any] = {}

        if self._switch_dps:
            dps_dict[self._switch_dps] = True

        brightness = kwargs.get(ATTR_BRIGHTNESS)
        hs = kwargs.get(ATTR_HS_COLOR)
        kelvin = kwargs.get(ATTR_COLOR_TEMP_KELVIN)
        effect = kwargs.get(ATTR_EFFECT)

        current_mode = (
            self._device_data.dps.get(self._mode_dps)
            if self._mode_dps is not None
            else None
        )

        # --------------------------------------------------------------
        # Explicit effect selection
        # --------------------------------------------------------------

        stored = self._stored_effects(aliases=True)
        if effect in stored:
            try:
                return build_scene_command(self._device_data, stored[effect].payload)
            except ValueError as exc:
                raise HomeAssistantError(str(exc)) from exc

        if effect is not None and effect not in self._effect_modes:
            raise HomeAssistantError("Unknown or unavailable effect")

        if effect in self._effect_modes and self._mode_dps:
            dps_dict[self._mode_dps] = effect

        # --------------------------------------------------------------
        # Explicit colour selection
        # --------------------------------------------------------------

        elif hs is not None and self._colour_dps:
            dps_dict[self._colour_dps] = self._encode_colour_data(
                hs,
                brightness,
            )

            if self._mode_dps:
                dps_dict[self._mode_dps] = "colour"

        # --------------------------------------------------------------
        # Explicit colour temperature selection
        # --------------------------------------------------------------

        elif kelvin is not None and self._temp_dps:
            dps_dict[self._temp_dps] = (
                self._ha_to_tuya_color_temp(kelvin)
            )

            if brightness is not None and self._bright_dps:
                dps_dict[self._bright_dps] = (
                    self._ha_to_tuya_brightness(brightness)
                )

            if self._mode_dps:
                dps_dict[self._mode_dps] = "white"

        # --------------------------------------------------------------
        # Brightness only: preserve the active work mode
        # --------------------------------------------------------------

        elif brightness is not None:

            if (
                current_mode == "colour"
                or (
                    current_mode is None
                    and self.color_mode == ColorMode.HS
                )
            ) and self._colour_dps:

                # Preserve hue and saturation, change only HSV value.
                hsv = self._get_current_hsv()

                if hsv is not None:
                    h, s, _ = hsv
                    v = self._ha_to_hsv_brightness(brightness)

                    dps_dict[self._colour_dps] = (
                        f"{h:04X}{s:04X}{v:04X}"
                    )

                else:
                    _LOGGER.warning(
                        "Cannot change colour brightness: "
                        "invalid or missing HSV data for %s",
                        self._device_id,
                    )

            elif current_mode in self._effect_modes:

                # Scene/music brightness behaviour is not yet verified.
                # Do not switch to white mode.
                _LOGGER.debug(
                    "Brightness change ignored in effect mode %s",
                    current_mode,
                )

            elif self._bright_dps:

                # White mode: change DP22 only.
                dps_dict[self._bright_dps] = (
                    self._ha_to_tuya_brightness(brightness)
                )

        # --------------------------------------------------------------
        # Send command and refresh device state
        # --------------------------------------------------------------

        return dps_dict

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn off the light."""

        if self._switch_dps is None:
            return

        dps_dict = {
            self._switch_dps: False
        }

        await self.coordinator.async_execute_command(self._device_id, dps_dict)

    # ------------------------------------------------------------------
    # White brightness conversion
    # ------------------------------------------------------------------

    def _tuya_to_ha_brightness(self, value: int) -> int:
        """Map Tuya white brightness to HA brightness (1-255)."""

        lo, hi = self._bright_min, self._bright_max
        clamped = max(lo, min(hi, value))

        # Tuya brightness is relative to the maximum, not to (max - min).
        # Preserve a nonzero HA value for an illuminated device.
        return max(1, min(255, round(clamped / max(hi, 1) * 255)))

    def _ha_to_tuya_brightness(self, value: int) -> int:
        """Map HA brightness to Tuya white brightness range."""

        lo, hi = self._bright_min, self._bright_max
        value = max(1, min(255, value))

        # Clamp to the device's supported minimum only on the write path.
        return max(lo, min(hi, round(value / 255 * hi)))

    # ------------------------------------------------------------------
    # HSV brightness conversion
    # ------------------------------------------------------------------

    @staticmethod
    def _hsv_to_ha_brightness(value: int) -> int:
        """Map HSV value (0-1000) to HA brightness (1-255)."""

        value = max(0, min(1000, value))

        return max(1, round(value / 1000 * 255))

    @staticmethod
    def _ha_to_hsv_brightness(value: int) -> int:
        """Map HA brightness (1-255) to HSV value (0-1000)."""

        value = max(1, min(255, value))

        return round(value / 255 * 1000)

    # ------------------------------------------------------------------
    # Colour temperature conversion
    # ------------------------------------------------------------------

    def _tuya_to_ha_color_temp(self, value: int) -> int:
        """Map Tuya colour temperature to HA kelvin.

        Tuya 0 = warmest, Tuya max = coldest.
        """

        lo, hi = self._temp_min, self._temp_max
        value = max(lo, min(hi, value))

        ratio = (value - lo) / max(hi - lo, 1)

        return round(
            HA_COLOUR_TEMP_MIN_KELVIN
            + ratio
            * (
                HA_COLOUR_TEMP_MAX_KELVIN
                - HA_COLOUR_TEMP_MIN_KELVIN
            )
        )

    def _ha_to_tuya_color_temp(self, kelvin: int) -> int:
        """Map HA kelvin to Tuya colour temperature range."""

        lo, hi = self._temp_min, self._temp_max

        kelvin = max(
            HA_COLOUR_TEMP_MIN_KELVIN,
            min(HA_COLOUR_TEMP_MAX_KELVIN, kelvin),
        )

        ratio = (
            kelvin - HA_COLOUR_TEMP_MIN_KELVIN
        ) / max(
            HA_COLOUR_TEMP_MAX_KELVIN
            - HA_COLOUR_TEMP_MIN_KELVIN,
            1,
        )

        return round(lo + ratio * (hi - lo))

    # ------------------------------------------------------------------
    # HSV parsing and encoding
    # ------------------------------------------------------------------

    def _get_current_hsv(self) -> tuple[int, int, int] | None:
        """Return stored HSV values from colour_data."""

        if self._colour_dps is None:
            return None

        raw = self._device_data.dps.get(self._colour_dps)

        if not raw:
            return None

        return self._parse_hsv_data(str(raw))

    @staticmethod
    def _parse_hsv_data(raw: str) -> tuple[int, int, int] | None:
        """Parse Tuya HHHHSSSSVVVV colour data."""

        raw = raw.strip()

        if len(raw) != 12:
            return None

        try:
            h = int(raw[0:4], 16)
            s = int(raw[4:8], 16)
            v = int(raw[8:12], 16)

            if not (
                0 <= h <= 360
                and 0 <= s <= 1000
                and 0 <= v <= 1000
            ):
                return None

            return h, s, v

        except (ValueError, IndexError):
            return None

    @staticmethod
    def _parse_colour_data(raw: str) -> tuple[float, float] | None:
        """Parse Tuya colour data to HA hue and saturation."""

        raw = raw.strip()

        hsv = LedvanceTuyaLight._parse_hsv_data(raw)

        if hsv is not None:
            h, s, _ = hsv

            return float(h), float(s) / 10.0

        try:
            if len(raw) == 6:
                # Legacy RRGGBB format
                r = int(raw[0:2], 16)
                g = int(raw[2:4], 16)
                b = int(raw[4:6], 16)

                return color_RGB_to_hs(r, g, b)

        except (ValueError, IndexError):
            pass

        return None

    def _encode_colour_data(
        self,
        hs: tuple[float, float],
        brightness: int | None = None,
    ) -> str:
        """Encode HA colour while preserving stored colour brightness."""

        h = round(hs[0]) % 360
        s = round(max(0.0, min(100.0, hs[1])) * 10)

        if brightness is not None:

            # Explicitly requested colour brightness.
            v = self._ha_to_hsv_brightness(brightness)

        else:

            # Preserve the stored colour brightness, not white brightness.
            hsv = self._get_current_hsv()

            if hsv is not None:
                v = hsv[2]

            else:
                # Fallback if no valid HSV data is available.
                v = 1000

        v = max(0, min(1000, v))

        return f"{h:04X}{s:04X}{v:04X}"
