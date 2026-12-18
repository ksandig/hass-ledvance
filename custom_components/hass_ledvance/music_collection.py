"""Shared revision checks and atomic storage for user-owned music collections."""
from __future__ import annotations

import asyncio
import json
from hashlib import sha256
from typing import Generic, TypeVar

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import DOMAIN

Snapshot = TypeVar("Snapshot")
_MAX_BYTES = 1024 * 1024


class RevisionConflict(RuntimeError):
    """Reload before editing this library again."""


def _unique(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return data


class MusicCollection(Generic[Snapshot]):
    """Subclasses supply the immutable snapshot type, decoder and item field."""

    snapshot_type: type[Snapshot]
    item_field: str
    max_items: int

    @staticmethod
    def decode(data: dict) -> tuple:
        raise NotImplementedError

    def __init__(self, store: Store) -> None:
        self._store = store
        self._lock = asyncio.Lock()

    async def _read(self) -> Snapshot:
        data = await self._store.async_load()
        if data is None:
            return self.snapshot_type()
        if (not isinstance(data, dict) or type(data.get("revision")) is not int
                or data["revision"] < 0):
            raise ValueError("Invalid stored revision")
        payload = {k: v for k, v in data.items() if k != "revision"}
        return self.snapshot_type(data["revision"], self.decode(payload))

    async def snapshot(self) -> Snapshot:
        async with self._lock:
            return await self._read()

    async def _commit(self, revision: int, change) -> Snapshot:
        async with self._lock:
            old = await self._read()
            if type(revision) is not int or old.revision != revision:
                raise RevisionConflict("Music collection changed")
            original = getattr(old, self.item_field)
            items = {item.id: item for item in original}
            change(items)
            if len(items) > self.max_items:
                raise ValueError("Music collection full")
            if tuple(items.values()) == original:
                return old
            new = self.snapshot_type(revision + 1, tuple(items.values()))

            async def save():
                await self._store.async_save({**new.data(), "revision": new.revision})
                if await self._read() != new:
                    raise OSError("Music collection write failed")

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

    async def import_json(self, revision: int, payload: str, *, replace: bool = False) -> Snapshot:
        if (type(replace) is not bool or not isinstance(payload, str) or len(payload) > _MAX_BYTES
                or len(payload.encode("utf-8")) > _MAX_BYTES):
            raise ValueError("Invalid import")
        try:
            records = self.decode(json.loads(payload, object_pairs_hook=_unique))
        except RecursionError:
            raise ValueError("Import nested too deeply") from None

        def change(items):
            if replace:
                items.clear()
            for item in records:
                if item.id in items and items[item.id] != item:
                    raise ValueError("Music import conflict")
                items[item.id] = item

        return await self._commit(revision, change)


def collection_for(hass: HomeAssistant, user_id: str, *, namespace: str, cache: str, factory):
    """Use only the authenticated owner and integration-defined storage names."""
    if not isinstance(user_id, str) or not user_id.strip() or len(user_id) > 256:
        raise ValueError("Invalid owner")
    key = f"{DOMAIN}.{namespace}.{sha256(user_id.encode()).hexdigest()}"
    libraries = hass.data.setdefault(cache, {})
    if key not in libraries:
        libraries[key] = factory(Store(hass, 1, key, private=True, atomic_writes=True))
    return libraries[key]
