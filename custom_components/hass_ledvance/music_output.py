"""Explicitly started per-device output pump for trusted internal callers.

No public activation or coordinator binding. One in-flight frame per pump;
no queue, cloud fallback, or claim of physical acknowledgement.
"""
from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from time import monotonic
from typing import Protocol

from .music_codec import MusicFrame
from .music_ownership import DeviceLease
from .music_runtime import MusicRuntime
from .music_recovery_controller import RecoveryController
from .music_watchdog import Health, SessionWatchdog


class FrameAdapter(Protocol):
    async def send_frame(self, frame: MusicFrame, *, expires_at: float) -> bool: ...


class DeviceOutput:
    """Poll a single subscription, fence delivery, and stop on terminal faults."""

    def __init__(
        self, runtime: MusicRuntime, controller: RecoveryController,
        lease: DeviceLease, adapter: FrameAdapter,
        stop: Callable[[DeviceLease], Awaitable[None]],
        *, clock: Callable[[], float] = monotonic,
        watchdog: SessionWatchdog | None = None,
    ) -> None:
        self.runtime = runtime
        self.controller = controller
        self.lease = lease
        self.adapter = adapter
        self.stop = stop
        self.clock = clock
        self.watchdog = watchdog or SessionWatchdog(clock())
        self.attempted = 0
        self.expired = 0
        self.last_attempted: MusicFrame | None = None
        self._lock = asyncio.Lock()
        self._stopped = False

    async def step(self) -> Health:
        async with self._lock:
            if self._stopped:
                return Health.STOP
            now = self.clock()
            # Latch elapsed deadlines before observing any newly arrived feature.
            if self.watchdog.check(now) != Health.STOP:
                monitor = getattr(self.adapter, "check_active", None)
                if monitor is not None:
                    try:
                        await self.controller.execute(self.lease, monitor)
                    except Exception:
                        self.watchdog.fault("device_monitor_failure")
                now = self.clock()
                feature = self.runtime.latest(self.lease.device_id)
                if feature is not None:
                    self.watchdog.observe(feature.received, now)
                health = self.watchdog.check(now)
                if health == Health.LIVE and feature is not None:
                    candidate = self.runtime.output_candidate(self.lease.device_id, now)
                    if candidate is not None:
                        frame = candidate[2]
                        async def send():
                            # Reject a source change or stale feature while waiting for the fence.
                            if (self.clock() >= feature.received + self.watchdog.freshness
                                    or not self.runtime.candidate_is_current(self.lease.device_id, candidate)):
                                self.expired += 1
                                return
                            if await self.adapter.send_frame(
                                frame, expires_at=feature.received + self.watchdog.freshness
                            ):
                                self.attempted += 1
                                self.last_attempted = frame
                                self.runtime.commit_attempt(self.lease.device_id, candidate, self.clock())
                            else:
                                self.expired += 1

                        try:
                            await self.controller.execute(self.lease, send)
                        except Exception:
                            self.watchdog.fault("output_failure")
                if self.watchdog.check(self.clock()) != Health.STOP:
                    return self.watchdog.check(self.clock())
            self._stopped = True
            await self.stop(self.lease)
            return Health.STOP

    async def run(self) -> None:
        """Caller owns task lifetime; slow output never creates queued ticks."""
        try:
            while await self.step() != Health.STOP:
                await asyncio.sleep(.05)
        except asyncio.CancelledError:
            # Session manager fences and restores after draining this task.
            raise
        except BaseException:
            if not self._stopped:
                self._stopped = True
                await self.stop(self.lease)
            raise
