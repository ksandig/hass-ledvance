"""Golden payload regression from archived 007c/007e research code."""
from hashlib import sha256

import pytest

from custom_components.hass_ledvance.music_codec import MusicFrame
from custom_components.hass_ledvance.music_effect_engine import (
    BANDS,
    PROFILES,
    Engine,
    HueFilter,
    OnsetDetector,
    OutputPolicy,
    Settings,
)

# Generated independently with original dual_music007e.py from
# E3b_Reference_011_Addendum.zip and original music_codec.py/music_effects.py
# from E3b_Reference_011.zip. Each hash covers newline-separated payloads
# (no trailing newline), including every feature frame and policy tick.
GOLDEN = [
    ("ambient_flow", "rgb", "adaptive", 700, "18b62058e85685a1d73b37624f204f497f6c5e68e5f97df846d90178aff7ea41"),
    ("ambient_flow", "white", "adaptive", 700, "58c1875015f15e9258a021b9520eecf07a564296637eb0a03752385fff0d9808"),
    ("ambient_flow", "white", "fixed", 700, "0a5fd5b7ecfaf1b06ce2ec28f71c882be859d96b42aa753b8727089ee494ee4b"),
    ("bass_pulse", "rgb", "adaptive", 900, "1e4f20cd0cf6701e3174c5db79d366b246f49ea3357a40ef164908c9073abe2a"),
    ("bass_pulse", "white", "adaptive", 900, "ce7c9ce6fe35655b1b2fa56e9a06cb3127a37fc2d21edec8de44f0d5595f64d5"),
    ("bass_pulse", "white", "fixed", 900, "fef98f75f90198247e5c7c374ba9889582126b53c9b3fe813a1356f327b38b82"),
    ("spectrum_color", "rgb", "adaptive", 700, "c50c1ee64b0c0567a0043e29dd74e47585804b3dca39504460dcb3ababe0a491"),
    ("spectrum_color", "white", "adaptive", 700, "c93be9e515db67b474fdfc846bf778ae577eb690969df558658c6e8f35384b47"),
    ("spectrum_color", "white", "fixed", 700, "18310e8049fbeada84c9811a48f81391f34f9ae4181af72fded402c19a10d7d7"),
    ("beat_change", "rgb", "adaptive", 900, "ea623ed9eb3d43fb5d5b5b6ec0c008f493c52418ca48c5cfad6ccea722072c3f"),
    ("beat_change", "white", "adaptive", 900, "da00f4d008f4a5e80c478d712ec9d3fe2efabef5ec0dedc9f65077312bbd1930"),
    ("beat_change", "white", "fixed", 900, "e67e8d448ed69c5ddf093624f7497101f8d450a00a9ceb6954534934297f6ad7"),
]


@pytest.mark.parametrize("effect,output,mode,count,digest", GOLDEN)
def test_reference_payloads(effect, output, mode, count, digest):
    c = Settings(effect=effect, output=output, cct_mode=mode, **PROFILES[effect])
    engine, hue, policy, onset = Engine(c), HueFilter(c), OutputPolicy(c), OnsetDetector(c)
    rows = []
    for i in range(600):
        t = i * .05
        f = dict(
            rms_dbfs=-90 if 200 <= i < 240 else -20 + i % 10,
            band_power={k: .001 * (1 + (i + j) % 9) for j, k in enumerate(BANDS)},
            flux=.3 if i % 10 == 0 else .01,
        )
        f["onset"] = onset.update(f, t)
        frame = hue.update(engine.step(f, t), t)
        assert MusicFrame.decode(frame.encode()) == frame
        if output == "white":
            assert (frame.hue, frame.saturation, frame.value) == (0, 0, 0)
            assert c.minimum <= frame.brightness <= c.maximum
            assert c.cct_min <= frame.temperature <= c.cct_max
            if mode == "fixed":
                assert frame.temperature == c.cct_fixed
        else:
            assert c.minimum <= frame.value <= c.maximum
            assert (frame.brightness, frame.temperature) == (0, 0)
        rows.append(frame.encode())
        if i % (c.interval_ms // 50) == 0:
            selected = policy.choose(frame, t)
            policy.commit(selected)
            rows.append(selected.encode())
    assert len(rows) == count
    assert sha256("\n".join(rows).encode()).hexdigest() == digest


@pytest.mark.parametrize("kwargs", [
    {"minimum": 400, "maximum": 300},
    {"interval_ms": 10},
    {"hue_speed": float("nan")},
    {"weights": (0,) * 6},
    {"mode": 2},
    {"cct_min": 600, "cct_max": 500},
    {"cct_tau": float("nan")},
    {"cct_speed": -1},
    {"cct_palette": (1001,)},
    {"cct_fixed": 1001},
])
def test_invalid_settings(kwargs):
    with pytest.raises(ValueError):
        Settings(**kwargs)


@pytest.mark.parametrize("payload", [
    "", "2" + "0" * 20, "1" + "z" * 20,
    "1016903e8012c00000000", "1000003e9012c00000000",
])
def test_invalid_payload(payload):
    with pytest.raises(ValueError):
        MusicFrame.decode(payload)


def test_known_codec_vectors():
    assert MusicFrame(1, 0).encode() == "1000003e8012c00000000"
    assert MusicFrame(1, 120).encode() == "1007803e8012c00000000"
    assert MusicFrame(1, 240).encode() == "100f003e8012c00000000"


def test_linear_temperature_rate_limit():
    policy = OutputPolicy(Settings(output="white", cct_speed=100, cct_deadband=0))
    policy.commit(policy.choose(MusicFrame(1, 0, 0, 0, 250, 990), 0))
    assert policy.choose(MusicFrame(1, 0, 0, 0, 250, 10), .3).temperature == 960


def test_hue_wrap_and_rate_limit():
    c = Settings(hue_deadband=0)
    policy = OutputPolicy(c)
    policy.commit(policy.choose(MusicFrame(1, 359), 0))
    assert policy.choose(MusicFrame(1, 1), .3).hue == 1
