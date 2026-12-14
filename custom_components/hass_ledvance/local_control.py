"""Local device control via tinytuya with cloud fallback."""
from __future__ import annotations

import asyncio
import logging
import re
import threading
import time

from homeassistant.core import HomeAssistant

from .api import TuyaAPI
from .coordinator import CoordinatorDeviceData

_LOGGER = logging.getLogger(__name__)

_LOCAL_TIMEOUT = 3  # seconds to wait for local response
_READBACK_ATTEMPTS = 2
_READBACK_RETRY_DELAY = 0.1


async def async_send_command(
    hass: HomeAssistant,
    api: TuyaAPI,
    device: CoordinatorDeviceData,
    dps_dict: dict,
    io_lock: threading.Lock,
    *, allow_cloud: bool = True, allow_lan: bool = True,
    cloud_io_lock: asyncio.Lock | None = None,
) -> str | bool:
    """Send a DPS command, trying local first and falling back to cloud.

    dps_dict uses DPS number strings as keys, e.g. {"1": True, "3": 500}.
    Returns "lan" on DPS confirmation, "cloud" on cloud acceptance, False otherwise.
    """
    if allow_lan and device.lan_ip and device.local_key and device.version:
        try:
            success = await hass.async_add_executor_job(
                _send_local_locked,
                io_lock,
                device.device_id,
                device.lan_ip,
                device.local_key,
                device.version,
                dps_dict,
                {str(device.dps_map[code]) for code in ("colour_data", "colour_data_v2", "scene_data", "scene_data_v2") if code in device.dps_map},
            )
            if success == "confirmed":
                _LOGGER.debug(
                    "Local command sent to %s (%s): %s",
                    device.name,
                    device.lan_ip,
                    dps_dict,
                )
                return "lan"
            if success == "unconfirmed":
                _LOGGER.warning("Local command not confirmed for %s; no cloud replay", device.name)
                return False
            _LOGGER.debug(
                "Local command failed for %s", device.name
            )
        except Exception as exc:  # noqa: BLE001
            _LOGGER.debug(
                "Local control error for %s (%s): %s; outcome unknown",
                device.name,
                device.lan_ip,
                type(exc).__name__,
            )
            return False

    if not allow_cloud or getattr(api, "auth_rejected", False) is True:
        _LOGGER.debug("Cloud fallback disabled for %s", device.name)
        return False

    # Cloud fallback
    try:
        async def send_cloud():
            if getattr(api, "auth_rejected", False) is True:
                return False
            return await hass.async_add_executor_job(
                api.set_dps, device.device_id, device.gateway_id, dps_dict,
            )

        if cloud_io_lock is None:
            accepted = await send_cloud()
        else:
            async with cloud_io_lock:
                accepted = await send_cloud()
        if not accepted:
            return False
        _LOGGER.debug(
            "Cloud command sent to %s: %s", device.name, dps_dict
        )
        return "cloud"
    except Exception as exc:  # noqa: BLE001
        _LOGGER.error(
            "Cloud command failed for %s: %s", device.name, exc
        )
        return False


def _send_local_locked(io_lock, *args) -> str:
    with io_lock:
        return _send_local(*args)


def _response_dps(response: object) -> dict:
    if not isinstance(response, dict) or "Error" in response or str(response.get("Err", 0)) != "0":
        return {}
    raw = response.get("dps")
    return {str(k): v for k, v in raw.items()} if isinstance(raw, dict) else {}


def _matches(expected, actual, hex_value: bool) -> bool:
    if type(expected) is not type(actual):
        return False
    if hex_value and isinstance(expected, str) and isinstance(actual, str):
        if re.fullmatch(r"[0-9a-fA-F]+", expected) and re.fullmatch(r"[0-9a-fA-F]+", actual):
            return expected.lower() == actual.lower()
    return expected == actual


def _missing(target: dict, observed: dict, hex_dps: set[str]) -> list[str]:
    return [k for k, v in target.items() if k not in observed or not _matches(v, observed[k], k in hex_dps)]


def _send_local(
    device_id: str,
    ip: str,
    local_key: str,
    version: str,
    dps_dict: dict,
    hex_dps: set[str],
) -> str:
    """Verify requested DPS while holding the same I/O lock as the write.

    Return confirmed, unconfirmed (never replay via cloud), or failed
    (legacy cloud fallback for transport/setup errors).
    """
    try:
        import tinytuya
        device = tinytuya.OutletDevice(
            dev_id=device_id, address=ip, local_key=local_key, version=float(version),
        )
        device.set_socketTimeout(_LOCAL_TIMEOUT)
        device.set_socketRetryLimit(1)
        device.set_socketRetryDelay(0)
    except Exception:
        _LOGGER.debug("LAN command setup failed for %s", device_id)
        return "failed"

    target = {str(k): v for k, v in dps_dict.items()}
    try:
        result = device.set_multiple_values(dps_dict, nowait=False)
    except Exception:
        _LOGGER.debug("LAN write exception for %s; outcome unknown", device_id)
        result = None
    observed = _response_dps(result)
    missing = _missing(target, observed, hex_dps)
    if not missing:
        _LOGGER.debug("LAN confirmation direct for %s: DPS %s", device_id, sorted(target))
        return "confirmed"

    _LOGGER.debug("LAN confirmation pending for %s: DPS %s", device_id, missing)
    _LOGGER.debug("LAN confirmation target for %s: %s; ACK DPS: %s", device_id, target, observed)
    # Keep ACK values, but let subsequent observations override them.
    # Never resend the write. Both readback rounds remain under the I/O lock.
    for attempt in range(1, _READBACK_ATTEMPTS + 1):
        if attempt > 1:
            _LOGGER.debug("LAN confirmation retry for %s: attempt %d, DPS %s", device_id, attempt, missing)
            time.sleep(_READBACK_RETRY_DELAY)
        ids = [int(k) for k in missing if k.isdigit() and 1 <= int(k) <= 255]
        try:
            if ids:
                device.add_dps_to_request(ids)
                readback = _response_dps(device.updatedps(ids))
                _LOGGER.debug("LAN confirmation updatedps for %s: attempt %d, DPS %s", device_id, attempt, readback)
                observed.update(readback)
        except Exception:
            _LOGGER.debug("LAN confirmation updatedps failed for %s: attempt %d", device_id, attempt)
        if _missing(target, observed, hex_dps):
            try:
                device.add_dps_to_request([int(k) for k in target if k.isdigit() and 1 <= int(k) <= 255])
                readback = _response_dps(device.status())
                _LOGGER.debug("LAN confirmation status for %s: attempt %d, DPS %s", device_id, attempt, readback)
                observed.update(readback)
            except Exception:
                _LOGGER.debug("LAN confirmation status failed for %s: attempt %d", device_id, attempt)
        missing = _missing(target, observed, hex_dps)
        if not missing:
            _LOGGER.debug("LAN confirmation readback for %s: DPS %s (attempt %d)", device_id, sorted(target), attempt)
            return "confirmed"
    # A connection failure reported by TinyTuya permits the original fallback.
    # All other uncertain outcomes must not cause a second write via cloud.
    if isinstance(result, dict) and str(result.get("Err")) == "901" and not observed:
        return "failed"
    _LOGGER.warning("LAN confirmation incomplete for %s: DPS %s; target=%s; observed=%s", device_id, missing, target, {k: observed[k] for k in target if k in observed})
    return "unconfirmed"
