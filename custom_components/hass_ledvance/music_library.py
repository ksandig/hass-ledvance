"""User-scoped, revision-checked station library. No implicit network or playback."""
from __future__ import annotations

import asyncio
import json
from dataclasses import asdict, dataclass
from hashlib import sha256
from urllib.parse import parse_qsl, urlsplit
from uuid import uuid4

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from . import music_radio
from .const import DOMAIN
from .music_radio import label, station_uuid
from .music_stream_policy import parse_stream_url, resolve_stream

_MAX_ITEMS = 256
_MAX_BYTES = 1024 * 1024
_LIBRARIES = f"{DOMAIN}_music_libraries"


class RevisionConflict(RuntimeError):
    """Reload before editing this library again."""


@dataclass(frozen=True, slots=True)
class Station:
    id: str
    name: str
    url: str | None = None

    def __post_init__(self):
        if not isinstance(self.id, str) or ":" not in self.id:
            raise ValueError("Invalid station ID")
        kind, uid = self.id.split(":", 1)
        if kind not in ("radio", "custom") or uid != station_uuid(uid):
            raise ValueError("Invalid station ID")
        if label(self.name) != self.name:
            raise ValueError("Invalid station name")
        if kind == "custom":
            parse_stream_url(self.url)
            # Custom URLs are portable in exports. Reject common credential fields.
            sensitive = {"token", "accesstoken", "apikey", "auth", "authorization",
                         "password", "passwd", "signature", "sig", "key", "secret"}
            for key, _ in parse_qsl(urlsplit(self.url).query, keep_blank_values=True):
                if key.lower().replace("_", "").replace("-", "") in sensitive:
                    raise ValueError("Credential-bearing station URL")
        elif self.url is not None:
            raise ValueError("Radio favorites may not override the directory URL")


@dataclass(frozen=True, slots=True)
class Library:
    revision: int = 0
    stations: tuple[Station, ...] = ()

    def data(self) -> dict:
        return {"schema": 1, "stations": [asdict(item) for item in self.stations]}

    def export_json(self) -> str:
        return json.dumps(self.data(), ensure_ascii=False, separators=(",", ":"))

    def get(self, station_id: str) -> Station:
        for item in self.stations:
            if item.id == station_id:
                return item
        raise KeyError("Station not found")


def _decode(data: dict) -> tuple[Station, ...]:
    if (not isinstance(data, dict) or set(data) != {"schema", "stations"}
            or type(data["schema"]) is not int or data["schema"] != 1
            or not isinstance(data["stations"], list) or len(data["stations"]) > _MAX_ITEMS):
        raise ValueError("Invalid station library")
    result = {}
    for row in data["stations"]:
        if not isinstance(row, dict) or set(row) != {"id", "name", "url"}:
            raise ValueError("Invalid station record")
        item = Station(**row)
        if item.id in result:
            raise ValueError("Duplicate station")
        result[item.id] = item
    return tuple(result.values())


def _unique(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return data


class StationLibrary:
    """One writer lock per HA user. Always load the latest stored revision."""

    def __init__(self, store: Store) -> None:
        self._store = store
        self._lock = asyncio.Lock()

    async def _read(self) -> Library:
        data = await self._store.async_load()
        if data is None:
            return Library()
        if (not isinstance(data, dict) or type(data.get("revision")) is not int
                or data["revision"] < 0):
            raise ValueError("Invalid stored revision")
        return Library(data["revision"], _decode({k: v for k, v in data.items() if k != "revision"}))

    async def snapshot(self) -> Library:
        async with self._lock:
            return await self._read()

    async def _commit(self, revision: int, change) -> Library:
        async with self._lock:
            old = await self._read()
            if type(revision) is not int or old.revision != revision:
                raise RevisionConflict("Station library changed")
            items = {s.id: s for s in old.stations}
            change(items)
            if len(items) > _MAX_ITEMS:
                raise ValueError("Station library full")
            if tuple(items.values()) == old.stations:
                return old
            new = Library(revision + 1, tuple(items.values()))

            async def save():
                await self._store.async_save({**new.data(), "revision": new.revision})
                if await self._read() != new:
                    raise OSError("Station library write failed")

            task = asyncio.create_task(save())
            cancelled = False
            while not task.done():
                try:
                    await asyncio.shield(task)
                except asyncio.CancelledError:
                    cancelled = True
            task.result()
            if cancelled:
                raise asyncio.CancelledError
            return new

    async def favorite(self, revision: int, uuid: str, name: str) -> Library:
        station = Station("radio:" + station_uuid(uuid), label(name))
        return await self._commit(revision, lambda items: items.update({station.id: station}))

    async def custom(self, revision: int, name: str, url: str, *, station_id: str | None = None) -> Library:
        station = Station("custom:" + str(uuid4()) if station_id is None else station_id, label(name), url)
        if not station.id.startswith("custom:"):
            raise ValueError("Expected custom station")

        def change(items):
            if station_id is not None and station_id not in items:
                raise KeyError("Station not found")
            items[station.id] = station

        return await self._commit(revision, change)

    async def remove(self, revision: int, station_id: str) -> Library:
        return await self._commit(revision, lambda items: items.pop(station_id))

    async def import_json(self, revision: int, payload: str, *, replace: bool = False) -> Library:
        if (type(replace) is not bool or not isinstance(payload, str) or len(payload) > _MAX_BYTES
                or len(payload.encode("utf-8")) > _MAX_BYTES):
            raise ValueError("Invalid import")
        try:
            stations = _decode(json.loads(payload, object_pairs_hook=_unique))
        except RecursionError:
            raise ValueError("Import nested too deeply") from None

        def change(items):
            if replace:
                items.clear()
            for item in stations:
                if item.id in items and items[item.id] != item:
                    raise ValueError("Station import conflict")
                items[item.id] = item

        return await self._commit(revision, change)

    async def resolve(self, station_id: str) -> str:
        """Resolve on explicit selection. Transport must revalidate at connection time."""
        before = await self.snapshot()
        station = before.get(station_id)
        url = station.url
        if url is None:
            url = (await music_radio.lookup(station.id.split(":", 1)[1])).url
        await resolve_stream(url)
        if (await self.snapshot()).revision != before.revision:
            raise RevisionConflict("Station library changed during lookup")
        return url


def library_for(hass: HomeAssistant, user_id: str) -> StationLibrary:
    """Trusted internal boundary. Derive user_id from the authenticated HA session."""
    if not isinstance(user_id, str) or not user_id.strip() or len(user_id) > 256:
        raise ValueError("Invalid owner")
    key = f"{DOMAIN}.music_library.{sha256(user_id.encode()).hexdigest()}"
    libraries = hass.data.setdefault(_LIBRARIES, {})
    if key not in libraries:
        libraries[key] = StationLibrary(Store(hass, 1, key, private=True, atomic_writes=True))
    return libraries[key]
