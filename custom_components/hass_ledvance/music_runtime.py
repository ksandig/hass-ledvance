"""Shared asynchronous analysis-worker ownership for E3c.1.

The injected worker owns its transport and must clean it up in finally.
No device access or network implementation is supplied by this module.
"""
from __future__ import annotations

import asyncio
from time import monotonic
from collections.abc import Awaitable, Callable

from .music_effect_engine import Settings
from .music_effect_session import EffectSession
from .music_codec import MusicFrame
from .music_scheduler import OutputScheduler
from .music_quota import MusicQuota
from .music_sessions import AudioFeature, MusicSessions, Producer, SourceKey

Worker = Callable[[Producer, Callable[[Producer, AudioFeature], bool]], Awaitable[None]]


class MusicRuntime:
    """Serialize subscription changes and await retirement before replacement."""

    def __init__(self, worker: Worker, *, max_sources: int = 8, max_lights: int = 32, quota: MusicQuota | None = None,
                 admit: Callable[[SourceKey], Awaitable[None]] | None = None) -> None:
        if max_sources < 1 or max_lights < 1:
            raise ValueError("Invalid runtime limits")
        self._max_sources = max_sources
        self._max_lights = max_lights
        self._worker = worker
        self._admit = admit
        self._quota = quota
        self._quota_owner = object()
        self._registry = MusicSessions()
        self._lock = asyncio.Lock()
        self._subscriptions: dict[str, Producer] = {}
        self._tasks: dict[Producer, asyncio.Task[None]] = {}
        self._closed = False
        self._effects: dict[str, EffectSession] = {}
        self._retiring: dict[Producer, asyncio.Task[None]] = {}
        self._worker_tokens: dict[Producer, object] = {}
        self._scheduler: OutputScheduler | None = None

    async def _run(self, producer: Producer) -> None:
        await self._worker(producer, self._accept)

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
        token = self._worker_tokens.pop(producer, None)
        if token is not None and self._quota is not None:
            self._quota.finish_worker(token)

    async def _collect(self) -> None:
        active = set(self._subscriptions.values())
        for producer in tuple(self._tasks):
            if producer not in active:
                await self._retire(producer)

    async def attach(self, light: str, source: SourceKey) -> Producer:
        """Finish a started registry transition even if the caller is cancelled."""
        task = asyncio.create_task(self._attach(light, source))
        cancelled = False
        while not task.done():
            try:
                await asyncio.shield(task)
            except asyncio.CancelledError:
                cancelled = True
        result = task.result()
        if cancelled:
            cleanup = asyncio.create_task(self._detach_if_current(light, result))
            while not cleanup.done():
                try:
                    await asyncio.shield(cleanup)
                except asyncio.CancelledError:
                    pass
            cleanup.result()
            raise asyncio.CancelledError
        return result

    async def _detach_if_current(self, light: str, producer: Producer) -> None:
        async with self._lock:
            if self._subscriptions.get(light) == producer:
                self._drop(light)
                await self._collect()
                self._sync_quota()

    async def revoke_source(self, source: SourceKey) -> None:
        async with self._lock:
            for light, producer in tuple(self._subscriptions.items()):
                if producer.source == source:
                    self._drop(light)
            await self._collect()
            self._sync_quota()

    def source_for(self, light: str) -> SourceKey | None:
        producer = self._subscriptions.get(light)
        return producer.source if producer is not None else None

    def _drop(self, light: str) -> None:
        self._effects.pop(light, None)
        self._registry.detach(light)
        self._subscriptions.pop(light, None)

    async def _attach(self, light: str, source: SourceKey) -> Producer:
        async with self._lock:
            if self._closed:
                raise RuntimeError("Music runtime is closed")
            await self._collect()
            proposed = {key: value.source for key, value in self._subscriptions.items()}
            proposed[light] = source
            if len(proposed) > self._max_lights or len(set(proposed.values())) > self._max_sources:
                raise RuntimeError("Music runtime capacity exceeded")
            if not light or not source.owner or not source.identity or source.mode not in ("direct", "hybrid"):
                raise ValueError("Invalid source identity")
            current = self._subscriptions.get(light)
            if current is not None and current.source.owner != source.owner:
                raise PermissionError("Subscription belongs to another owner")
            if self._admit is not None:
                await self._admit(source)
            if self._quota is not None:
                self._quota.reserve(self._quota_owner, proposed)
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
                token = object()
                if self._quota is not None:
                    try:
                        self._quota.start_worker(token)
                    except RuntimeError:
                        # Fail closed rather than retain an orphan subscription.
                        for key, active in tuple(self._subscriptions.items()):
                            if active == producer:
                                self._registry.detach(key)
                                self._subscriptions.pop(key)
                                self._effects.pop(key, None)
                        self._sync_quota()
                        raise
                    self._worker_tokens[producer] = token
                task = asyncio.create_task(self._run(producer))
                if self._quota is not None:
                    task.add_done_callback(lambda _, token=token: self._quota.finish_worker(token))
                task.add_done_callback(self._observe)
                self._tasks[producer] = task
            return producer

    async def detach(self, light: str) -> None:
        async with self._lock:
            self._drop(light)
            await self._collect()
            self._sync_quota()

    def _sync_quota(self) -> None:
        if self._quota is not None:
            self._quota.reserve(self._quota_owner, {k: v.source for k, v in self._subscriptions.items()})

    def publish(self, producer: Producer, feature: AudioFeature) -> bool:
        if producer.source.mode != "direct":
            return False
        return self._accept(producer, feature)

    def _accept(self, producer: Producer, feature: AudioFeature) -> bool:
        if not self._registry.publish(producer, feature):
            return False
        for light, active in self._subscriptions.items():
            if active == producer and light in self._effects:
                self._effects[light].accept(producer, feature)
        return True

    async def renew_direct(self, producer: Producer) -> Producer:
        """Fence a reconnect without losing per-light effect history."""
        async with self._lock:
            if self._closed or producer.source.mode != "direct":
                raise ValueError("Inactive Direct producer")
            replacement = self._registry.renew(producer)
            for light, active in tuple(self._subscriptions.items()):
                if active == producer:
                    self._subscriptions[light] = replacement
            return replacement

    def configure_effect(self, light: str, settings: Settings) -> None:
        """Explicit configuration starts a new independent effect state."""
        if light not in self._subscriptions:
            raise ValueError("Unknown light subscription")
        self._effects[light] = EffectSession(settings)

    def tick_effect(self, light: str, now: float) -> MusicFrame | None:
        """Return a virtual output candidate; never write to a device."""
        effect = self._effects.get(light)
        producer = self._subscriptions.get(light)
        if effect is None or producer is None or self.latest(light) is None:
            return None
        return effect.tick(producer, now)

    def output_candidate(self, light: str, now: float):
        """Return a candidate and its effect identity without committing it."""
        effect = self._effects.get(light)
        producer = self._subscriptions.get(light)
        if effect is None or producer is None or self.latest(light) is None:
            return None
        frame = effect.tick(producer, now, commit=False)
        return (effect, producer, frame, effect.proposed_credit, effect.epoch) if frame is not None else None

    def candidate_is_current(self, light: str, candidate) -> bool:
        effect, producer, _, _, epoch = candidate
        return (self._effects.get(light) is effect and self._subscriptions.get(light) == producer
                and effect.epoch == epoch)

    def commit_attempt(self, light: str, candidate, now: float) -> None:
        """Advance the output anchor only for the same effect and producer."""
        effect, producer, frame, credit, epoch = candidate
        if self._effects.get(light) is effect and self._subscriptions.get(light) == producer:
            effect.policy.commit(frame)
            effect.policy.credit = credit if effect.epoch == epoch else 0.0
            effect.policy.t = now

    def tick_all(self) -> dict[str, MusicFrame]:
        """Poll virtual outputs with the runtime's monotonic clock."""
        now = monotonic()
        frames = {}
        for light in tuple(self._effects):
            frame = self.tick_effect(light, now)
            if frame is not None:
                frames[light] = frame
        return frames

    def start_virtual_output(self, sink: Callable[[dict[str, MusicFrame]], None]) -> None:
        """Explicitly enable automatic virtual output, never hardware writes."""
        if self._closed:
            raise RuntimeError("Music runtime is closed")
        if self._scheduler is not None:
            raise RuntimeError("Virtual output already configured")
        self._scheduler = OutputScheduler(self.tick_all, sink)
        self._scheduler.start()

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
            if self._scheduler is not None:
                await self._scheduler.close()
            self._registry.close()
            self._subscriptions.clear()
            self._effects.clear()
            await self._collect()
            self._sync_quota()
