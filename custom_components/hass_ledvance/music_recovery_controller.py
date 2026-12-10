"""Internal recovery controller with serialized device operations.

Adapters must await actual completion of I/O, including cancellation cleanup.
Only trusted callers may supply a canonical device ID and adapter.
No automatic startup restore or HA command integration is enabled here.
"""
from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Protocol

from .music_ownership import DeviceLease, DeviceOwnership
from .music_recovery import RecoveryJournal, RecoveryRecord, Snapshot


class ExternalDeviceChange(RuntimeError):
    """Observed external power or mode change; never restore over it."""


class RecoveryDevice(Protocol):
    async def read_dps(self) -> dict: ...
    async def write_dps(self, values: dict) -> None: ...


class RecoveryController:
    """Serialize start, music operations and verified restoration."""

    def __init__(self, ownership: DeviceOwnership, journal: RecoveryJournal) -> None:
        self._ownership = ownership
        self._journal = journal
        # Fixed stripes bound memory while allowing unrelated devices to progress.
        self._locks = tuple(asyncio.Lock() for _ in range(64))

    def _lock_for(self, device_id: str) -> asyncio.Lock:
        return self._locks[hash(device_id) % len(self._locks)]

    def _record(self, device_id: str) -> RecoveryRecord:
        for record in self._journal.pending():
            if record.lease.device_id == device_id:
                return record
        raise RuntimeError("No pending device recovery")

    async def prepare(
        self, device_id: str, entry_id: str, session_id: str, adapter: RecoveryDevice
    ) -> DeviceLease:
        async with self._lock_for(device_id):
            lease = self._ownership.acquire(device_id, entry_id, session_id)
            if self._journal.permits_output(lease):
                return lease
            try:
                snapshot = Snapshot.from_dps(await adapter.read_dps())
                await self._journal.prepare(lease, snapshot)
            except BaseException:
                # A cancelled/ambiguous save may already have persisted a record.
                # Retain the fence rather than guess whether cleanup is safe.
                self._ownership.begin_retire(lease)
                if self._journal.can_acquire(device_id):
                    self._ownership.release(lease)
                raise
            return lease

    async def execute(
        self, lease: DeviceLease, operation: Callable[[], Awaitable[None]]
    ) -> None:
        """Check both fences inside the I/O serialization boundary."""
        async with self._lock_for(lease.device_id):
            if not self._journal.permits_output(lease):
                raise RuntimeError("Music output not permitted")
            try:
                await operation()
            except ExternalDeviceChange:
                await self._journal.supersede(lease)
                raise
            except BaseException:
                self._ownership.begin_retire(lease)
                raise

    async def override(self, device_id: str, operation: Callable[[], Awaitable[None]]) -> None:
        """Serialize explicit user intent against music and restore.

        Persist the superseded marker before sending the replacement.
        On failure retain the marker and reservation for reconciliation.
        """
        async with self._lock_for(device_id):
            record = next((r for r in self._journal.pending()
                           if r.lease.device_id == device_id), None)
            if record is None:
                await operation()
                return
            await self._journal.supersede(record.lease)
            await operation()
            current = self._record(device_id)
            await self._journal.resolve(current, verified=True)
            self._ownership.release(record.lease)

    async def override_command(
        self, device_id: str, build: Callable[[], dict],
        operation: Callable[[dict], Awaitable[str | None]],
        detach: Callable[[DeviceLease], Awaitable[None]],
    ) -> str | None:
        """Evaluate intent inside the fence; only confirmed LAN resolves recovery."""
        async with self._lock_for(device_id):
            values = build()
            if not values:
                return None
            record = next((r for r in self._journal.pending()
                           if r.lease.device_id == device_id), None)
            if record is None:
                return await operation(values)
            await self._journal.supersede(record.lease)
            await detach(record.lease)
            result = await operation(values)
            if result == "lan":
                await self._journal.resolve(self._record(device_id), verified=True)
                self._ownership.release(record.lease)
            return result

    async def reconcile(self, device_id: str, adapter: RecoveryDevice) -> str:
        """Clear an already restored snapshot; otherwise require explicit action."""
        async with self._lock_for(device_id):
            record = next((r for r in self._journal.pending()
                           if r.lease.device_id == device_id), None)
            if record is None:
                return "clear"
            if self._ownership.permits_output(record.lease):
                return "active"
            if record.disposition == "superseded":
                return "superseded"
            try:
                observed = await adapter.read_dps()
                actual = Snapshot.from_dps(observed)
            except Exception:
                return "unverified"
            if actual != record.snapshot:
                return "conflict"
            await self._journal.resolve(record, verified=True)
            self._ownership.release(record.lease)
            return "already_restored"

    async def verify_active_or_supersede(self, lease: DeviceLease, adapter: RecoveryDevice) -> bool:
        """Do not restore over a detected external power/mode change."""
        async with self._lock_for(lease.device_id):
            record = self._record(lease.device_id)
            if record.lease != lease or record.disposition != "restore":
                return False
            observed = await adapter.read_dps()
            if type(observed.get("20")) is not bool or not isinstance(observed.get("21"), str):
                raise OSError("Device mode readback unavailable")
            if observed["20"] is False or observed["21"] != "music":
                if all(observed.get(k) == v for k, v in record.snapshot.dps().items()):
                    await self._journal.resolve(record, verified=True)
                    self._ownership.release(lease)
                else:
                    await self._journal.supersede(lease)
                return False
            return True

    async def restore(
        self, device_id: str, adapter: RecoveryDevice, *, expected_lease: DeviceLease
    ) -> None:
        """Explicit restore only; callers must reconcile external changes first."""
        async with self._lock_for(device_id):
            record = self._record(device_id)
            if record.lease != expected_lease or record.disposition != "restore":
                raise RuntimeError("Recovery record changed or superseded")
            self._ownership.begin_retire(record.lease)
            values = record.snapshot.dps()
            # Restore parameters before the operating mode and final power state.
            # If originally off, switch off first to avoid an unwanted light flash.
            if not record.snapshot.switch:
                await adapter.write_dps({"20": False})
            await adapter.write_dps({key: values[key] for key in ("22", "23", "24", "25")})
            await adapter.write_dps({"21": values["21"]})
            await adapter.write_dps({"20": values["20"]})
            actual = Snapshot.from_dps(await adapter.read_dps())
            if actual != record.snapshot:
                raise RuntimeError("Recovery readback mismatch")
            await self._journal.resolve(record, verified=True)
            self._ownership.release(record.lease)
