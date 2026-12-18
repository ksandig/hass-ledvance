"""User-scoped, revision-checked station library. No implicit network or playback."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from urllib.parse import parse_qsl, urlsplit
from uuid import uuid4

from homeassistant.core import HomeAssistant

from . import music_radio
from .const import DOMAIN
from .music_collection import MusicCollection, RevisionConflict, collection_for
from .music_radio import label, station_uuid
from .music_stream_policy import parse_stream_url, resolve_stream

_MAX_ITEMS = 256
_LIBRARIES = f"{DOMAIN}_music_libraries"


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


class StationLibrary(MusicCollection[Library]):
    snapshot_type = Library
    item_field = "stations"
    max_items = _MAX_ITEMS
    decode = staticmethod(_decode)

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
    return collection_for(hass, user_id, namespace="music_library", cache=_LIBRARIES,
                          factory=StationLibrary)
