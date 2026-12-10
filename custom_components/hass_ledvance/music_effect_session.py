"""Independent per-light effect history and generation continuity."""
from __future__ import annotations

import math
from time import monotonic

from .music_codec import MusicFrame
from .music_effect_engine import BANDS, Engine, HueFilter, OnsetDetector, OutputPolicy, Settings
from .music_sessions import AudioFeature, Producer


class EffectSession:
    """Consume every accepted fresh feature; output only on explicit ticks.

    Output commits here are virtual, not hardware acknowledgements.
    The future device scheduler must handle transport results separately.
    """

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.policy = OutputPolicy(settings)
        self.producer: Producer | None = None
        self.feature: AudioFeature | None = None
        self.frame: MusicFrame | None = None
        self.last_tick: float | None = None
        self.proposed_credit = 0.0
        self.epoch = 0
        self.engine = Engine(settings)
        self.hue = HueFilter(settings)
        self.onset = OnsetDetector(settings)

    def _recover(self, now: float) -> None:
        self.epoch += 1
        self.engine = Engine(self.settings)
        self.hue = HueFilter(self.settings)
        self.onset = OnsetDetector(self.settings)
        self.frame = None
        anchor = self.policy.last
        if anchor is not None:
            if self.settings.output == "rgb":
                self.engine.hue = float(anchor.hue)
                self.engine.value = float(anchor.value)
                self.hue.h = float(anchor.hue)
            else:
                self.engine.hue = float(anchor.temperature)
                self.engine.value = float(anchor.brightness)
            self.policy.credit = 0.0
            self.policy.t = now

    def accept(self, producer: Producer, feature: AudioFeature) -> bool:
        if monotonic() - feature.received > 0.5:
            return False
        previous = self.feature
        if previous is not None and producer == self.producer:
            if feature.sequence <= previous.sequence or feature.audio_time <= previous.audio_time:
                return False
            if feature.received < previous.received:
                return False
        if (
            producer != self.producer
            or previous is None
            or feature.audio_time - previous.audio_time > 0.5
            or feature.received - previous.received > 0.5
        ):
            self._recover(feature.received)
        self.producer = producer
        self.feature = feature
        data = {
            "rms_dbfs": 20 * math.log10(max(feature.rms, 1e-12)),
            "band_power": dict(zip(BANDS, feature.bands, strict=True)),
            "flux": feature.flux,
        }
        data["onset"] = self.onset.update(data, feature.audio_time)
        self.frame = self.hue.update(self.engine.step(data, feature.audio_time), feature.audio_time)
        return True

    def tick(self, producer: Producer, now: float, *, commit: bool = True) -> MusicFrame | None:
        if not math.isfinite(now):
            raise ValueError("Invalid tick time")
        if (
            producer != self.producer
            or self.feature is None
            or self.frame is None
            or not 0 <= now - self.feature.received <= 0.5
        ):
            return None
        if self.last_tick is not None and now - self.last_tick < self.settings.interval_ms / 1000 - 1e-9:
            return None
        self.last_tick = now
        credit, timestamp = self.policy.credit, self.policy.t
        candidate = self.policy.choose(self.frame, now)
        if self.settings.suppress and candidate == self.policy.last:
            return None
        self.proposed_credit = self.policy.credit
        if commit:
            self.policy.commit(candidate)
        else:
            # Keep the last attempted frame and its smoothing budget until delivery.
            self.policy.credit, self.policy.t = credit, timestamp
        return candidate
