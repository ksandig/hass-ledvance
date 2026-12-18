"""Profile persistence, separation and virtual DP27 output."""
import asyncio
import json
from dataclasses import FrozenInstanceError, replace
from time import monotonic
from unittest.mock import AsyncMock

import pytest

from custom_components.hass_ledvance import music_profiles as mp
from custom_components.hass_ledvance.music_collection import RevisionConflict
from custom_components.hass_ledvance.music_effect_engine import Settings
from custom_components.hass_ledvance.music_effect_session import EffectSession
from custom_components.hass_ledvance.music_library import library_for
from custom_components.hass_ledvance.music_sessions import AudioFeature, Producer, SourceKey


async def test_defaults_are_copy_only(hass):
    library = mp.profiles_for(hass, "alice")
    blank = await library.snapshot()
    assert {p.settings.effect for p in mp.PRESETS} == {
        "ambient_flow", "bass_pulse", "spectrum_color", "beat_change"
    }
    assert blank.get("preset:ambient_flow").settings == Settings()
    assert blank.get("preset:bass_pulse").settings.maximum == 600
    for preset in mp.PRESETS:
        with pytest.raises(FrozenInstanceError):
            preset.settings.maximum = 1
        with pytest.raises(ValueError):
            await library.update(0, preset.id, name="Edited")
        with pytest.raises(ValueError):
            await library.remove(0, preset.id)
        with pytest.raises(ValueError):
            await library.import_json(0, json.dumps({"schema": 1, "profiles": [preset.data()]}))
    assert await library.snapshot() == blank


@pytest.mark.parametrize("preset", mp.PRESETS, ids=lambda p: p.id)
@pytest.mark.parametrize(("output", "mode"), [("rgb", "adaptive"), ("white", "fixed"), ("white", "adaptive")])
async def test_copy_reload_and_virtual_frame(hass, preset, output, mode):
    library = mp.profiles_for(hass, "alice")
    settings = replace(preset.settings, output=output, palette=(83, 163), cct_mode=mode,
                       cct_fixed=325, weights=(1, 2, 3, 4, 5, 0), minimum=120, maximum=340)
    palette = [83, 163]
    saved = await library.create(0, " Eigene Musik ", source=preset.id, changes={
        "output": output, "palette": palette, "cct_mode": mode, "cct_fixed": 325,
        "weights": [1, 2, 3, 4, 5, 0], "minimum": 120, "maximum": 340,
    })
    palette.clear()
    saved.data()["profiles"][0]["settings"]["palette"].clear()
    hass.data.pop(mp._CACHE)
    restored = await mp.profiles_for(hass, "alice").snapshot()
    assert restored == saved
    profile = restored.profiles[0]
    assert profile.name == "Eigene Musik" and profile.settings == settings
    sessions = [EffectSession(s) for s in (settings, profile.settings)]
    producer = Producer(SourceKey("alice", "reference", "direct"), "1")
    now = monotonic()
    for i in range(12):
        t = i * .05
        feature = AudioFeature(i, t, .2, .4, .1, (.003,) * 6, now + t)
        for session in sessions:
            assert session.accept(producer, feature)
        a, b = [session.tick(producer, now + t) for session in sessions]
        assert a == b
        if i == 0:
            assert a is not None and a.encode() == b.encode()
            if output == "white":
                assert a.value == 0 and 120 <= a.brightness <= 340
                if mode == "fixed":
                    assert a.temperature == 325
            else:
                assert a.brightness == 0 and 120 <= a.value <= 340


async def test_personal_copy_and_independent_revisions(hass):
    library = mp.profiles_for(hass, "alice")
    assert library is mp.profiles_for(hass, "alice")
    await library_for(hass, "alice").custom(0, "A", "https://example.org/live")
    first = await library.create(0, "Abend", changes={"attack": 2.5})
    uid = first.profiles[0].id
    second = await library.create(1, "Kopie", source=uid)
    assert second.profiles[1].settings == first.profiles[0].settings
    assert second.profiles[1].id != uid
    updated = await library.update(2, uid, name="Sauna", changes={"release": 4.5})
    assert updated.get(uid).settings == replace(first.get(uid).settings, release=4.5)
    assert updated.profiles[1] == second.profiles[1]
    assert (await mp.profiles_for(hass, "bob").snapshot()).profiles == ()
    assert (await library_for(hass, "alice").snapshot()).revision == 1
    assert (await library.remove(3, uid)).profiles == second.profiles[1:]
    with pytest.raises(KeyError):
        await library.update(4, uid, name="Deleted")


@pytest.mark.parametrize("change", [
    {"minimum": True}, {"mode": False}, {"interval_ms": 100.0}, {"interval_ms": 25},
    {"suppress": 1}, {"unknown": 1}, {"effect": "other"}, {"maximum": 10},
    {"palette": []}, {"palette": [360]}, {"palette": [True]}, {"palette": [1] * 65},
    {"weights": [True] * 6}, {"weights": [0] * 6}, {"weights": [1] * 5},
    {"attack": float("nan")}, {"release": float("inf")}, {"attack": 10**400},
    {"output": "mixed"}, {"cct_fixed": 1001}, {"cct_min": 600},
    {"cct_palette": [1.5]}, {"hue_tau": -1}, {"cct_speed": "50"},
    {"onset_gap": 0}, {"onset_sensitivity": 1.1}, {"sensitivity": None},
])
async def test_bad_edits_preserve_revision(hass, change):
    library = mp.profiles_for(hass, "alice")
    original = await library.create(0, "A")
    with pytest.raises(ValueError):
        await library.update(1, original.profiles[0].id, changes=change)
    assert await library.snapshot() == original


async def test_portable_merge_conflict_and_replace(hass):
    library = mp.profiles_for(hass, "alice")
    saved = await library.create(0, "Licht", changes={"output": "white", "cct_palette": [200, 300]})
    payload = saved.export_json()
    assert set(json.loads(payload)) == {"schema", "profiles"}
    other = mp.profiles_for(hass, "bob")
    await other.create(0, "B")
    merged = await other.import_json(1, payload)
    assert merged.profiles[1] == saved.profiles[0]
    assert await other.import_json(2, payload) == merged
    await other.update(2, saved.profiles[0].id, name="B2")
    with pytest.raises(ValueError, match="conflict"):
        await other.import_json(3, payload)
    assert (await other.import_json(3, payload, replace=True)).profiles == saved.profiles
    assert (await other.import_json(4, mp.Profiles().export_json(), replace=True)).profiles == ()


async def test_invalid_import_is_atomic(hass):
    library = mp.profiles_for(hass, "alice")
    original = await library.create(0, "A")
    row = original.data()["profiles"][0]
    for rows in ([row, row], [row] * 129, [dict(row, id="user:bad")],
                 [dict(row, name=" ")], [dict(row, settings={})], [dict(row, extra=True)],
                 [dict(row, settings=dict(row["settings"], minimum=True))]):
        with pytest.raises(ValueError):
            await library.import_json(1, json.dumps({"schema": 1, "profiles": rows}), replace=True)
    for payload in ('{"schema":1,"schema":1,"profiles":[]}', '{"schema":2,"profiles":[]}',
                    '{"schema":1,"stations":[]}', "x" * 1048577):
        with pytest.raises(ValueError):
            await library.import_json(1, payload, replace=True)
    assert await library.snapshot() == original


async def test_optimistic_concurrency_and_readback(hass):
    library = mp.profiles_for(hass, "alice")
    results = await asyncio.gather(library.create(0, "A"), library.create(0, "B"), return_exceptions=True)
    assert sum(isinstance(x, RevisionConflict) for x in results) == 1
    store = AsyncMock()
    store.async_load.return_value = None
    with pytest.raises(OSError):
        await mp.ProfileLibrary(store).create(0, "A")
    store.async_load.return_value = {"schema": 99, "revision": 0, "profiles": []}
    store.async_save.reset_mock()
    with pytest.raises(ValueError):
        await mp.ProfileLibrary(store).create(0, "B")
    store.async_save.assert_not_awaited()
