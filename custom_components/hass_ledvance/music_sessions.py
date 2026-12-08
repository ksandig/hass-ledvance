"""Event-loop confined music session registry (E3c.1 foundation).

No HA services, network operations or device writes are performed here.
Source identities must be canonicalized and authorized by the future API.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from time import monotonic
from typing import Literal
from uuid import uuid4


@dataclass(frozen=True, slots=True)
class SourceKey:
    """An analysis source scoped to its authorized playback owner."""

    owner: str
    identity: str
    mode: Literal["direct", "hybrid"]


@dataclass(frozen=True, slots=True)
class AudioFeature:
    """Immutable feature envelope; timestamp is local monotonic arrival time."""

    sequence: int
    audio_time: float
    rms: float
    peak: float
    flux: float
    bands: tuple[float, float, float, float, float, float]
    received: float


@dataclass(frozen=True, slots=True)
class Producer:
    """Opaque generation fence for one source lifetime."""

    source: SourceKey
    generation: str


@dataclass(slots=True)
class _Source:
    producer: Producer
    subscribers: set[str] = field(default_factory=set)
    latest: AudioFeature | None = None
    last_sequence: int = -1
    last_audio_time: float = -1.0


class MusicSessions:
    """Share one analysis source across independent light subscriptions.

    All methods must run on the owning event loop. There are no background
    tasks yet: decoder ownership and shutdown are a subsequent milestone.
    """

    def __init__(self) -> None:
        self._sources: dict[SourceKey, _Source] = {}
        self._lights: dict[str, SourceKey] = {}
        self._closed = False

    def attach(self, light: str, source: SourceKey) -> Producer:
        """Attach or transfer a light subscription without changing its ID."""
        if self._closed:
            raise RuntimeError("Music session registry is closed")
        if not light or not source.owner or not source.identity:
            raise ValueError("Empty session identity")
        if source.mode not in ("direct", "hybrid"):
            raise ValueError("Unsupported analysis mode")
        if self._lights.get(light) == source:
            return self._sources[source].producer
        if light in self._lights:
            if self._lights[light].owner != source.owner:
                raise PermissionError("Subscription belongs to another owner")
            self.detach(light)
        state = self._sources.get(source)
        if state is None:
            state = _Source(Producer(source, uuid4().hex))
            self._sources[source] = state
        state.subscribers.add(light)
        self._lights[light] = source
        return state.producer

    def detach(self, light: str) -> None:
        """Remove a subscription; retire the source on its final detach."""
        source = self._lights.pop(light, None)
        if source is None:
            return
        state = self._sources[source]
        state.subscribers.remove(light)
        if not state.subscribers:
            del self._sources[source]

    def renew(self, producer: Producer) -> Producer:
        """Replace a producer generation, invalidating all old features."""
        state = self._sources.get(producer.source)
        if state is None or state.producer != producer:
            raise ValueError("Inactive producer")
        state.producer = Producer(producer.source, uuid4().hex)
        state.latest = None
        state.last_sequence = -1
        state.last_audio_time = -1.0
        return state.producer

    def publish(self, producer: Producer, feature: AudioFeature) -> bool:
        """Accept only valid, ordered features from the current producer."""
        state = self._sources.get(producer.source)
        if state is None or state.producer != producer:
            return False
        if type(feature.sequence) is not int or feature.sequence <= state.last_sequence:
            return False
        if type(feature.bands) is not tuple or len(feature.bands) != 6:
            return False
        values = (
            feature.audio_time, feature.rms, feature.peak, feature.flux,
            feature.received, *feature.bands,
        )
        try:
            if any(type(v) not in (int, float) or not math.isfinite(v) or v < 0 for v in values):
                return False
        except OverflowError:
            return False
        if feature.audio_time <= state.last_audio_time or feature.received > monotonic():
            return False
        if state.latest is not None and feature.received < state.latest.received:
            return False
        state.latest = feature
        state.last_sequence = feature.sequence
        state.last_audio_time = feature.audio_time
        return True

    def latest(self, light: str, *, max_age: float = 0.5) -> AudioFeature | None:
        """Return the current source feature, never a stale or retired frame."""
        if not math.isfinite(max_age) or max_age < 0:
            raise ValueError("Invalid freshness limit")
        source = self._lights.get(light)
        if source is None:
            return None
        feature = self._sources[source].latest
        if feature is None or monotonic() - feature.received > max_age:
            return None
        return feature

    @property
    def counts(self) -> tuple[int, int]:
        """Return active analysis source and light subscription counts."""
        return len(self._sources), len(self._lights)

    def close(self) -> None:
        """Permanently retire all producer generations; idempotent."""
        self._closed = True
        self._lights.clear()
        self._sources.clear()
