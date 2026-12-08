"""HA lifecycle ownership for inactive-by-default music runtimes."""
from __future__ import annotations

import asyncio
from collections.abc import Callable

from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import Event, HomeAssistant, callback

from .const import DOMAIN
from .music_ownership import DeviceOwnership
from .music_recovery import RecoveryJournal
from .music_recovery_controller import RecoveryController
from .music_storage import HARecoveryBackend
from .music_runtime import MusicRuntime, Worker

# Separate storage: existing DOMAIN mapping contains only coordinators.
MUSIC_DATA = f"{DOMAIN}_music"


async def _unavailable_worker(producer, publish) -> None:
    """Fail closed until the real stream analysis worker is connected."""
    raise RuntimeError("Hybrid music analysis is not configured")


class MusicLifecycle:
    """Own entry-scoped runtimes and one HA stop subscription."""

    def __init__(self, hass: HomeAssistant, worker: Worker) -> None:
        self._worker = worker
        self.ownership = DeviceOwnership()
        self.recovery = RecoveryJournal(HARecoveryBackend(hass), self.ownership)
        self.ownership.set_acquisition_guard(self.recovery.can_acquire)
        self.controller = RecoveryController(self.ownership, self.recovery)
        self._recovery_enabled = False
        self._entries: dict[str, MusicRuntime] = {}
        self._closing: dict[str, asyncio.Task[None]] = {}
        self._stopped = False
        self._unsubscribe: Callable[[], None] | None = hass.bus.async_listen_once(
            EVENT_HOMEASSISTANT_STOP, self._async_stop
        )

    @property
    def recovery_enabled(self) -> bool:
        return self._recovery_enabled

    async def async_load_recovery(self) -> None:
        """Explicitly load recovery before enabling physical device acquisition."""
        await self.recovery.async_load()
        self._recovery_enabled = True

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

        return await self.controller.override_command(device_id, build, operation, detach)

    @callback
    def add(self, entry_id: str) -> MusicRuntime:
        if self._stopped or entry_id in self._closing:
            raise RuntimeError("Music lifecycle is stopping")
        runtime = self._entries.get(entry_id)
        if runtime is None:
            runtime = MusicRuntime(self._worker)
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
            cleanup = asyncio.create_task(runtime.close())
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
        self.ownership.seal()
        if self._unsubscribe is not None:
            self._unsubscribe()
            self._unsubscribe = None
        results = await asyncio.gather(
            *(self.remove(entry_id) for entry_id in tuple(self._entries)),
            return_exceptions=True,
        )
        for result in results:
            if isinstance(result, BaseException):
                raise result


@callback
def async_music_entry_setup(hass: HomeAssistant, entry_id: str) -> MusicRuntime:
    """Create an idle runtime only after successful entry setup."""
    lifecycle = hass.data.get(MUSIC_DATA)
    if lifecycle is None:
        lifecycle = MusicLifecycle(hass, _unavailable_worker)
        hass.data[MUSIC_DATA] = lifecycle
    return lifecycle.add(entry_id)


async def async_music_entry_unload(hass: HomeAssistant, entry_id: str) -> None:
    """Close the runtime before coordinator shutdown."""
    lifecycle = hass.data.get(MUSIC_DATA)
    if lifecycle is not None:
        await lifecycle.remove(entry_id)
