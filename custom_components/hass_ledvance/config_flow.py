"""Config flow for Ledvance/Tuya integration."""
from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.selector import SelectSelector, SelectSelectorConfig, SelectSelectorMode, TextSelector, TextSelectorConfig, TextSelectorType

from .api import TuyaAPI
from .const import (CONF_REGION, DEFAULT_REGION, DOMAIN, REGIONS,
                    CONF_CONNECTION_MODE, CONNECTION_MODES, MODE_HYBRID, MODE_LAN_ONLY,
                    MODE_CLOUD_ONLY, CONF_CLOUD_POLL_INTERVAL, CLOUD_POLL_INTERVALS,
                    normalize_cloud_poll_interval)
from .exceptions import CannotConnect, InvalidAuthentication, TooManyRequests

_LOGGER = logging.getLogger(__name__)

STEP_USER_DATA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_EMAIL): str,
        vol.Required(CONF_PASSWORD): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD)),
        vol.Required(CONF_REGION, default=DEFAULT_REGION): vol.In(list(REGIONS)),
    }
)


async def _validate_credentials(
    hass: HomeAssistant, data: dict[str, Any]
) -> None:
    """Raise on auth or connectivity failure."""
    region_cfg = REGIONS[data[CONF_REGION]]
    api = TuyaAPI(
        email=data[CONF_EMAIL],
        password=data[CONF_PASSWORD],
        endpoint=region_cfg["endpoint"],
        country_code=region_cfg["country_code"],
    )
    await hass.async_add_executor_job(api.login)


class LedvanceTuyaConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle the Ledvance/Tuya config flow."""

    VERSION = 1

    async def async_step_reauth(self, entry_data: dict[str, Any]):
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None):
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            data = {**entry.data, CONF_PASSWORD: user_input[CONF_PASSWORD]}
            data.pop("_sid", None)
            data.pop("_refresh_token", None)
            data.pop("_reauth_required", None)
            try:
                await _validate_credentials(self.hass, data)
            except InvalidAuthentication:
                errors["base"] = "invalid_auth"
            except (CannotConnect, TooManyRequests):
                errors["base"] = "cannot_connect"
            except Exception:
                errors["base"] = "unknown"
            else:
                return self.async_update_reload_and_abort(entry, data=data)
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_PASSWORD): TextSelector(
                TextSelectorConfig(type=TextSelectorType.PASSWORD))}),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: config_entries.ConfigEntry):
        return LedvanceOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.FlowResult:
        errors: dict[str, str] = {}

        if user_input is not None:
            try:
                await _validate_credentials(self.hass, user_input)
            except InvalidAuthentication:
                errors["base"] = "invalid_auth"
            except CannotConnect:
                errors["base"] = "cannot_connect"
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Unexpected error during config flow")
                errors["base"] = "unknown"
            else:
                # Prevent duplicate entries for same account
                await self.async_set_unique_id(
                    f"{user_input[CONF_EMAIL]}_{user_input[CONF_REGION]}"
                )
                self._abort_if_unique_id_configured()

                return self.async_create_entry(
                    title=f"{user_input[CONF_EMAIL]} ({user_input[CONF_REGION]})",
                    data=user_input,
                )

        return self.async_show_form(
            step_id="user",
            data_schema=STEP_USER_DATA_SCHEMA,
            errors=errors,
        )


class LedvanceOptionsFlow(config_entries.OptionsFlowWithReload):
    """Manage operating mode and explicitly synchronize device metadata."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None):
        return self.async_show_menu(
            step_id="init", menu_options=["operating_mode", "sync_devices"]
        )

    async def async_step_sync_devices(self, user_input: dict[str, Any] | None = None):
        """Require explicit confirmation before accessing the cloud."""
        errors: dict[str, str] = {}
        if user_input is not None:
            coordinator = getattr(self.config_entry, "runtime_data", None)
            if coordinator is None:
                errors["base"] = "sync_not_loaded"
            else:
                try:
                    result = await coordinator.async_sync_device_inventory()
                except InvalidAuthentication:
                    errors["base"] = "sync_invalid_auth"
                except CannotConnect:
                    errors["base"] = "sync_cannot_connect"
                except TooManyRequests:
                    errors["base"] = "sync_rate_limited"
                except (ValueError, HomeAssistantError):
                    errors["base"] = "sync_failed"
                except Exception as exc:
                    _LOGGER.warning("Device synchronization failed: %s", type(exc).__name__)
                    errors["base"] = "sync_failed"
                else:
                    # Options are unchanged, so OptionsFlowWithReload alone
                    # would not reload. Finish without modifying entry options.
                    try:
                        reloaded = await self.hass.config_entries.async_reload(
                            self.config_entry.entry_id
                        )
                    except Exception as exc:
                        _LOGGER.warning("Device synchronization reload failed: %s", type(exc).__name__)
                        reloaded = False
                    return self.async_abort(
                        reason="sync_complete" if reloaded else "sync_reload_failed",
                        description_placeholders={
                            key: str(result[key]) for key in ("added", "refreshed", "retained")
                        },
                    )
        return self.async_show_form(
            step_id="sync_devices", data_schema=vol.Schema({}), errors=errors,
        )

    async def async_step_operating_mode(self, user_input: dict[str, Any] | None = None):
        errors = {}
        current = self.config_entry.options.get(CONF_CONNECTION_MODE, MODE_HYBRID)
        if current not in CONNECTION_MODES:
            current = MODE_HYBRID
        if user_input is not None:
            mode = user_input.get(CONF_CONNECTION_MODE)
            if mode not in CONNECTION_MODES:
                errors["base"] = "invalid_mode"
            elif mode == MODE_LAN_ONLY and current != MODE_LAN_ONLY:
                coordinator = self.config_entry.runtime_data
                devices = coordinator.data or {}
                if not devices or any(not dev.local_key for dev in devices.values()):
                    errors["base"] = "lan_cache_missing"
                else:
                    # Persist current metadata before the config entry reloads.
                    if not await coordinator.async_prepare_lan_only():
                        errors["base"] = "lan_cache_missing"
            if not errors:
                if mode == MODE_CLOUD_ONLY:
                    return await self.async_step_cloud_polling()
                return self.async_create_entry(title="", data={
                    **self.config_entry.options, CONF_CONNECTION_MODE: mode})
        labels = ({"hybrid": "Hybrid (LAN bevorzugt)", "lan_only": "Nur LAN", "cloud_only": "Nur Cloud"}
                  if self.hass.config.language.split("-")[0] == "de" else
                  {"hybrid": "Hybrid (LAN preferred)", "lan_only": "LAN only", "cloud_only": "Cloud only"})
        return self.async_show_form(step_id="operating_mode", errors=errors, data_schema=vol.Schema({
            vol.Required(CONF_CONNECTION_MODE, default=current): SelectSelector(
                SelectSelectorConfig(options=[{"value": value, "label": labels[value]} for value in CONNECTION_MODES],
                                     translation_key=CONF_CONNECTION_MODE,
                                     mode=SelectSelectorMode.LIST))}))

    async def async_step_cloud_polling(self, user_input: dict[str, Any] | None = None):
        """Show the polling setting only when Cloud-only was selected."""
        errors = {}
        current = normalize_cloud_poll_interval(
            self.config_entry.options.get(CONF_CLOUD_POLL_INTERVAL))
        if user_input is not None:
            value = user_input.get(CONF_CLOUD_POLL_INTERVAL)
            if value not in tuple(str(n) for n in CLOUD_POLL_INTERVALS):
                errors["base"] = "invalid_poll_interval"
            else:
                return self.async_create_entry(title="", data={
                    **self.config_entry.options,
                    CONF_CONNECTION_MODE: MODE_CLOUD_ONLY,
                    CONF_CLOUD_POLL_INTERVAL: int(value)})
        german = self.hass.config.language.split("-")[0] == "de"
        options = [{"value": str(n), "label": (
            f"{n} {'Sekunde' if n == 1 else 'Sekunden'}" if german
            else f"{n} {'second' if n == 1 else 'seconds'}"
        )} for n in CLOUD_POLL_INTERVALS]
        return self.async_show_form(
            step_id="cloud_polling", errors=errors,
            data_schema=vol.Schema({
                vol.Required(CONF_CLOUD_POLL_INTERVAL, default=str(current)):
                    SelectSelector(SelectSelectorConfig(
                        options=options, mode=SelectSelectorMode.LIST,
                        translation_key=CONF_CLOUD_POLL_INTERVAL))}))
