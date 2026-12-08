"""Monotonic virtual output scheduler with no catch-up bursts."""
from __future__ import annotations

import asyncio
from collections.abc import Callable
from math import floor, isfinite
from time import monotonic

from .music_codec import MusicFrame


class OutputScheduler:
    """Poll a bounded runtime; sink is synchronous, virtual and nonblocking."""

    def __init__(
        self,
        poll: Callable[[], dict[str, MusicFrame]],
        sink: Callable[[dict[str, MusicFrame]], None],
        *,
        period: float = .05,
    ) -> None:
        if not isfinite(period) or not .01 <= period <= .05:
            raise ValueError("Invalid scheduler period")
        self._poll = poll
        self._sink = sink
        self._period = period
        self._task: asyncio.Task[None] | None = None
        self._closed = False
        self.skipped = 0

    @staticmethod
    def advance(deadline: float, now: float, period: float) -> tuple[float, int]:
        """Advance to the next future deadline rather than replay old ticks."""
        intervals = max(1, floor((now - deadline) / period) + 1)
        return deadline + intervals * period, intervals - 1

    def start(self) -> None:
        if self._closed:
            raise RuntimeError("Scheduler is closed")
        if self._task is not None:
            if self._task.done():
                self._task.result()
                raise RuntimeError("Scheduler has stopped")
            return
        self._task = asyncio.create_task(self._run())
        self._task.add_done_callback(self._observe)

    @staticmethod
    def _observe(task: asyncio.Task[None]) -> None:
        if not task.cancelled():
            task.exception()

    async def _run(self) -> None:
        deadline = monotonic()
        while True:
            await asyncio.sleep(max(0.0, deadline - monotonic()))
            frames = self._poll()
            if frames:
                self._sink(frames)
            deadline, skipped = self.advance(deadline, monotonic(), self._period)
            self.skipped += skipped

    async def close(self) -> None:
        self._closed = True
        if self._task is not None:
            if not self._task.done():
                self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
            self._task = None
