"""Event-loop confined exclusive physical-device reservations.

Keys must be canonical device IDs resolved by trusted internal callers,
not entity IDs, addresses or user-provided aliases. No hardware I/O.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from uuid import uuid4


@dataclass(frozen=True, slots=True)
class DeviceLease:
    """Opaque reservation token, independent of audio source generation."""

    device_id: str
    entry_id: str
    session_id: str
    generation: str


@dataclass(slots=True)
class _Reservation:
    lease: DeviceLease
    retiring: bool = False


class DeviceOwnership:
    """One reservation per physical device across all config entries."""

    def __init__(self) -> None:
        self._devices: dict[str, _Reservation] = {}
        self._sealed = False
        self._guard: Callable[[str], bool] | None = None

    def set_acquisition_guard(self, guard: Callable[[str], bool]) -> None:
        """Install the persistent recovery gate before first acquisition."""
        if self._guard is not None or self._devices:
            raise RuntimeError("Ownership guard already configured or in use")
        self._guard = guard

    def acquire(self, device_id: str, entry_id: str, session_id: str) -> DeviceLease:
        if self._sealed:
            raise RuntimeError("Device ownership is sealed")
        if any(not isinstance(value, str) or not value.strip() for value in
               (device_id, entry_id, session_id)):
            raise ValueError("Invalid ownership identity")
        current = self._devices.get(device_id)
        if current is not None:
            if (
                not current.retiring
                and current.lease.entry_id == entry_id
                and current.lease.session_id == session_id
            ):
                return current.lease
            raise RuntimeError("Device already reserved")
        if self._guard is not None and not self._guard(device_id):
            raise RuntimeError("Device recovery unavailable or pending")
        lease = DeviceLease(device_id, entry_id, session_id, uuid4().hex)
        self._devices[device_id] = _Reservation(lease)
        return lease

    def permits_output(self, lease: DeviceLease) -> bool:
        current = self._devices.get(lease.device_id)
        return (
            not self._sealed
            and current is not None
            and current.lease == lease
            and not current.retiring
        )

    def begin_retire(self, lease: DeviceLease) -> bool:
        """Fence new output while retaining ownership for cleanup/restore."""
        current = self._devices.get(lease.device_id)
        if current is None or current.lease != lease:
            return False
        current.retiring = True
        return True

    def release(self, lease: DeviceLease) -> bool:
        """Release only after the caller has completed required cleanup."""
        current = self._devices.get(lease.device_id)
        if current is None or current.lease != lease or not current.retiring:
            return False
        del self._devices[lease.device_id]
        return True

    def leases_for_entry(self, entry_id: str) -> tuple[DeviceLease, ...]:
        return tuple(
            current.lease for current in self._devices.values()
            if current.lease.entry_id == entry_id
        )

    def seal(self) -> None:
        """Block all new leases and output without discarding recovery claims."""
        self._sealed = True
        for current in self._devices.values():
            current.retiring = True

    @property
    def count(self) -> int:
        return len(self._devices)
