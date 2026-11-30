"""Versioned, entry-scoped scene storage with atomic in-memory updates."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Protocol
from uuid import uuid4

from .scene_codec import decode_scene
from .scene_library import Preset, ImportResult, import_tuya_catalog
from .scene_validator import is_valid_scene


class StorageBackend(Protocol):
    async def async_load(self) -> dict | None: ...
    async def async_save(self, data: dict) -> None: ...


@dataclass(frozen=True)
class UserScene:
    id: str
    name: str
    payload: str


def _name(value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("scene name must not be empty")
    return value.strip()


def _payload(value: str, *, authoring: bool) -> str:
    scene = decode_scene(value)
    if authoring and not is_valid_scene(scene):
        raise ValueError("scene violates authoring policy")
    return value.lower()


def _device(value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("device ID must not be empty")
    return value


class SceneStorage:
    """Persist user scenes and last known good per-device catalogs.

    The backend owns disk persistence. All mutations are serialized and
    only published to readers after successful persistence.
    """

    def __init__(self, backend: StorageBackend) -> None:
        self._backend = backend
        self._lock = asyncio.Lock()
        self._loaded = False
        self._closed = False
        self._users: dict[str, UserScene] = {}
        self._catalogs: dict[str, tuple[Preset, ...]] = {}

    def _require_loaded(self) -> None:
        if not self._loaded:
            raise RuntimeError("scene storage has not been loaded")
        if self._closed:
            raise RuntimeError("scene storage is closed")

    async def async_close(self) -> None:
        """Drain writes before a replacement coordinator loads the same file."""
        async with self._lock:
            self._closed = True

    async def async_load(self) -> None:
        async with self._lock:
            if self._closed:
                raise RuntimeError("scene storage is closed")
            if self._loaded:
                return
            raw = await self._backend.async_load()
            if raw is None:
                self._loaded = True
                return
            if not isinstance(raw, dict) or raw.get("schema") != 1:
                raise ValueError("unsupported scene storage schema")
            users: dict[str, UserScene] = {}
            catalogs: dict[str, tuple[Preset, ...]] = {}
            for row in raw["users"]:
                scene_id = row["id"]
                if not isinstance(scene_id, str) or not scene_id.startswith("user:") or scene_id in users:
                    raise ValueError("invalid or duplicate user scene ID")
                users[scene_id] = UserScene(scene_id, _name(row["name"]), _payload(row["payload"], authoring=False))
            for device_id, rows in raw["catalogs"].items():
                result = import_tuya_catalog([{"dpCode": "scene_data", "data": rows}])
                if result.errors:
                    raise ValueError("invalid stored catalog")
                catalogs[_device(device_id)] = result.presets
            self._users, self._catalogs = users, catalogs
            self._loaded = True

    def users(self) -> tuple[UserScene, ...]:
        self._require_loaded()
        return tuple(self._users.values())

    def catalog(self, device_id: str) -> tuple[Preset, ...]:
        self._require_loaded()
        return self._catalogs.get(device_id, ())

    async def _save(self, users: dict[str, UserScene], catalogs: dict[str, tuple[Preset, ...]]) -> None:
        data = {
            "schema": 1,
            "users": [{"id": s.id, "name": s.name, "payload": s.payload} for s in users.values()],
            "catalogs": {
                device_id: [{
                    "id": int(p.id.removeprefix("tuya:")),
                    "name": p.name, "sceneData": p.payload,
                    "plateName": p.category, "plateKey": p.category_key,
                    "sceneNum": p.scene_num, "icon": p.icon,
                    "selectCellBackground": p.background,
                } for p in presets]
                for device_id, presets in catalogs.items()
            },
        }
        task = asyncio.create_task(self._backend.async_save(data))
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError:
            await task
            self._users, self._catalogs = users, catalogs
            raise
        self._users, self._catalogs = users, catalogs

    async def async_create(self, name: str, payload: str, *, imported: bool = False) -> UserScene:
        """Imported wire-valid scenes retain unknown values."""
        async with self._lock:
            self._require_loaded()
            scene = UserScene(f"user:{uuid4()}", _name(name), _payload(payload, authoring=not imported))
            await self._save({**self._users, scene.id: scene}, self._catalogs)
            return scene

    async def async_update(self, scene_id: str, *, name: str | None = None, payload: str | None = None) -> UserScene:
        async with self._lock:
            self._require_loaded()
            old = self._users[scene_id]
            scene = UserScene(old.id, old.name if name is None else _name(name),
                              old.payload if payload is None else _payload(payload, authoring=True))
            await self._save({**self._users, scene_id: scene}, self._catalogs)
            return scene

    async def async_delete(self, scene_id: str) -> None:
        async with self._lock:
            self._require_loaded()
            users = self._users.copy()
            del users[scene_id]
            await self._save(users, self._catalogs)

    async def async_cache_catalog(self, device_id: str, data: object) -> ImportResult:
        """Never replace a good cache with an empty or partially failed response."""
        result = import_tuya_catalog(data)
        async with self._lock:
            self._require_loaded()
            _device(device_id)
            if result.presets and not result.errors:
                await self._save(self._users, {**self._catalogs, device_id: result.presets})
        return result
