"""Strict HA-config-directory recovery storage.

Use a separate versioned JSON file rather than HA Store's recovery behavior
for corrupt files. Missing file is allowed only on first initialization;
invalid existing data is never silently replaced. All disk I/O runs off-loop.
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from homeassistant.core import HomeAssistant

from .const import DOMAIN

RECOVERY_FILENAME = f"{DOMAIN}.music_recovery.json"


class HARecoveryBackend:
    """Atomic replacement with file and directory fsync on Linux."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._hass = hass
        self.path = Path(hass.config.path(".storage", RECOVERY_FILENAME))

    async def async_load(self) -> dict | None:
        return await self._hass.async_add_executor_job(self._load)

    def _load(self) -> dict | None:
        try:
            with self.path.open("r", encoding="utf-8") as file:
                data = json.load(file)
        except FileNotFoundError:
            return None
        if not isinstance(data, dict):
            raise ValueError("Invalid recovery journal document")
        return data

    async def async_save(self, data: dict) -> None:
        await self._hass.async_add_executor_job(self._save, data)

    def _save(self, data: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(prefix=".music-recovery-", dir=self.path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as file:
                json.dump(data, file, ensure_ascii=True, allow_nan=False)
                file.flush()
                os.fsync(file.fileno())
            os.replace(name, self.path)
            directory = os.open(self.path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        finally:
            if os.path.exists(name):
                os.unlink(name)
