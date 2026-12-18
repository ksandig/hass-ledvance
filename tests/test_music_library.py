"""Station library acceptance without radio, light, or cloud traffic."""
import asyncio
import json
from unittest.mock import AsyncMock

import pytest

from custom_components.hass_ledvance import music_library as lib, music_radio as radio

UID = "12345678-1234-4321-9abc-123456789abc"
URL = "https://radio.example.org/live"


async def test_real_store_roundtrip_and_owner_isolation(hass):
    library = lib.library_for(hass, "alice")
    assert library is lib.library_for(hass, "alice")
    saved = await library.favorite(0, UID.upper(), "  Café  ")
    assert saved.stations == (lib.Station("radio:" + UID, "Café"),)
    assert await library.favorite(1, UID, "Café") == saved
    saved = await library.custom(1, "Local choice", URL)
    custom_id = saved.stations[1].id
    assert (await lib.library_for(hass, "bob").snapshot()).stations == ()
    hass.data.pop(lib._LIBRARIES)
    library = lib.library_for(hass, "alice")
    assert await library.snapshot() == saved
    updated = await library.custom(2, "Edited", URL + "2", station_id=custom_id)
    assert updated.get(custom_id).url == URL + "2"
    assert (await library.remove(3, custom_id)).stations == saved.stations[:1]
    with pytest.raises(KeyError):
        await library.custom(4, "Missing", URL, station_id=custom_id)


async def test_import_merge_replace_conflicts_and_no_revision_injection(hass):
    library = lib.library_for(hass, "alice")
    original = await library.favorite(0, UID, "A")
    exported = original.export_json()
    assert "revision" not in exported and "alice" not in exported
    other = lib.library_for(hass, "bob")
    await other.custom(0, "One", URL)
    merged = await other.import_json(1, exported)
    assert len(merged.stations) == 2
    assert await other.import_json(2, exported) == merged
    await other.favorite(2, UID, "B")
    with pytest.raises(ValueError, match="conflict"):
        await other.import_json(3, exported)
    assert (await other.snapshot()).revision == 3
    restored = await other.import_json(3, exported, replace=True)
    assert restored.revision == 4 and restored.stations == original.stations


@pytest.mark.parametrize("bad", [
    "{}", "[]", "{", '{"schema":1,"stations":[],"schema":1}',
    '{"schema":true,"stations":[]}', '{"schema":1,"stations":[],"revision":0}',
    '{"schema":1,"stations":[null]}', pytest.param("[" * 2000, id="nested"), pytest.param("a" * (1024 * 1024 + 1), id="oversize"),
])
async def test_invalid_import_leaves_state_unchanged(hass, bad):
    library = lib.library_for(hass, "alice")
    before = await library.custom(0, "Valid", URL)
    with pytest.raises(ValueError):
        await library.import_json(1, bad, replace=True)
    assert await library.snapshot() == before


async def test_import_rejects_duplicate_ids_url_substitution_and_size(hass):
    library = lib.library_for(hass, "alice")
    before = await library.favorite(0, UID, "A")
    row = before.data()["stations"][0]
    for rows in ([row, row], [dict(row, url=URL)], [row] * 257,
                 [row, dict(row, id="custom:" + UID, url="http://127.0.0.1/")]):
        with pytest.raises(ValueError):
            await library.import_json(1, json.dumps({"schema": 1, "stations": rows}), replace=True)
        assert await library.snapshot() == before


@pytest.mark.parametrize("url", [
    "file:///etc/hosts", "http://localhost", "http://127.0.0.1/", "http://a.local/",
    URL + "?access_token=secret", URL + "?%61pi-Key=secret",
    "https://user:pass@example.org/", "https://a.org:8888/", None, "http://a.org/#secret",
])
async def test_bad_custom_urls(hass, url):
    library = lib.library_for(hass, "alice")
    with pytest.raises(ValueError):
        await library.custom(0, "Bad", url)
    assert await library.snapshot() == lib.Library()


async def test_concurrent_edits(hass):
    library = lib.library_for(hass, "alice")
    results = await asyncio.gather(library.custom(0, "A", URL), library.favorite(0, UID, "B"),
                                   return_exceptions=True)
    assert sum(isinstance(x, lib.RevisionConflict) for x in results) == 1
    assert (await library.snapshot()).revision == 1
    with pytest.raises(lib.RevisionConflict):
        await library.favorite(True, UID, "B")


async def test_failed_write_and_unknown_schema_never_report_success():
    store = AsyncMock()
    store.async_load.return_value = None
    library = lib.StationLibrary(store)
    with pytest.raises(OSError):
        await library.custom(0, "A", URL)
    store.async_save.reset_mock()
    store.async_load.return_value = {"schema": 2, "revision": 0, "stations": []}
    with pytest.raises(ValueError):
        await library.custom(0, "A", URL)
    store.async_save.assert_not_awaited()


async def test_cancelled_write_drains_before_next_edit():
    store = AsyncMock()
    store.async_load.return_value = None
    start, finish = asyncio.Event(), asyncio.Event()

    async def save(data):
        start.set()
        await finish.wait()
        store.async_load.return_value = data

    store.async_save.side_effect = save
    library = lib.StationLibrary(store)
    write = asyncio.create_task(library.custom(0, "A", URL))
    await asyncio.wait_for(start.wait(), 2)
    write.cancel()
    await asyncio.sleep(0)
    assert not write.done()
    finish.set()
    with pytest.raises(asyncio.CancelledError):
        await write
    with pytest.raises(lib.RevisionConflict):
        await library.custom(0, "B", URL)


async def test_fresh_urls_and_stale_lookup_rejected(hass, monkeypatch):
    library = lib.library_for(hass, "alice")
    saved = await library.favorite(0, UID, "A")
    station_id = saved.stations[0].id
    dns = AsyncMock()
    monkeypatch.setattr(lib, "resolve_stream", dns)
    lookup = AsyncMock(side_effect=[radio.RadioStation(UID, "A", URL + str(i)) for i in range(3)])
    monkeypatch.setattr(radio, "lookup", lookup)
    assert await library.resolve(station_id) == URL + "0"
    assert await library.resolve(station_id) == URL + "1"
    assert URL not in (await library.snapshot()).export_json()

    async def delete_during_resolution(url):
        await library.remove(1, station_id)

    dns.side_effect = delete_during_resolution
    with pytest.raises(lib.RevisionConflict):
        await library.resolve(station_id)
    assert dns.await_count == 3


async def test_custom_resolution_rechecks_dns_without_directory(hass, monkeypatch):
    library = lib.library_for(hass, "alice")
    lookup = AsyncMock()
    monkeypatch.setattr(radio, "lookup", lookup)
    dns = AsyncMock(side_effect=[None, ValueError("Non-public")])
    monkeypatch.setattr(lib, "resolve_stream", dns)
    saved = await library.custom(0, "A", URL)
    dns.assert_not_awaited()
    assert await library.resolve(saved.stations[0].id) == URL
    with pytest.raises(ValueError, match="Non-public"):
        await library.resolve(saved.stations[0].id)
    lookup.assert_not_awaited()
