"""Event-loop confined domain-wide resource admission."""
from __future__ import annotations

from .music_sessions import SourceKey


class MusicQuota:
    """Reserve subscriptions and worker slots, including retiring workers."""

    def __init__(self, *, sources: int = 8, lights: int = 32, workers: int = 4):
        if any(type(n) is not int or n < 1 for n in (sources, lights, workers)):
            raise ValueError("Invalid domain music quota")
        self.limits = sources, lights, workers
        self._subscriptions: dict[object, dict[str, SourceKey]] = {}
        self._workers: set[object] = set()

    def reserve(self, owner: object, proposed: dict[str, SourceKey]) -> None:
        all_subs = {**self._subscriptions, owner: proposed}
        sources = sum(len(set(subs.values())) for subs in all_subs.values())
        lights = sum(len(subs) for subs in all_subs.values())
        # Count hybrid sources by runtime because each owns a separate decoder.
        hybrid = sum(len({s for s in subs.values() if s.mode == "hybrid"})
                     for subs in all_subs.values())
        if any(n > limit for n, limit in zip((sources, lights, hybrid), self.limits, strict=True)):
            raise RuntimeError("Domain music capacity exceeded")
        if proposed:
            self._subscriptions[owner] = proposed.copy()
        else:
            self._subscriptions.pop(owner, None)

    def start_worker(self, token: object) -> None:
        if len(self._workers) >= self.limits[2]:
            raise RuntimeError("Domain decoder capacity exceeded")
        self._workers.add(token)

    def finish_worker(self, token: object) -> None:
        self._workers.discard(token)

    @property
    def counts(self) -> tuple[int, int, int]:
        return (
            sum(len(set(s.values())) for s in self._subscriptions.values()),
            sum(len(s) for s in self._subscriptions.values()),
            len(self._workers),
        )
