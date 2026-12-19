"""One explicitly requested light session per HA WebSocket connection."""
from __future__ import annotations

import asyncio
import logging
from contextlib import contextmanager
from time import monotonic
from uuid import uuid4

from homeassistant.auth.permissions.const import POLICY_CONTROL, POLICY_READ

from .const import DOMAIN
from . import music_radio
from .music_library import library_for
from .music_stream_policy import resolve_stream
from .music_lifecycle import MUSIC_DATA
from .music_profiles import profiles_for
from .music_sessions import AudioFeature, SourceKey
from .scene_permissions import can_access_device

SESSIONS = f"{DOMAIN}_music_connections"
_LOGGER = logging.getLogger(__name__)


class Busy(RuntimeError):
    """A session or transition is already using this connection or light."""


def owner(connection):
    user = connection.user
    if not user or not user.is_active or not user.id:
        raise PermissionError
    return user.id


def target(hass, connection, entry, device):
    owner(connection)
    if not all(can_access_device(hass, connection.user, entry, device, policy)
               for policy in (POLICY_READ, POLICY_CONTROL)):
        raise PermissionError
    coordinator = hass.data.get(DOMAIN, {}).get(entry)
    if coordinator is None or coordinator._stopping:
        raise RuntimeError("Unavailable entry")
    return coordinator


@contextmanager
def network_slot(hass, user_id):
    """Bound directory and DNS requests before they reach the decoder quota."""
    counts = hass.data.setdefault(f"{DOMAIN}_music_lookups", {})
    if counts.get(user_id, 0) >= 2 or sum(counts.values()) >= 8:
        raise Busy
    counts[user_id] = counts.get(user_id, 0) + 1
    try:
        yield
    finally:
        counts[user_id] -= 1
        if not counts[user_id]:
            del counts[user_id]


async def resolve_station(hass, user_id, msg):
    """Select a saved station or a directory hit without requiring a favorite."""
    if ("station_id" in msg) == ("radio_uuid" in msg):
        raise ValueError("Select exactly one station")
    with network_slot(hass, user_id):
        if "radio_uuid" in msg:
            station = await music_radio.lookup(msg["radio_uuid"])
            await resolve_stream(station.url)
            return station.url
        return await library_for(hass, user_id).resolve(msg["station_id"])


class Session:
    def __init__(self, hass, connection, msg):
        self.hass = hass
        self.connection = connection
        self.user_id = owner(connection)
        self.entry = msg["entry_id"]
        self.device = msg["device_id"]
        self.coordinator = target(hass, connection, self.entry, self.device)
        self.lifecycle = hass.data[MUSIC_DATA]
        self.runtime = self.lifecycle.get(self.entry)
        if self.runtime is None:
            raise RuntimeError("Unavailable runtime")
        self.adapter = self.coordinator.music_lan_adapter(self.device)
        self.id = uuid4().hex
        self.trace = uuid4().hex[:8]  # Independent of the connection capability.
        self.frame_returns = 0
        self.frame_calls = 0
        self.features = 0
        self.started_at = monotonic()
        self.original = None
        self.restored = False
        self.subscription = msg["id"]
        self.lock = asyncio.Lock()
        self.lease = self.producer = self.cleanup = self.timer = None
        self.last = None
        self.profile = msg["profile_id"]
        self.sessions = hass.data.setdefault(SESSIONS, {})
        self.key = id(connection)

    def check(self):
        if (self.cleanup is not None or owner(self.connection) != self.user_id
                or target(self.hass, self.connection, self.entry, self.device) is not self.coordinator
                or self.lifecycle.get(self.entry) is not self.runtime):
            raise PermissionError

    def active(self):
        return (self.cleanup is None and self.lease is not None
                and self.lifecycle.recovery.permits_output(self.lease)
                and self.lifecycle.get(self.entry) is self.runtime)

    def status(self):
        active = self.active()
        result = {"session": self.id, "active": active, "profile_id": self.profile,
                  "state": "starting" if self.lease is None else "stopped"}
        if active:
            result.update(mode=self.producer.source.mode, generation=self.producer.generation,
                          state="live" if self.runtime.latest(self.device) else "hold")
        if self.cleanup is not None:
            result["state"] = "stopping"
        return result

    async def source(self, msg):
        if msg["mode"] == "direct":
            if "station_id" in msg or "radio_uuid" in msg:
                raise ValueError("Unexpected station")
            return SourceKey(self.user_id, uuid4().hex, "direct")
        url = await resolve_station(self.hass, self.user_id, msg)
        self.check()
        return self.lifecycle.streams.issue(self.user_id, url)

    async def start(self, msg):
        if self.key in self.sessions or any(s.device == self.device for s in self.sessions.values()):
            raise Busy
        if not self.lifecycle.recovery.can_acquire(self.device):
            raise Busy
        self.sessions[self.key] = self
        self.connection.subscriptions[self.subscription] = self.disconnect
        try:
            async with self.lock:
                settings = (await profiles_for(self.hass, self.user_id).snapshot()).get(self.profile).settings
                self.check()
                source = await self.source(msg)
                try:
                    self.lease, self.producer = await self.lifecycle.async_start_device(
                        self.entry, self.device, self.id, self, source, settings, authorize=self.check,
                    )
                except BaseException:
                    self.lifecycle.streams.revoke(source)
                    raise
                self.check()
                _LOGGER.debug("Music %s started mode=%s effect=%s output=%s",
                              self.trace, source.mode, settings.effect, settings.output)
                self.timer = self.hass.loop.call_later(1, self.monitor)
                return self.status()
        except BaseException:
            await self.stop()
            raise

    # Recovery must still be able to read and write after a disconnect.
    async def read_dps(self):
        state = await self.adapter.read_dps()
        observed = tuple(state.get(str(i)) for i in range(20, 26))
        if self.original is None:
            self.original = observed
        else:
            self.restored = observed == self.original
        return state

    async def write_dps(self, values):
        await self.adapter.write_dps(values)

    async def check_active(self):
        self.check()
        await self.adapter.check_active()

    async def send_frame(self, frame, *, expires_at):
        self.check()
        self.frame_calls += 1
        sent = await self.adapter.send_frame(frame, expires_at=expires_at)
        if sent:
            self.frame_returns += 1
        return sent

    def monitor(self):
        try:
            self.check()
            if self.active():
                self.timer = self.hass.loop.call_later(1, self.monitor)
                return
        except Exception:
            pass
        self.disconnect()

    def disconnect(self):
        if self.cleanup is None:
            if self.timer:
                self.timer.cancel()
            if self.lease:
                self.lifecycle.ownership.begin_retire(self.lease)
            self.cleanup = self.hass.loop.create_task(self._close())

    async def stop(self):
        self.disconnect()
        return await asyncio.shield(self.cleanup)

    async def _close(self):
        async with self.lock:
            pending = True
            try:
                if self.lease:
                    await self.lifecycle.async_stop_device(self.lease)
                pending = any(r.lease.device_id == self.device for r in self.lifecycle.recovery.pending())
                return not pending
            except Exception:
                _LOGGER.warning("Music session cleanup incomplete, check recovery")
                return False
            finally:
                if self.producer:
                    _LOGGER.debug(
                        "Music %s ended duration=%.2fs direct_features=%d frame_calls=%d "
                        "dp27_nowait_returns=%d snapshot_match=%s recovery_pending=%s",
                        self.trace, monotonic() - self.started_at, self.features, self.frame_calls,
                        self.frame_returns, self.restored, pending,
                    )
                    self.lifecycle.streams.revoke(self.producer.source)
                self.connection.subscriptions.pop(self.subscription, None)
                self.sessions.pop(self.key, None)
                # A pending recovery can retain the adapter after transport failure.
                self.connection = None

    async def switch(self, msg):
        if self.lock.locked() or not self.active():
            raise Busy
        async with self.lock:
            source = await self.source(msg)
            previous = self.producer
            try:
                self.check()
                self.producer = await self.lifecycle.async_switch_source(self.lease, source)
            except BaseException:
                self.lifecycle.streams.revoke(source)
                if self.runtime.source_for(self.device) != previous.source:
                    self.disconnect()
                raise
            _LOGGER.debug("Music %s switched mode=%s", self.trace, source.mode)
            self.lifecycle.streams.revoke(previous.source)
            self.last = None
            return self.status()

    async def apply_profile(self, profile_id):
        if self.lock.locked() or not self.active():
            raise Busy
        async with self.lock:
            settings = (await profiles_for(self.hass, self.user_id).snapshot()).get(profile_id).settings

            async def apply():
                self.check()
                self.runtime.configure_effect(self.device, settings)
                self.profile = profile_id
                _LOGGER.debug("Music %s profile effect=%s output=%s", self.trace, settings.effect, settings.output)

            await self.lifecycle.controller.execute(self.lease, apply)
            return self.status()

    def publish(self, msg):
        if (not self.active() or self.producer.source.mode != "direct"
                or msg["generation"] != self.producer.generation):
            raise PermissionError
        now = monotonic()
        if self.last is not None and now - self.last < .025:
            return {"accepted": False}
        values = [msg["audio_time"], msg["rms"], msg["peak"], msg["flux"], *msg["bands"]]
        if (type(msg["sequence"]) is not int or not 0 <= msg["sequence"] < 2**53
                or any(type(v) not in (int, float) or not 0 <= v <= 1e9 for v in values)
                or msg["rms"] > 1 or msg["peak"] > 1):
            raise ValueError("Invalid feature")
        feature = AudioFeature(msg["sequence"], *values[:4], tuple(msg["bands"]), now)
        accepted = self.runtime.publish(self.producer, feature)
        if accepted:
            self.features += 1
            self.last = now
        return {"accepted": accepted}


async def close_entry(hass, entry_id):
    sessions = tuple(hass.data.get(SESSIONS, {}).values())
    await asyncio.gather(*(s.stop() for s in sessions if s.entry == entry_id))
