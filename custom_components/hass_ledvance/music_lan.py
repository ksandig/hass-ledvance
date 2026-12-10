"""LAN-only DP27 transport for explicitly authorized music devices.

No cloud fallback, automatic activation, or device discovery. The caller
must use RecoveryController for ownership and journal fencing.
"""
from __future__ import annotations

import asyncio
from collections.abc import Callable
from threading import Lock
from time import monotonic
from typing import TypeVar

from homeassistant.core import HomeAssistant

from .music_codec import MusicFrame
from .music_recovery_controller import ExternalDeviceChange
from .local_control import _response_dps

T = TypeVar("T")


class MusicLANAdapter:
    """Use a trusted client factory and the existing device I/O lock."""

    def __init__(
        self, hass: HomeAssistant, factory: Callable, io_lock: Lock,
        *, validate: Callable[[], None] | None = None, monitor_mode: bool = False,
    ) -> None:
        self._hass = hass
        self._factory = factory
        self._io_lock = io_lock
        self._validate = validate
        self._monitor_mode = monitor_mode
        self._last_mode_check = float('-inf')

    async def _invoke(self, operation: Callable[[], T]) -> T:
        if self._validate is not None:
            self._validate()

        def locked() -> T:
            with self._io_lock:
                return operation()

        # Executor cancellation does not stop synchronous socket operations.
        # Keep the caller's serialization fence until the actual job completes.
        task = asyncio.ensure_future(self._hass.async_add_executor_job(locked))
        cancelled = False
        while not task.done():
            try:
                await asyncio.shield(task)
            except asyncio.CancelledError:
                cancelled = True
        result = task.result()
        if cancelled:
            raise asyncio.CancelledError
        return result

    @staticmethod
    def _check(result: object, *, unconfirmed: bool = False) -> None:
        if isinstance(result, dict):
            if "Error" in result or str(result.get("Err", 0)) != "0":
                raise OSError("LAN command rejected")
            return
        if unconfirmed and result is None:
            return
        raise OSError("Unexpected LAN response")

    async def read_dps(self) -> dict:
        def read() -> dict:
            device = self._factory()
            device.add_dps_to_request(list(range(20, 26)))
            result = device.status()
            self._check(result)
            values = _response_dps(result)
            if not values:
                raise OSError("No LAN readback")
            return values

        return await self._invoke(read)

    async def write_dps(self, values: dict) -> None:
        """Restore or mode control; final verification belongs to controller."""
        if not values or not set(values) <= {"20", "21", "22", "23", "24", "25"}:
            raise ValueError("Unsupported recovery DPS")
        target = values.copy()

        def write() -> None:
            self._check(self._factory().set_multiple_values(target, nowait=False))

        await self._invoke(write)

    def _check_mode(self, device) -> None:
        device.add_dps_to_request([20, 21])
        result = device.status()
        self._check(result)
        observed = _response_dps(result)
        if type(observed.get("20")) is not bool or not isinstance(observed.get("21"), str):
            raise OSError("Music mode readback unavailable")
        if observed["20"] is False or observed["21"] != "music":
            raise ExternalDeviceChange("Device left music mode")
        self._last_mode_check = monotonic()

    async def check_active(self) -> None:
        """Read-only monitoring also during audio gaps or suppressed output."""
        if not self._monitor_mode or monotonic() - self._last_mode_check < 2.0:
            return

        def check():
            if monotonic() - self._last_mode_check >= 2.0:
                self._check_mode(self._factory())

        await self._invoke(check)

    async def send_frame(self, frame: MusicFrame, *, expires_at: float) -> bool:
        """Return True only for an attempted, unconfirmed local frame.

        Expiry is checked after acquiring the synchronous device lock, so
        frames delayed behind other LAN operations are not replayed.
        """
        payload = frame.encode()

        def send() -> bool:
            if not monotonic() < expires_at:
                return False
            device = self._factory()
            if self._monitor_mode and monotonic() - self._last_mode_check >= 2.0:
                self._check_mode(device)
            if not monotonic() < expires_at:
                return False
            self._check(device.set_multiple_values({"27": payload}, nowait=True), unconfirmed=True)
            return True

        return await self._invoke(send)


def tiny_tuya_factory(device_id: str, ip: str, local_key: str, version: str) -> Callable:
    """Construct clients only inside executor jobs; never log credentials."""
    def factory():
        import tinytuya

        device = tinytuya.OutletDevice(
            dev_id=device_id, address=ip, local_key=local_key, version=float(version),
        )
        device.set_socketTimeout(3)
        device.set_socketRetryLimit(1)
        device.set_socketRetryDelay(0)
        return device

    return factory
