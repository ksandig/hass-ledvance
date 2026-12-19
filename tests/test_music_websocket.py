"""Authenticated HA WebSocket integration with real engine and virtual light."""
import asyncio
import json
import logging
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from custom_components.hass_ledvance import music_connection as mc, music_websocket as ws
from custom_components.hass_ledvance.const import DOMAIN
from custom_components.hass_ledvance.music_lifecycle import MUSIC_DATA, MusicLifecycle
from custom_components.hass_ledvance.music_sessions import AudioFeature
from tests.test_music_package_b import VirtualLight

START = dict(entry_id="entry", device_id="light", mode="direct",
             profile_id="preset:ambient_flow", confirm=True)
FRAME = dict(sequence=0, audio_time=.05, rms=.2, peak=.3, flux=.02, bands=[.01]*6)
URL = "https://radio.example.org/live"


class Client:
    def __init__(self, client):
        self.socket = client
        self.index = 0

    async def call(self, cmd, error=None, **args):
        self.index += 1
        await self.socket.send_json({"id": self.index, "type": ws.PREFIX + cmd, **args})
        reply = await asyncio.wait_for(self.socket.receive_json(), 4)
        assert reply["id"] == self.index
        if error:
            assert not reply["success"] and reply["error"]["code"] == error, reply
            return
        assert reply["success"], reply
        assert reply["result"]["version"] == 1
        return reply["result"]


@pytest.fixture
async def studio(hass, hass_ws_client, tmp_path, monkeypatch):
    monkeypatch.setattr(hass.config, "config_dir", str(tmp_path))
    light = VirtualLight()
    started = asyncio.Event()

    async def worker(producer, publish):
        started.set()
        i = 0
        while True:
            publish(producer, AudioFeature(i, (i + 1) * .05, .2, .3, .02, (.01,) * 6, mc.monotonic()))
            i += 1
            await asyncio.sleep(.05)

    life = MusicLifecycle(hass, worker)
    hass.data[MUSIC_DATA] = life
    life.add("entry")
    await life.async_load_recovery()

    def adapter(device):
        if device != "light":
            raise ValueError("Unsupported")
        return light

    hass.data[DOMAIN] = {"entry": SimpleNamespace(
        _stopping=False, music_lan_adapter=adapter,
        data={"light": SimpleNamespace(name="Virtual", is_online=True)})}
    ws.register_music(hass)
    client = Client(await hass_ws_client(hass))
    try:
        yield client, light, life, started
    finally:
        await mc.close_entry(hass, "entry")
        await life.close()


async def test_collections(studio, monkeypatch):
    client, light, life, _ = studio
    for kind in ("stations", "profiles"):
        result = await client.call(kind + "/list")
        assert result["revision"] == 0 and result[kind] == []
        if kind == "profiles":
            assert len(result["presets"]) == 4
        await client.call(kind + "/list", "invalid_format", user_id="other")
    saved = await client.call("profiles/create", revision=0, name="Test", changes={"maximum": 550})
    uid = saved["profiles"][0]["id"]
    await client.call("profiles/update", "revision_conflict", revision=0, profile_id=uid, name="B")
    await client.call("profiles/update", revision=1, profile_id=uid, name="B")
    await client.call("profiles/remove", "invalid_input", revision=2, profile_id="preset:ambient_flow")
    await client.call("profiles/remove", revision=2, profile_id=uid)
    await client.call("stations/custom", "invalid_input", revision=0, name="A", url="http://127.0.0.1/")
    uid = "12345678-1234-4321-9abc-123456789abc"
    monkeypatch.setattr(ws.music_radio, "search", AsyncMock(return_value=[ws.music_radio.RadioStation(uid, "A", URL)]))
    assert (await client.call("search", name="A"))["stations"] == [{"uuid": uid, "name": "A"}]
    await client.call("stations/favorite", revision=0, name="A", uuid=uid)
    await client.call("stations/remove", revision=1, station_id="radio:" + uid)
    for kind in ("stations", "profiles"):
        payload = (await client.call(kind + "/export"))["payload"]
        assert json.loads(payload)[kind] == []
        await client.call(kind + "/import", revision=2 if kind == "stations" else 3, payload=payload)
    assert not light.writes and not life.recovery.pending()


async def test_direct_and_stop(studio):
    client, light, life, _ = studio
    assert (await client.call("devices"))["devices"][0]["available"]
    assert (await client.call("status"))["state"] == "idle"
    saved = await client.call("profiles/create", revision=0, name="White",
                              changes={"output": "white", "cct_mode": "fixed", "cct_fixed": 450})
    start = await client.call("start", **dict(START, profile_id=saved["profiles"][0]["id"]))
    assert start["active"] and start["state"] == "hold"
    sid = start["session"]
    await client.call("start", "busy", **START)
    args = dict(FRAME, session=sid, generation=start["generation"])
    assert (await client.call("feature", **args))["accepted"]
    assert not (await client.call("feature", **args))["accepted"]
    await asyncio.wait_for(light.sent.wait(), 2)
    assert light.frames[0].temperature == 450
    assert (await client.call("status"))["state"] == "live"
    new = await client.call("switch", session=sid, mode="direct")
    assert new["generation"] != start["generation"]
    await client.call("feature", "unauthorized", **args)
    assert (await client.call("feature", **dict(args, generation=new["generation"])))["accepted"]
    assert not (await client.call("stop", session=sid))["recovery_pending"]
    assert light.state == light.original and not life.recovery.pending()
    assert life.quota.counts == (0, 0, 0)
    await client.call("feature", "unauthorized", **args)


async def test_hybrid_and_handover(studio, monkeypatch):
    from custom_components.hass_ledvance import music_library

    client, light, life, started = studio
    monkeypatch.setattr(music_library, "resolve_stream", AsyncMock())
    saved = await client.call("stations/custom", revision=0, name="One", url=URL)
    sid = saved["stations"][0]["id"]
    assert (await client.call("stations/resolve", station_id=sid))["url"] == URL
    start = await client.call("start", **dict(START, mode="hybrid", station_id=sid))
    await asyncio.wait_for(started.wait(), 2)
    await asyncio.wait_for(light.sent.wait(), 2)
    key = life.get("entry").source_for("light")
    assert life.streams.resolve(key) == URL
    await client.call("feature", "unauthorized", session=start["session"], generation=start["generation"], **FRAME)
    await client.call("switch", mode="direct", session=start["session"])
    with pytest.raises(PermissionError):
        life.streams.resolve(key)
    await client.call("switch", mode="hybrid", station_id=sid, session=start["session"])
    key = life.get("entry").source_for("light")
    await client.call("stop", session=start["session"])
    with pytest.raises(PermissionError):
        life.streams.resolve(key)
    assert light.state == light.original and life.quota.counts == (0, 0, 0)


async def wait_idle(hass):
    async with asyncio.timeout(3):
        while hass.data.get(mc.SESSIONS):
            await asyncio.sleep(.01)


async def test_same_user_other_connection_and_disconnect(studio, hass, hass_ws_client):
    client, light, life, _ = studio
    other = Client(await hass_ws_client(hass))
    start = await client.call("start", **START)
    assert not (await other.call("status"))["active"]
    await other.call("start", "busy", **START)
    await other.call("stop", "unauthorized", session=start["session"])
    await other.call("feature", "unauthorized", session=start["session"], generation=start["generation"], **FRAME)
    assert len(light.writes) == 1
    await client.socket.close()
    await wait_idle(hass)
    assert light.state == light.original and not life.recovery.pending()
    assert life.quota.counts == (0, 0, 0)


async def test_permissions(studio, hass, monkeypatch):
    client, light, life, _ = studio
    allowed = Mock(return_value=False)
    monkeypatch.setattr(mc, "can_access_device", allowed)
    assert (await client.call("devices"))["devices"] == []
    await client.call("start", "unauthorized", **START)
    assert not light.writes
    allowed.return_value = True
    await client.call("start", **START)
    allowed.return_value = False
    await client.call("status", "unauthorized")
    await wait_idle(hass)
    assert light.state == light.original and not life.recovery.pending()


@pytest.mark.parametrize(("changes", "code"), [
    ({"confirm": False}, "unauthorized"), ({"confirm": 1}, "invalid_format"),
    ({"user_id": "other"}, "invalid_format"), ({"profile_id": "arbitrary"}, "not_found"),
    ({"mode": "hybrid"}, "invalid_input"), ({"mode": "hybrid", "url": URL}, "invalid_format"),
    ({"mode": "hybrid", "station_id": "missing"}, "not_found"),
    ({"mode": "cloud"}, "invalid_format"), ({"station_id": "x"}, "invalid_input"),
])
async def test_reject_before_activation(studio, hass, changes, code):
    client, light, life, _ = studio
    await client.call("start", code, **dict(START, **changes))
    assert not light.writes and not hass.data.get(mc.SESSIONS) and not life.recovery.pending()


async def test_override_and_unload(studio, hass):
    client, light, life, _ = studio
    await client.call("start", **START)

    async def override(values):
        await light.write_dps(values)
        return "lan"

    await life.async_override_command("light", lambda: {"21": "colour", "20": True}, override)
    assert not (await client.call("status"))["active"]
    await mc.close_entry(hass, "entry")
    assert light.state["21"] == "colour" and light.state["20"]
    assert not life.recovery.pending() and not hass.data[mc.SESSIONS]


async def test_disconnect_before_activation_never_writes(studio, hass, monkeypatch):
    client, light, life, _ = studio
    entered, release = asyncio.Event(), asyncio.Event()

    async def blocked():
        entered.set()
        await release.wait()
        return light.original.copy()

    monkeypatch.setattr(light, "read_dps", blocked)
    await client.socket.send_json({"id": 1, "type": ws.PREFIX + "start", **START})
    await asyncio.wait_for(entered.wait(), 2)
    session = next(iter(hass.data[mc.SESSIONS].values()))
    try:
        await client.socket.close()
        async with asyncio.timeout(2):
            while session.cleanup is None:
                await asyncio.sleep(.01)
    finally:
        release.set()
    await wait_idle(hass)
    assert not light.writes and not life.recovery.pending()
    assert life.ownership.count == 0 and life.quota.counts == (0, 0, 0)


async def test_live_profile_change(studio):
    client, light, life, _ = studio
    start = await client.call("start", **START)
    sid = start["session"]
    await client.call("apply_profile", "not_found", session=sid, profile_id="unknown")
    result = await client.call("apply_profile", session=sid, profile_id="preset:beat_change")
    assert result["generation"] == start["generation"] and result["profile_id"] == "preset:beat_change"
    assert len(light.writes) == 1
    await client.call("feature", session=sid, generation=start["generation"], **FRAME)
    await asyncio.wait_for(light.sent.wait(), 2)
    assert light.frames[0].mode == 0
    await client.call("stop", session=sid)
    assert light.state == light.original


async def test_unsaved_directory_hit(studio, monkeypatch):
    client, light, life, _ = studio
    uid = "12345678-1234-4321-9abc-123456789abc"
    monkeypatch.setattr(ws.music_radio, "lookup", AsyncMock(return_value=ws.music_radio.RadioStation(uid, "A", URL)))
    dns = AsyncMock()
    monkeypatch.setattr(mc, "resolve_stream", dns)
    await client.call("stations/resolve", "invalid_input", radio_uuid=uid, station_id="other")
    assert (await client.call("stations/resolve", radio_uuid=uid))["url"] == URL
    start = await client.call("start", **dict(START, mode="hybrid", radio_uuid=uid))
    assert start["active"] and dns.await_count == 2
    await client.call("stop", session=start["session"])
    assert not (await client.call("stations/list"))["stations"]


@pytest.mark.parametrize("bad", [
    {"sequence": True}, {"audio_time": -1}, {"rms": 2}, {"peak": -1},
    {"flux": "x"}, {"bands": [0]*5}, {"bands": [True]*6}, {"bands": [[]]*6},
])
async def test_bad_features(studio, bad):
    client, light, life, _ = studio
    start = await client.call("start", **START)
    args = dict(FRAME, session=start["session"], generation=start["generation"])
    schema_error = "flux" in bad or len(bad.get("bands", FRAME["bands"])) != 6
    await client.call("feature", "invalid_format" if schema_error else "invalid_input", **(args | bad))
    assert not light.frames and life.get("entry").latest("light") is None


async def test_failed_restore_is_visible_and_blocks_reentry(studio, monkeypatch):
    client, light, life, _ = studio
    start = await client.call("start", **START)
    monkeypatch.setattr(light, "write_dps", AsyncMock(side_effect=OSError("private details")))
    assert (await client.call("stop", session=start["session"]))["recovery_pending"]
    assert life.recovery.pending() and life.quota.counts == (0, 0, 0)
    await client.call("start", "busy", **START)
    assert not (await client.call("devices"))["devices"][0]["available"]


async def test_active_unload(studio, hass):
    client, light, life, _ = studio
    await client.call("start", **START)
    await mc.close_entry(hass, "entry")
    await life.remove("entry")
    assert light.state == light.original and not life.recovery.pending()
    assert not hass.data[mc.SESSIONS] and not (await client.call("devices"))["devices"]


def test_lookup_bounds_release_on_exception(hass):
    with mc.network_slot(hass, "alice"), mc.network_slot(hass, "alice"):
        with pytest.raises(mc.Busy), mc.network_slot(hass, "alice"):
            pytest.fail("Third request admitted")
        with mc.network_slot(hass, "bob"):
            pass
    with mc.network_slot(hass, "alice"):
        pass


@pytest.mark.parametrize("policy", [mc.POLICY_READ, mc.POLICY_CONTROL])
async def test_partial_permission_is_insufficient(hass, studio, monkeypatch, policy):
    from custom_components.hass_ledvance import scene_permissions

    monkeypatch.setattr(scene_permissions, "entity_id_for", lambda *_: "light.test")
    user = SimpleNamespace(is_admin=False, is_active=True, id="alice",
                           permissions=Mock(check_entity=lambda entity, key: key == policy))
    with pytest.raises(PermissionError):
        mc.target(hass, SimpleNamespace(user=user), "entry", "light")
    user.is_active = False
    with pytest.raises(PermissionError):
        mc.owner(SimpleNamespace(user=user))


async def test_failed_switch_preserves_direct_session(studio, monkeypatch):
    client, light, life, _ = studio
    start = await client.call("start", **START)
    monkeypatch.setattr(mc.music_radio, "lookup", AsyncMock(side_effect=mc.music_radio.DirectoryUnavailable()))
    await client.call("switch", "directory_unavailable", session=start["session"], mode="hybrid",
                      radio_uuid="12345678-1234-4321-9abc-123456789abc")
    assert (await client.call("status"))["generation"] == start["generation"]
    assert (await client.call("feature", session=start["session"], generation=start["generation"], **FRAME))["accepted"]
    await client.call("stop", session=start["session"])
    assert light.state == light.original


async def test_music_debug_summary(studio, caplog):
    client, light, _, _ = studio
    caplog.set_level(logging.DEBUG, logger=mc.__name__)
    start = await client.call("start", **START)
    await client.call("feature", session=start["session"], generation=start["generation"], **FRAME)
    await asyncio.wait_for(light.sent.wait(), 2)
    await client.call("stop", session=start["session"])
    messages = [r.getMessage() for r in caplog.records if r.name == mc.__name__]
    begin, end = [m for m in messages if m.startswith("Music ")]
    assert "started mode=direct" in begin and begin.split()[1] == end.split()[1]
    assert "direct_features=1 " in end and "dp27_nowait_returns=0 " not in end
    assert "dp27_nowait_returns=" in end and "snapshot_match=True recovery_pending=False" in end
    assert all(start[key] not in " ".join(messages) for key in ("session", "generation"))
