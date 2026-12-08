"""PCM feature extraction and chunk-boundary regressions."""
import math
import struct

import pytest

np = pytest.importorskip("numpy")

from custom_components.hass_ledvance.music_fft import NFFT, RATE, PCMAnalyzer


def signal():
    return struct.pack("<22050h", *(round(10000 * math.sin(2 * math.pi * 440 * i / RATE))
                                    for i in range(RATE)))


def test_tone_and_overlap():
    frames = list(PCMAnalyzer().feed(signal()))
    assert len(frames) == 19
    assert frames[0].audio_time == NFFT / RATE
    assert frames[0].flux == 0
    for i, frame in enumerate(frames):
        assert frame.audio_time == (NFFT + round(i * RATE * .05)) / RATE
        assert frame.sequence == i + 1
        assert max(range(6), key=lambda b: frame.bands[b]) == 2
        assert frame.rms == pytest.approx(10000 / 32768 / math.sqrt(2), rel=.01)


def test_chunk_invariance():
    pcm = signal()
    expected = list(PCMAnalyzer().feed(pcm))
    analyzer = PCMAnalyzer()
    actual = []
    for pos in range(0, len(pcm), 714):
        actual.extend(analyzer.feed(pcm[pos:pos + 714]))
    assert len(actual) == len(expected)
    for a, b in zip(actual, expected, strict=True):
        assert (a.sequence, a.audio_time, a.rms, a.peak, a.flux, a.bands) == (
            b.sequence, b.audio_time, b.rms, b.peak, b.flux, b.bands
        )


def test_silence_and_incomplete_window():
    analyzer = PCMAnalyzer()
    assert list(analyzer.feed(bytes(100))) == []
    frames = list(analyzer.feed(bytes(NFFT * 2 - 100)))
    assert len(frames) == 1
    assert frames[0].rms == frames[0].peak == frames[0].flux == 0
    assert frames[0].bands == (0,) * 6
    with pytest.raises(ValueError):
        list(analyzer.feed(b"x"))
