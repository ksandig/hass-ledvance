"""Overlapping PCM analysis, based on the 011 research analyzer.

NumPy is imported lazily so ordinary light control remains independent.
"""
from __future__ import annotations

from collections.abc import Iterator
from time import monotonic

from .music_sessions import AudioFeature

RATE = 22050
NFFT = 2048
HOP_MS = 50
BANDS = (
    (20, 60), (60, 250), (250, 500), (500, 2000),
    (2000, 6000), (6000, 11025.0001),
)


class PCMAnalyzer:
    """Consume aligned PCM chunks and emit complete overlapping windows."""

    def __init__(self) -> None:
        import numpy as np

        self._np = np
        self._window = np.hanning(NFFT)
        freq = np.fft.rfftfreq(NFFT, 1 / RATE)
        self._masks = [(freq >= low) & (freq < high) for low, high in BANDS]
        self._norm = NFFT * np.sum(self._window ** 2)
        self._previous = None
        self._buffer = bytearray()
        self._sequence = 0

    def feed(self, pcm: bytes) -> Iterator[AudioFeature]:
        """Accept little-endian signed 16-bit mono PCM, without padding."""
        if len(pcm) % 2:
            raise ValueError("Unaligned PCM")
        self._buffer.extend(pcm)
        np = self._np
        while len(self._buffer) >= NFFT * 2:
            x = np.frombuffer(bytes(self._buffer[:NFFT * 2]), dtype="<i2").astype(np.float64) / 32768.0
            rms = float(np.sqrt(np.mean(x * x)))
            peak = float(np.max(np.abs(x)))
            mag = np.abs(np.fft.rfft((x - np.mean(x)) * self._window))
            power = mag ** 2
            power[1:-1] *= 2
            power /= self._norm
            bands = tuple(float(power[mask].sum()) for mask in self._masks)
            flux = 0.0 if self._previous is None else float(
                np.maximum(mag - self._previous, 0).sum() / self._window.sum()
            )
            self._previous = mag
            start = round(self._sequence * RATE * HOP_MS / 1000)
            end = start + NFFT
            self._sequence += 1
            next_start = round(self._sequence * RATE * HOP_MS / 1000)
            del self._buffer[:(next_start - start) * 2]
            yield AudioFeature(self._sequence, end / RATE, rms, peak, flux, bands, monotonic())
