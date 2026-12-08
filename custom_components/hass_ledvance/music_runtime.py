"""Shared asynchronous analysis-worker ownership for E3c.1.

The injected worker owns its transport and must clean it up in finally.
No device access or network implementation is supplied by this module.
"""
from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable

from .music_sessions import AudioFeature, MusicSessions, Producer, SourceKey

Worker = Callable[[Producer, Callable[[Producer, AudioFeature], bool]], Awaitable[None]]


class MusicRuntime:
    """Serialize subscription changes and await retirement before replacement."""

    def __init__(self, worker: Worker) -> None:
        self._worker = worker
        self._registry = MusicSessions()
        self._lock = asyncio.Lock()
        self._subscriptions: dict[str, Producer] = {}
        self._tasks: dict[Producer, asyncio.Task[None]] = {}
        self._closed = False
        self._retiring: dict[Producer, asyncio.Task[None]] = {}

    async def _run(self, producer: Producer) -> None:
        await self._worker(producer, self._registry.publish)

    @staticmethod
    def _observe(task: asyncio.Task[None]) -> None:
        if not task.cancelled():
            task.exception()

    async def _retire(self, producer: Producer) -> None:
        task = self._tasks.get(producer)
        if task is None:
            return
        cleanup = self._retiring.get(producer)
        if cleanup is None:
            async def finish() -> None:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)

            cleanup = asyncio.create_task(finish())
            self._retiring[producer] = cleanup
        await asyncio.shield(cleanup)
        self._retiring.pop(producer, None)
        self._tasks.pop(producer, None)

    async def _collect(self) -> None:
        active = set(self._subscriptions.values())
        for producer in tuple(self._tasks):
            if producer not in active:
                await self._retire(producer)

    async def attach(self, light: str, source: SourceKey) -> Producer:
        async with self._lock:
            if self._closed:
                raise RuntimeError("Music runtime is closed")
            await self._collect()
            producer = self._registry.attach(light, source)
            self._subscriptions[light] = producer
            await self._collect()
            if source.mode == "hybrid":
                previous = self._tasks.get(producer)
                if previous is not None and previous.done():
                    await self._retire(producer)
                    replacement = self._registry.renew(producer)
                    for key, value in tuple(self._subscriptions.items()):
                        if value == producer:
                            self._subscriptions[key] = replacement
                    producer = replacement
            if source.mode == "hybrid" and producer not in self._tasks:
                task = asyncio.create_task(self._run(producer))
                task.add_done_callback(self._observe)
                self._tasks[producer] = task
            return producer

    async def detach(self, light: str) -> None:
        async with self._lock:
            self._registry.detach(light)
            self._subscriptions.pop(light, None)
            await self._collect()

    def publish(self, producer: Producer, feature: AudioFeature) -> bool:
        if producer.source.mode != "direct":
            return False
        return self._registry.publish(producer, feature)

    def latest(self, light: str) -> AudioFeature | None:
        producer = self._subscriptions.get(light)
        if producer is not None and producer.source.mode == "hybrid":
            task = self._tasks.get(producer)
            if task is None or task.done():
                return None
        return self._registry.latest(light)

    @property
    def counts(self) -> tuple[int, int, int]:
        sources, lights = self._registry.counts
        return sources, lights, sum(not task.done() for task in self._tasks.values())

    async def close(self) -> None:
        async with self._lock:
            self._closed = True
            self._registry.close()
            self._subscriptions.clear()
            await self._collect()
