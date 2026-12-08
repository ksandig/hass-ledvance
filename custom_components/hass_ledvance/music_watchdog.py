"""Deterministic per-session health policy, separate from device I/O."""
from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum


class Health(str, Enum):
    LIVE = "live"
    HOLD = "hold"
    STOP = "stop"


@dataclass(slots=True)
class SessionWatchdog:
    """Hold brief gaps, latch terminal faults until a new session is created."""

    started: float
    startup_timeout: float = 20.0
    loss_timeout: float = 90.0
    freshness: float = .5
    last_feature: float | None = None
    reason: str | None = None

    def __post_init__(self) -> None:
        if not math.isfinite(self.started) or not all(
            math.isfinite(v) and v > 0
            for v in (self.startup_timeout, self.loss_timeout, self.freshness)
        ) or self.loss_timeout <= self.freshness:
            raise ValueError("Invalid watchdog policy")

    def observe(self, received: float, now: float) -> None:
        if self.reason is not None:
            return
        if not math.isfinite(received) or not math.isfinite(now):
            return
        if not self.started <= received <= now or now - received > self.freshness:
            return
        if self.last_feature is None or received > self.last_feature:
            self.last_feature = received

    def fault(self, reason: str) -> None:
        if self.reason is None:
            self.reason = reason

    def check(self, now: float) -> Health:
        if not math.isfinite(now) or now < self.started:
            raise ValueError("Invalid watchdog time")
        if self.reason is not None:
            return Health.STOP
        if self.last_feature is None:
            if now - self.started >= self.startup_timeout:
                self.fault("startup_timeout")
                return Health.STOP
            return Health.HOLD
        age = now - self.last_feature
        if age >= self.loss_timeout:
            self.fault("audio_timeout")
            return Health.STOP
        return Health.LIVE if 0 <= age <= self.freshness else Health.HOLD
