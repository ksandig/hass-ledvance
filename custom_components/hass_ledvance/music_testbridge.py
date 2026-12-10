"""Opt-in development-only test bridge. No public music API.

A local configuration file must authorize one user and one device.
Only a bounded synthetic Direct session is supported.
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
from time import monotonic, time
from uuid import uuid4

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.auth.permissions.const import POLICY_CONTROL
from .const import DOMAIN
from .music_lifecycle import MUSIC_DATA
from .music_effect_engine import Settings
from .music_sessions import SourceKey, AudioFeature
from .scene_permissions import can_access_device

PREFIX = "hass_ledvance/testbench"
BUSY = DOMAIN + "_testbench_busy"


def read_grant(path, user_id, now):
    """Read a local, short-lived, explicitly scoped grant; deny by default."""
    try:
        with Path(path).open("rb") as file:
            raw = file.read(4097)
        if len(raw) > 4096:
            return None
        grant = json.loads(raw)
        if set(grant) != {"user_id", "entry_id", "device_id", "expires", "allow_write"}:
            return None
        if any(not isinstance(grant[k], str) or not grant[k] for k in ("user_id", "entry_id", "device_id")):
            return None
        if grant["user_id"] != user_id or type(grant["allow_write"]) is not bool:
            return None
        if type(grant["expires"]) not in (int, float) or not now < grant["expires"] <= now + 900:
            return None
        return grant
    except (OSError, ValueError, TypeError):
        return None


async def authorized(hass, user):
    grant = await hass.async_add_executor_job(
        read_grant, hass.config.path("ledvance-testbench.json"), user.id, time()
    )
    if grant is None or not can_access_device(hass, user, grant["entry_id"], grant["device_id"], POLICY_CONTROL):
        return None
    return grant


@websocket_api.websocket_command({
    vol.Required("type"): PREFIX + "/probe",
})
@websocket_api.async_response
async def probe(hass, connection, msg):
    grant = await authorized(hass, connection.user)
    if grant is None:
        connection.send_error(msg["id"], "unauthorized", "Test grant unavailable")
        return
    lifecycle = hass.data.get(MUSIC_DATA)
    try:
        coordinator = hass.data[DOMAIN][grant["entry_id"]]
        coordinator.music_lan_adapter(grant["device_id"])
        ready = lifecycle.get(grant["entry_id"]) is not None
        pending = len(lifecycle.recovery.pending())
    except Exception:
        connection.send_error(msg["id"], "not_ready", "Music test unavailable")
        return
    connection.send_result(msg["id"], {"version": 1, "ready": ready and pending == 0,
        "pending": pending, "allow_write": grant["allow_write"]})


@websocket_api.websocket_command({
    vol.Required("type"): PREFIX + "/smoke",
    vol.Required("confirm"): True,
})
@websocket_api.async_response
async def smoke(hass, connection, msg):
    grant = await authorized(hass, connection.user)
    if grant is None or not grant["allow_write"]:
        connection.send_error(msg["id"], "unauthorized", "Write grant unavailable")
        return
    if hass.data.get(BUSY):
        connection.send_error(msg["id"], "busy", "Test already running")
        return
    hass.data[BUSY] = True
    lease = None
    lifecycle = hass.data.get(MUSIC_DATA)
    result = None
    try:
        entry, device = grant["entry_id"], grant["device_id"]
        runtime = lifecycle.get(entry)
        if runtime is None or lifecycle.recovery.pending() or runtime.counts != (0, 0, 0):
            raise RuntimeError("Not idle")
        adapter = hass.data[DOMAIN][entry].music_lan_adapter(device)
        if grant["expires"] < time() + 20:
            raise RuntimeError("Grant too short")
        original = await adapter.read_dps()
        lease, producer = await lifecycle.async_start_device(
            entry, device, uuid4().hex, adapter,
            SourceKey(connection.user.id, uuid4().hex, "direct"),
            Settings(minimum=200, maximum=300),
        )
        for i in range(120):
            if i % 20 == 0 and await authorized(hass, connection.user) != grant:
                raise RuntimeError("Grant changed")
            if not lifecycle.recovery.permits_output(lease):
                raise RuntimeError("Session stopped")
            bands = tuple(.01 if j == (i // 20) % 6 else .0001 for j in range(6))
            runtime.publish(producer, AudioFeature(i, (i+1)*.05, .2, .4, .01, bands, monotonic()))
            await asyncio.sleep(.05)
        await lifecycle.async_stop_device(lease)
        lease = None
        observed = await adapter.read_dps()
        result = {"restored": all(observed.get(str(i)) == original.get(str(i)) for i in range(20,26)),
                  "idle": runtime.counts == (0,0,0),
                  "pending": len(lifecycle.recovery.pending())}
    except Exception:
        result = None
    finally:
        try:
            if lease is not None:
                await lifecycle.async_stop_device(lease)
        finally:
            hass.data.pop(BUSY, None)
    if result is None:
        connection.send_error(msg["id"], "test_failed", "Check local recovery status")
    else:
        connection.send_result(msg["id"], result)


def register(hass):
    websocket_api.async_register_command(hass, probe)
    websocket_api.async_register_command(hass, smoke)
