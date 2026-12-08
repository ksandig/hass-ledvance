"""Persistent write-ahead recovery journal for music device sessions.

The caller must hold the exclusive device lease and serialize actual I/O.
No device access is performed here. Failed/ambiguous persistence disables
journal use until an explicit reload reconciles disk state.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Protocol

from .music_ownership import DeviceLease, DeviceOwnership


class JournalBackend(Protocol):
    async def async_load(self) -> dict | None: ...
    async def async_save(self, data: dict) -> None: ...


@dataclass(frozen=True, slots=True)
class Snapshot:
    """Exact original DP20-25 values; no keys, credentials or network addresses."""

    switch: bool
    mode: str
    brightness: int
    temperature: int
    colour: str
    scene: str

    def __post_init__(self) -> None:
        if type(self.switch) is not bool or self.mode not in ("white", "colour", "scene"):
            raise ValueError("Unsupported initial light state")
        for value in (self.brightness, self.temperature):
            if type(value) is not int or not 0 <= value <= 1000:
                raise ValueError("Invalid snapshot level")
        for value in (self.colour, self.scene):
            if not isinstance(value, str) or not value or len(value) > 65536:
                raise ValueError("Invalid snapshot payload")
            if len(value) % 2 or any(c not in "0123456789abcdefABCDEF" for c in value):
                raise ValueError("Snapshot payload is not hexadecimal")

    @classmethod
    def from_dps(cls, dps: dict) -> Snapshot:
        """Require complete state, never invent defaults for missing DPs."""
        return cls(*(dps[str(i)] for i in range(20, 26)))

    def dps(self) -> dict:
        return dict(zip(
            ("20", "21", "22", "23", "24", "25"),
            (self.switch, self.mode, self.brightness, self.temperature, self.colour, self.scene),
            strict=True,
        ))


@dataclass(frozen=True, slots=True)
class RecoveryRecord:
    lease: DeviceLease
    snapshot: Snapshot
    disposition: str = "restore"


class RecoveryJournal:
    """One pending record per physical device, serialized durable transitions."""

    def __init__(self, backend: JournalBackend, ownership: DeviceOwnership) -> None:
        self._backend = backend
        self._ownership = ownership
        self._records: dict[str, RecoveryRecord] = {}
        self._lock = asyncio.Lock()
        self._loaded = False
        self._healthy = False

    def _require_ready(self) -> None:
        if not self._loaded or not self._healthy:
            raise RuntimeError("Recovery journal unavailable")

    async def async_load(self) -> None:
        async with self._lock:
            self._loaded = self._healthy = False
            raw = await self._backend.async_load()
            records = {}
            if raw is not None:
                if not isinstance(raw, dict) or type(raw.get("schema")) is not int or raw["schema"] != 1:
                    raise ValueError("Unsupported recovery schema")
                for row in raw["records"]:
                    lease = DeviceLease(**row["lease"])
                    if any(not isinstance(v, str) or not v.strip() for v in (
                        lease.device_id, lease.entry_id, lease.session_id, lease.generation,
                    )):
                        raise ValueError("Invalid stored lease")
                    if lease.device_id in records:
                        raise ValueError("Duplicate recovery device")
                    disposition = row["disposition"]
                    if disposition not in ("restore", "superseded"):
                        raise ValueError("Invalid recovery disposition")
                    records[lease.device_id] = RecoveryRecord(
                        lease, Snapshot.from_dps(row["dps"]), disposition
                    )
            self._records = records
            self._loaded = self._healthy = True

    async def _save(self, records: dict[str, RecoveryRecord]) -> None:
        data = {"schema": 1, "records": [
            {
                "lease": {
                    "device_id": r.lease.device_id, "entry_id": r.lease.entry_id,
                    "session_id": r.lease.session_id, "generation": r.lease.generation,
                },
                "dps": r.snapshot.dps(),
                "disposition": r.disposition,
            }
            for r in records.values()
        ]}
        self._healthy = False
        task = asyncio.create_task(self._backend.async_save(data))
        cancelled = False
        while not task.done():
            try:
                await asyncio.shield(task)
            except asyncio.CancelledError:
                cancelled = True
        task.result()
        self._records = records
        self._healthy = True
        if cancelled:
            raise asyncio.CancelledError

    def can_acquire(self, device_id: str) -> bool:
        """No new ownership before successful load or while recovery is pending."""
        return self._loaded and self._healthy and device_id not in self._records

    def pending(self) -> tuple[RecoveryRecord, ...]:
        self._require_ready()
        return tuple(self._records.values())

    def permits_output(self, lease: DeviceLease) -> bool:
        record = self._records.get(lease.device_id)
        return bool(
            self._loaded and self._healthy and record is not None
            and record.lease == lease and record.disposition == "restore"
            and self._ownership.permits_output(lease)
        )

    async def prepare(self, lease: DeviceLease, snapshot: Snapshot) -> None:
        """Persist original state before any modification is permitted."""
        async with self._lock:
            self._require_ready()
            if not self._ownership.permits_output(lease):
                raise RuntimeError("Inactive device lease")
            if lease.device_id in self._records:
                raise RuntimeError("Pending recovery must be resolved first")
            await self._save({**self._records, lease.device_id: RecoveryRecord(lease, snapshot)})

    async def supersede(self, lease: DeviceLease) -> None:
        """Durably disable old restore before an intentional replacement command."""
        async with self._lock:
            self._require_ready()
            record = self._records.get(lease.device_id)
            if record is None or record.lease != lease:
                raise RuntimeError("Unknown recovery lease")
            if record.disposition == "superseded":
                return
            # After restart a persisted record may have no in-memory lease.
            self._ownership.begin_retire(lease)
            await self._save({
                **self._records, lease.device_id: RecoveryRecord(lease, record.snapshot, "superseded")
            })

    async def resolve(self, record: RecoveryRecord, *, verified: bool) -> None:
        """Remove only the exact pending record after verified caller resolution."""
        async with self._lock:
            self._require_ready()
            if verified is not True or self._records.get(record.lease.device_id) != record:
                raise RuntimeError("Recovery has not been verified")
            if self._ownership.permits_output(record.lease):
                raise RuntimeError("Retire the device before resolving recovery")
            records = self._records.copy()
            del records[record.lease.device_id]
            await self._save(records)
