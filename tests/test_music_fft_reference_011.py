"""Numerical comparison against archived 011 research code."""
import hashlib
import importlib.util
from pathlib import Path

import numpy as np
import pytest

from custom_components.hass_ledvance.music_fft import PCMAnalyzer

REFERENCE = Path(__file__).parent / "fixtures" / "audio_analyzer_011.py"


@pytest.mark.parametrize("kind", ["silence", "dc", "40", "120", "440", "1000", "4000", "8000", "pulse", "noise", "mixed"])
def test_reference_011(kind):
    assert hashlib.sha256(REFERENCE.read_bytes()).hexdigest() == "d62735f325c2b72449277478522175fa3c61c51fd717fe7d416ab7575b7250a6"
    spec = importlib.util.spec_from_file_location("reference011", REFERENCE)
    ref = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ref)
    t = np.arange(22050 * 3) / 22050
    if kind == "silence":
        x = np.zeros_like(t)
    elif kind == "dc":
        x = np.full_like(t, .2)
    elif kind == "pulse":
        x = .5 * np.sin(2*np.pi*120*t) * ((t % .5) < .1)
    elif kind == "noise":
        x = np.random.default_rng(11).uniform(-.7, .7, len(t))
    elif kind == "mixed":
        x = .2 * np.sin(2*np.pi*120*t) + .3 * np.sin(2*np.pi*4000*t)
    else:
        x = .6 * np.sin(2*np.pi*int(kind)*t)
    pcm = (x*32768).astype("<i2")
    reference = ref.Analyzer()
    expected = [(stamp, reference.analyze(samples)) for stamp, samples in ref.windows(pcm.astype(np.float64)/32768)]
    analyzer = PCMAnalyzer()
    raw = pcm.tobytes()
    frames = [f for pos in range(0, len(raw), 778) for f in analyzer.feed(raw[pos:pos+778])]
    assert len(frames) == len(expected) == 59
    for i, (actual, (stamp, expected_frame)) in enumerate(zip(frames, expected, strict=True), 1):
        assert actual.sequence == i
        assert actual.audio_time == stamp
        np.testing.assert_allclose(
            [actual.rms, actual.peak, actual.flux, *actual.bands],
            [expected_frame["rms"], expected_frame["peak"], expected_frame["flux"], *expected_frame["band_power"].values()],
            rtol=1e-12, atol=1e-14,
        )
