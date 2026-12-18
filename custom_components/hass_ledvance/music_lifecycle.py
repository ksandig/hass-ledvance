"""HA lifecycle ownership for inactive-by-default music runtimes."""
from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable

from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import Event, HomeAssistant, callback

from .const import DOMAIN
from .music_output import DeviceOutput, FrameAdapter
from .music_effect_engine import Settings
from .music_sessions import SourceKey, Producer
from .music_ownership import DeviceLease, DeviceOwnership
from .music_recovery import RecoveryJournal
from .music_recovery_controller import RecoveryController, RecoveryDevice
from .music_storage import HARecoveryBackend
from .music_runtime import MusicRuntime, Worker
from .music_quota import MusicQuota
from .music_stream_sources import AuthorizedStreams, check_decoder_dependencies
from .music_live_worker import LiveAnalysisWorker

# Separate storage: existing DOMAIN mapping contains only coordinators.
MUSIC_DATA = f"{DOMAIN}_music"
_LOGGER = logging.getLogger(__name__)


async def _finish_transaction(operation):
    """Drain a transaction through repeated caller cancellation."""
    task = asyncio.create_task(operation)
    cancelled = False
    while not task.done():
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError:
            cancelled = True
    result = task.result()
    return result, cancelled


class MusicLifecycle:
    """Own entry-scoped runtimes and one HA stop subscription."""

    def __init__(self, hass: HomeAssistant, worker: Worker | None = None) -> None:
        self.streams = AuthorizedStreams()
        self._hass = hass
        self._managed_worker = worker is None
        self._worker = worker if worker is not None else LiveAnalysisWorker(self.streams.resolve)
        self.quota = MusicQuota()
        self.ownership = DeviceOwnership()
        self.recovery = RecoveryJournal(HARecoveryBackend(hass), self.ownership)
        self.ownership.set_acquisition_guard(self.recovery.can_acquire)
        self.controller = RecoveryController(self.ownership, self.recovery)
        self._recovery_enabled = False
        self._startup_checked = False
        self._startup_lock = asyncio.Lock()
        self._adapters: dict[DeviceLease, RecoveryDevice] = {}
        self._outputs: dict[DeviceLease, asyncio.Task[None]] = {}
        self._activated: set[DeviceLease] = set()
        self._watchdog_cleanups: dict[DeviceLease, asyncio.Task[None]] = {}
        self._device_session_lock = asyncio.Lock()
        self._entries: dict[str, MusicRuntime] = {}
        self._closing: dict[str, asyncio.Task[None]] = {}
        self._stopped = False
        self._unsubscribe: Callable[[], None] | None = hass.bus.async_listen_once(
            EVENT_HOMEASSISTANT_STOP, self._async_stop
        )

    async def _admit_source(self, source: SourceKey) -> None:
        if source.mode != "hybrid" or not self._managed_worker:
            return
        self.streams.resolve(source)
        await self._hass.async_add_executor_job(check_decoder_dependencies)
        # Recheck after the executor await; authorization may have changed.
        self.streams.resolve(source)

    @property
    def recovery_enabled(self) -> bool:
        return self._recovery_enabled or self._startup_checked

    async def async_load_recovery(self) -> None:
        """Explicitly load recovery before enabling physical device acquisition."""
        async with self._startup_lock:
            if self._recovery_enabled:
                return
            await self.recovery.async_load()
            self._recovery_enabled = True

    async def async_startup_recovery(self) -> None:
        """Load journal once before normal entity commands become available."""
        async with self._startup_lock:
            if self._startup_checked:
                return
            try:
                if not self._recovery_enabled:
                    await self.recovery.async_load()
                    self._recovery_enabled = True
            except Exception:
                # Ordinary HA controls must remain usable; physical music is blocked.
                # No automatic restore can run against an unreadable journal.
                _LOGGER.error("Music recovery journal unavailable; physical music disabled")
            self._startup_checked = True

    async def async_reconcile_device(self, device_id: str, adapter: RecoveryDevice) -> str:
        """Read-only startup reconciliation, never overwrite a changed state."""
        if not self._recovery_enabled:
            raise RuntimeError("Recovery journal unavailable")
        return await self.controller.reconcile(device_id, adapter)

    async def async_revoke_source(self, source: SourceKey) -> None:
        """Fence and stop managed devices before draining revoked sources."""
        async def transaction():
            async with self._device_session_lock:
                self.streams.revoke(source)
                targets = [
                    lease for lease in self._adapters
                    if (runtime := self._entries.get(lease.entry_id)) is not None
                    and runtime.source_for(lease.device_id) == source
                ]
                for lease in targets:
                    self.ownership.begin_retire(lease)
                errors = []
                for lease in targets:
                    try:
                        await self._stop_device_locked(lease)
                    except Exception as exc:
                        errors.append(exc)
                for runtime in self._entries.values():
                    await runtime.revoke_source(source)
                if errors:
                    raise RuntimeError("Stream revoked; device recovery pending") from errors[0]

        _, cancelled = await _finish_transaction(transaction())
        if cancelled:
            raise asyncio.CancelledError

    async def async_prepare_device(
        self, entry_id: str, device_id: str, session_id: str, adapter: RecoveryDevice
    ) -> DeviceLease:
        """Register preparation; a cancelled caller cannot orphan the lease."""
        lease, cancelled = await _finish_transaction(
            self._prepare_device(entry_id, device_id, session_id, adapter)
        )
        if cancelled:
            await _finish_transaction(self._stop_device(lease))
            raise asyncio.CancelledError
        return lease

    async def _prepare_device(self, entry_id, device_id, session_id, adapter):
        async with self._device_session_lock:
            if not self._recovery_enabled or self.get(entry_id) is None:
                raise RuntimeError("Physical music session unavailable")
            lease = await self.controller.prepare(device_id, entry_id, session_id, adapter)
            self._adapters.setdefault(lease, adapter)
            if self._stopped or entry_id in self._closing:
                self.ownership.begin_retire(lease)
                raise RuntimeError("Music lifecycle stopping during preparation")
            return lease

    async def async_start_device(
        self, entry_id: str, device_id: str, session_id: str,
        adapter: RecoveryDevice | FrameAdapter, source: SourceKey, settings: Settings,
        *, authorize: Callable[[], None] | None = None,
    ) -> tuple[DeviceLease, Producer]:
        """Complete activation or roll back even when the caller disappears."""
        result, cancelled = await _finish_transaction(
            self._start_device(entry_id, device_id, session_id, adapter, source, settings, authorize)
        )
        if cancelled:
            await _finish_transaction(self._stop_device(result[0]))
            raise asyncio.CancelledError
        return result

    async def async_switch_source(self, lease: DeviceLease, source: SourceKey) -> Producer:
        """Switch an active managed device after draining its current I/O boundary.

        No device writes, new snapshot, or replacement output task.
        Callers must use this method rather than raw runtime.attach for a
        managed physical device.
        """
        async def transaction():
            async with self._device_session_lock:
                runtime = self.get(lease.entry_id)
                if runtime is None or lease not in self._outputs or not self.recovery.permits_output(lease):
                    raise RuntimeError("Physical music session unavailable")
                await self._admit_source(source)
                producer = None

                async def switch():
                    nonlocal producer
                    producer = await runtime.attach(lease.device_id, source)

                await self.controller.execute(lease, switch)
                return producer

        result, cancelled = await _finish_transaction(transaction())
        if cancelled:
            raise asyncio.CancelledError
        return result

    async def _start_device(
        self, entry_id: str, device_id: str, session_id: str,
        adapter: RecoveryDevice | FrameAdapter, source: SourceKey, settings: Settings,
        authorize: Callable[[], None] | None,
    ) -> tuple[DeviceLease, Producer]:
        async with self._device_session_lock:
            runtime = self.get(entry_id)
            if runtime is None or not self._recovery_enabled:
                raise RuntimeError("Physical music session unavailable")
            if any(lease.device_id == device_id for lease in self._adapters):
                raise RuntimeError("Device session already prepared")
            await self._admit_source(source)
            if authorize:
                authorize()
            attempted = False
            lease = await self.controller.prepare(device_id, entry_id, session_id, adapter)
            self._adapters[lease] = adapter
            try:
                producer = await runtime.attach(device_id, source)
                runtime.configure_effect(device_id, settings)

                async def activate():
                    nonlocal attempted
                    if authorize:
                        authorize()
                    attempted = True
                    await adapter.write_dps({"21": "music", "20": True})
                    state = await adapter.read_dps()
                    if state.get("21") != "music" or state.get("20") is not True:
                        raise RuntimeError("Music mode not confirmed")

                await self.controller.execute(lease, activate)
                if self.get(entry_id) is not runtime:
                    raise RuntimeError("Music lifecycle stopping")
                output = DeviceOutput(runtime, self.controller, lease, adapter, self._watchdog_stop)
                task = asyncio.create_task(output.run())
                self._outputs[lease] = task
                self._activated.add(lease)
                task.add_done_callback(lambda done: self._output_done(lease, done))
                return lease, producer
            except BaseException:
                self.ownership.begin_retire(lease)
                # Retain the adapter and journal if cleanup cannot finish.
                await runtime.detach(device_id)
                record = next((r for r in self.recovery.pending() if r.lease == lease), None)
                if record is not None and record.disposition == "restore":
                    if attempted:
                        await self.controller.restore(device_id, adapter, expected_lease=lease)
                    else:
                        # Preparation only read state. Never write a snapshot back
                        # when authorization was lost before the first command.
                        await self.recovery.resolve(record, verified=True)
                        self.ownership.release(lease)
                self._adapters.pop(lease, None)
                raise

    def _output_done(self, lease: DeviceLease, task: asyncio.Task[None]) -> None:
        if self._outputs.get(lease) is task:
            self._outputs.pop(lease, None)
        if not task.cancelled() and task.exception() is not None:
            _LOGGER.warning("Music output stopped with pending error for device %s", lease.device_id)

    async def _drain_output(self, lease: DeviceLease) -> None:
        task = self._outputs.get(lease)
        if task is None or task is asyncio.current_task():
            return
        # The task may already be awaiting async_stop_device. Cancel it rather
        # than wait for a callback that needs the session lock held by caller.
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    async def _watchdog_stop(self, lease: DeviceLease) -> None:
        """Fence immediately and schedule cleanup outside the output task."""
        self.ownership.begin_retire(lease)
        if lease not in self._watchdog_cleanups:
            task = asyncio.create_task(self._stop_device(lease))
            self._watchdog_cleanups[lease] = task

            def done(finished):
                self._watchdog_cleanups.pop(lease, None)
                if not finished.cancelled() and finished.exception() is not None:
                    _LOGGER.warning("Music watchdog recovery incomplete for device %s", lease.device_id)

            task.add_done_callback(done)

    async def async_stop_device(self, lease: DeviceLease) -> None:
        """Finish cleanup despite repeated caller cancellation."""
        self.ownership.begin_retire(lease)
        _, cancelled = await _finish_transaction(self._stop_device(lease))
        if cancelled:
            raise asyncio.CancelledError

    async def _stop_device(self, lease: DeviceLease) -> None:
        async with self._device_session_lock:
            await self._stop_device_locked(lease)

    async def _stop_device_locked(self, lease: DeviceLease) -> None:
        adapter = self._adapters.get(lease)
        if adapter is None:
            return
        self.ownership.begin_retire(lease)
        await self._drain_output(lease)
        runtime = self._entries.get(lease.entry_id)
        if runtime is not None:
            await runtime.detach(lease.device_id)
        record = next((r for r in self.recovery.pending() if r.lease == lease), None)
        if record is not None and record.disposition == "restore":
            if lease not in self._activated or await self.controller.verify_active_or_supersede(lease, adapter):
                await self.controller.restore(lease.device_id, adapter, expected_lease=lease)
        self._activated.discard(lease)
        self._adapters.pop(lease, None)

    async def _cleanup_entry(self, entry_id: str, runtime: MusicRuntime) -> None:
        """Fence output, drain workers, attempt recovery before coordinator unload."""
        async with self._device_session_lock:
            for lease in self.ownership.leases_for_entry(entry_id):
                self.ownership.begin_retire(lease)
            for lease in tuple(self._outputs):
                if lease.entry_id == entry_id:
                    await self._drain_output(lease)
            try:
                await runtime.close()
            finally:
                for lease, adapter in tuple(self._adapters.items()):
                    if lease.entry_id != entry_id:
                        continue
                    try:
                        record = next((r for r in self.recovery.pending()
                                       if r.lease == lease), None)
                        if (record is not None and record.disposition == "restore"
                                and (lease not in self._activated or await self.controller.verify_active_or_supersede(lease, adapter))):
                            await self.controller.restore(
                                lease.device_id, adapter, expected_lease=lease
                            )
                    except Exception:
                        # Keep durable pending recovery and the ownership fence.
                        _LOGGER.warning("Music shutdown recovery incomplete for device %s", lease.device_id)
                    finally:
                        self._activated.discard(lease)
                        self._adapters.pop(lease, None)

    async def async_override(self, device_id: str, operation) -> None:
        if not self._recovery_enabled:
            await operation()
            return
        await self.controller.override(device_id, operation)

    async def async_override_command(self, device_id, build, operation):
        if not self._recovery_enabled:
            return await operation(build())

        async def detach(lease):
            runtime = self._entries.get(lease.entry_id)
            if runtime is not None:
                # Physical subscriptions must use canonical device IDs.
                await runtime.detach(lease.device_id)

        async def transaction():
            async with self._device_session_lock:
                try:
                    return await self.controller.override_command(device_id, build, operation, detach)
                finally:
                    for lease in tuple(self._adapters):
                        if lease.device_id != device_id or self.ownership.permits_output(lease):
                            continue
                        await self._drain_output(lease)
                        if self.recovery.can_acquire(device_id):
                            self._activated.discard(lease)
                            self._adapters.pop(lease, None)

        result, cancelled = await _finish_transaction(transaction())
        if cancelled:
            raise asyncio.CancelledError
        return result

    @callback
    def add(self, entry_id: str) -> MusicRuntime:
        if self._stopped or entry_id in self._closing:
            raise RuntimeError("Music lifecycle is stopping")
        runtime = self._entries.get(entry_id)
        if runtime is None:
            runtime = MusicRuntime(self._worker, quota=self.quota, admit=self._admit_source)
            self._entries[entry_id] = runtime
        return runtime

    @callback
    def get(self, entry_id: str) -> MusicRuntime | None:
        if self._stopped or entry_id in self._closing:
            return None
        return self._entries.get(entry_id)

    async def remove(self, entry_id: str) -> None:
        cleanup = self._closing.get(entry_id)
        if cleanup is None:
            runtime = self._entries.get(entry_id)
            if runtime is None:
                return
            for lease in self.ownership.leases_for_entry(entry_id):
                self.ownership.begin_retire(lease)
            cleanup = asyncio.create_task(self._cleanup_entry(entry_id, runtime))
            self._closing[entry_id] = cleanup
        # A cancelled unload must not cancel the underlying cleanup.
        await asyncio.shield(cleanup)
        if self._closing.get(entry_id) is cleanup:
            self._closing.pop(entry_id)
            self._entries.pop(entry_id, None)

    async def _async_stop(self, event: Event) -> None:
        self._unsubscribe = None
        await self.close()

    async def close(self) -> None:
        self._stopped = True
        self.streams.clear()
        self.ownership.seal()
        if self._unsubscribe is not None:
            self._unsubscribe()
            self._unsubscribe = None
        results = await asyncio.gather(
            *(self.remove(entry_id) for entry_id in tuple(self._entries)),
            return_exceptions=True,
        )
        if self._watchdog_cleanups:
            await asyncio.gather(*tuple(self._watchdog_cleanups.values()), return_exceptions=True)
        for result in results:
            if isinstance(result, BaseException):
                raise result


@callback
def async_music_entry_setup(hass: HomeAssistant, entry_id: str) -> MusicRuntime:
    """Create an idle runtime only after successful entry setup."""
    lifecycle = hass.data.get(MUSIC_DATA)
    if lifecycle is None:
        lifecycle = MusicLifecycle(hass)
        hass.data[MUSIC_DATA] = lifecycle
    return lifecycle.add(entry_id)


async def async_music_entry_unload(hass: HomeAssistant, entry_id: str) -> None:
    """Close the runtime before coordinator shutdown."""
    lifecycle = hass.data.get(MUSIC_DATA)
    if lifecycle is not None:
        await lifecycle.remove(entry_id)


async def async_music_startup(hass: HomeAssistant) -> None:
    """Initialize domain-wide recovery before platforms are exposed."""
    lifecycle = hass.data.get(MUSIC_DATA)
    if lifecycle is None:
        lifecycle = MusicLifecycle(hass)
        hass.data[MUSIC_DATA] = lifecycle
    await lifecycle.async_startup_recovery()
