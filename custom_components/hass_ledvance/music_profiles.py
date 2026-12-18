"""Personal Music Studio profiles. Profile edits never start or alter playback."""
from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, fields
from uuid import UUID, uuid4

from homeassistant.core import HomeAssistant

from .const import DOMAIN
from .music_collection import MusicCollection, collection_for
from .music_effect_engine import PROFILES, Settings

_CACHE = f"{DOMAIN}_music_profiles"
_LIMIT = 128
_DEFAULTS = {field.name: field.default for field in fields(Settings)}


def _number(value) -> bool:
    return type(value) in (float, int) and -1e9 <= value <= 1e9 and math.isfinite(value)


def _settings(values: dict) -> Settings:
    """Check JSON types before the engine validates its own ranges and relationships."""
    if not isinstance(values, dict) or values.keys() != _DEFAULTS.keys():
        raise ValueError("Incomplete or unknown profile fields")
    clean = {}
    for key, default in _DEFAULTS.items():
        value = values[key]
        if isinstance(default, tuple):
            if type(value) not in (tuple, list) or not 1 <= len(value) <= 64:
                raise ValueError("Invalid profile array")
            if key == "weights" and not all(_number(v) for v in value):
                raise ValueError("Invalid band weights")
            value = tuple(value)
        elif isinstance(default, float):
            if not _number(value):
                raise ValueError("Invalid profile number")
            value = float(value)
        elif type(value) is not type(default):
            raise ValueError("Invalid profile value type")
        clean[key] = value
    return Settings(**clean)


def _name(value: str) -> str:
    if not isinstance(value, str) or not value.isprintable() or not 1 <= len(value.strip()) <= 100:
        raise ValueError("Invalid profile name")
    return value.strip()


def _personal(profile_id: str) -> None:
    if not isinstance(profile_id, str) or not profile_id.startswith("user:"):
        raise ValueError("Only personal profiles can be changed")
    uid = UUID(profile_id[5:])
    if not uid.int or profile_id != f"user:{uid}":
        raise ValueError("Invalid profile ID")


@dataclass(frozen=True, slots=True)
class Profile:
    id: str
    name: str
    settings: Settings

    def data(self) -> dict:
        row = asdict(self)
        for key, value in row["settings"].items():
            if isinstance(value, tuple):
                row["settings"][key] = list(value)
        return row


PRESETS = tuple(
    Profile("preset:" + effect, effect.replace("_", " ").title(),
            Settings(effect=effect, **overrides))
    for effect, overrides in PROFILES.items()
)


@dataclass(frozen=True, slots=True)
class Profiles:
    revision: int = 0
    profiles: tuple[Profile, ...] = ()

    def get(self, profile_id: str) -> Profile:
        for item in (*PRESETS, *self.profiles):
            if item.id == profile_id:
                return item
        raise KeyError("Unknown music profile")

    def data(self) -> dict:
        return {"schema": 1, "profiles": [item.data() for item in self.profiles]}

    def export_json(self) -> str:
        return json.dumps(self.data(), ensure_ascii=False, allow_nan=False, separators=(",", ":"))


class ProfileLibrary(MusicCollection[Profiles]):
    snapshot_type = Profiles
    item_field = "profiles"
    max_items = _LIMIT

    @staticmethod
    def decode(data: dict) -> tuple[Profile, ...]:
        if (not isinstance(data, dict) or set(data) != {"schema", "profiles"}
                or type(data["schema"]) is not int or data["schema"] != 1
                or not isinstance(data["profiles"], list) or len(data["profiles"]) > _LIMIT):
            raise ValueError("Invalid profile collection")
        items = {}
        for row in data["profiles"]:
            if not isinstance(row, dict) or set(row) != {"id", "name", "settings"}:
                raise ValueError("Invalid profile")
            uid = row["id"]
            _personal(uid)
            if uid in items or _name(row["name"]) != row["name"]:
                raise ValueError("Duplicate ID or invalid profile name")
            items[uid] = Profile(uid, row["name"], _settings(row["settings"]))
        return tuple(items.values())

    async def create(self, revision: int, name: str, *, source: str = "preset:ambient_flow",
                     changes: dict | None = None) -> Profiles:
        """Copy a preset or personal profile with optional explicit overrides."""
        if changes is not None and not isinstance(changes, dict):
            raise ValueError("Expected settings object")
        overrides = {} if changes is None else changes.copy()

        def change(items):
            original = Profiles(revision, tuple(items.values())).get(source)
            settings = _settings(asdict(original.settings) | overrides)
            uid = f"user:{uuid4()}"
            items[uid] = Profile(uid, _name(name), settings)

        return await self._commit(revision, change)

    async def update(self, revision: int, profile_id: str, *, name: str | None = None,
                     changes: dict | None = None) -> Profiles:
        _personal(profile_id)
        if changes is not None and not isinstance(changes, dict):
            raise ValueError("Expected settings object")
        overrides = {} if changes is None else changes.copy()

        def change(items):
            original = items[profile_id]
            settings = _settings(asdict(original.settings) | overrides)
            items[profile_id] = Profile(profile_id, original.name if name is None else _name(name), settings)

        return await self._commit(revision, change)

    async def remove(self, revision: int, profile_id: str) -> Profiles:
        _personal(profile_id)
        return await self._commit(revision, lambda items: items.pop(profile_id))


def profiles_for(hass: HomeAssistant, user_id: str) -> ProfileLibrary:
    """The authenticated connection supplies the user ID."""
    return collection_for(hass, user_id, namespace="music_profiles", cache=_CACHE,
                          factory=ProfileLibrary)
