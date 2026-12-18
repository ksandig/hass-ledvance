"""Authenticated Music Studio v1 commands. No arbitrary service or DPS calls."""
from __future__ import annotations

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import callback

from . import music_radio
from .const import DOMAIN
from .music_collection import RevisionConflict
from .music_connection import SESSIONS, Busy, Session, network_slot, owner, resolve_station, target
from .music_library import library_for
from .music_lifecycle import MUSIC_DATA
from .music_profiles import PRESETS, profiles_for

PREFIX = f"{DOMAIN}/music/v1/"
_TEXT = vol.All(str, vol.Length(min=1, max=256))
_MODE = vol.In(("direct", "hybrid"))
_STATION = {"station_id?": _TEXT, "radio_uuid?": _TEXT}
_SOURCE = {"mode": _MODE, **_STATION}
_DEVICE = {"entry_id": _TEXT, "device_id": _TEXT}
_SCHEMA = {
    "devices": {},
    "search": {k + "?": str for k in ("name", "country", "language", "tag")}
              | {"limit?": int, "offset?": int},
    "stations/resolve": _STATION,
    "stations/favorite": {"revision": int, "uuid": _TEXT, "name": _TEXT},
    "stations/custom": {"revision": int, "name": _TEXT, "url": str, "station_id?": _TEXT},
    "stations/remove": {"revision": int, "station_id": _TEXT},
    "profiles/create": {"revision": int, "name": _TEXT, "source?": _TEXT, "changes?": dict},
    "profiles/update": {"revision": int, "profile_id": _TEXT, "name?": _TEXT, "changes?": dict},
    "profiles/remove": {"revision": int, "profile_id": _TEXT},
    "start": {**_DEVICE, **_SOURCE, "profile_id": _TEXT, "confirm": bool},
    "switch": {"session": _TEXT, **_SOURCE},
    "apply_profile": {"session": _TEXT, "profile_id": _TEXT},
    "feature": {"session": _TEXT, "generation": _TEXT, "sequence": int,
                "audio_time": vol.Any(int, float), "rms": vol.Any(int, float),
                "peak": vol.Any(int, float), "flux": vol.Any(int, float),
                "bands": vol.All(list, vol.Length(min=6, max=6))},
    "status": {},
    "stop": {"session": _TEXT},
}
for _collection in ("stations", "profiles"):
    _SCHEMA[_collection + "/list"] = {}
    _SCHEMA[_collection + "/export"] = {}
    _SCHEMA[_collection + "/import"] = {"revision": int, "payload": str, "replace?": bool}


async def _collection_command(hass, user_id, command, args):
    kind, action = command.split("/")
    library = (profiles_for if kind == "profiles" else library_for)(hass, user_id)
    if action == "export":
        return {"payload": (await library.snapshot()).export_json()}
    if action == "resolve":
        return {"url": await resolve_station(hass, user_id, args)}
    if action == "list":
        snapshot = await library.snapshot()
    elif action == "import":
        snapshot = await library.import_json(**args)
    else:
        # Only the fixed methods in the command schema are registered.
        snapshot = await getattr(library, action)(**args)
    result = {**snapshot.data(), "revision": snapshot.revision}
    if kind == "profiles":
        result["presets"] = [preset.data() for preset in PRESETS]
    return result


def _devices(hass, connection):
    devices = []
    lifecycle = hass.data.get(MUSIC_DATA)
    for entry, coordinator in hass.data.get(DOMAIN, {}).items():
        if lifecycle is None or lifecycle.get(entry) is None:
            continue
        for device, info in (coordinator.data or {}).items():
            try:
                target(hass, connection, entry, device).music_lan_adapter(device)
            except Exception:
                continue
            devices.append({"entry_id": entry, "device_id": device, "name": info.name,
                            "available": info.is_online and lifecycle.recovery.can_acquire(device)})
    return {"devices": devices}


async def _dispatch(hass, connection, command, msg):
    user_id = owner(connection)
    args = {k: v for k, v in msg.items() if k not in ("id", "type")}
    if command == "devices":
        return _devices(hass, connection)
    if command == "search":
        with network_slot(hass, user_id):
            rows = await music_radio.search(**args)
        return {"stations": [{"uuid": s.uuid, "name": s.name} for s in rows]}
    if "/" in command:
        return await _collection_command(hass, user_id, command, args)
    if command == "start":
        if msg["confirm"] is not True:
            raise PermissionError
        return await Session(hass, connection, msg).start(msg)
    current = hass.data.get(SESSIONS, {}).get(id(connection))
    if current is None and command == "status":
        return {"active": False, "state": "idle"}
    if (current is None or current.connection is not connection or current.user_id != user_id
            or (command != "status" and msg["session"] != current.id)):
        raise PermissionError
    if command == "stop":
        return {"active": False, "recovery_pending": not await current.stop()}
    try:
        current.check()
    except PermissionError:
        current.disconnect()
        raise
    if command == "status":
        return current.status()
    if command == "switch":
        return await current.switch(msg)
    if command == "apply_profile":
        return await current.apply_profile(msg["profile_id"])
    if command == "feature":
        return current.publish(msg)
    raise ValueError("Invalid command")


def _handler(command, fields):
    schema = {vol.Required("type"): PREFIX + command}
    for key, validator in fields.items():
        marker = vol.Optional(key[:-1]) if key.endswith("?") else vol.Required(key)
        schema[marker] = validator

    @websocket_api.websocket_command(schema)
    @websocket_api.async_response
    async def handle(hass, connection, msg):
        try:
            result = await _dispatch(hass, connection, command, msg)
        except PermissionError:
            code = "unauthorized"
        except RevisionConflict:
            code = "revision_conflict"
        except Busy:
            code = "busy"
        except music_radio.DirectoryUnavailable:
            code = "directory_unavailable"
        except KeyError:
            code = "not_found"
        except (ValueError, TypeError, OverflowError):
            code = "invalid_input"
        except Exception:
            code = "unavailable"
        else:
            connection.send_result(msg["id"], {"version": 1, **result})
            return
        connection.send_error(msg["id"], code, "Music request failed")

    return handle


@callback
def register_music(hass):
    for command, fields in _SCHEMA.items():
        websocket_api.async_register_command(hass, _handler(command, fields))
