"""DataUpdateCoordinator for Ledvance/Tuya devices."""
from __future__ import annotations

import asyncio
import logging
import time
import threading
from dataclasses import asdict, dataclass, field, replace

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from collections.abc import Callable
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import DeviceInfo as CloudDeviceInfo, TuyaAPI
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC
from homeassistant.helpers.entity import DeviceInfo

from .const import DOMAIN, LAN_SCAN_INTERVAL, MODE_HYBRID, MODE_LAN_ONLY, MODE_CLOUD_ONLY, CONNECTION_MODES, normalize_cloud_poll_interval
from .exceptions import CannotConnect, InvalidAuthentication, TooManyRequests
from .schema_parser import detect_device_type, get_dps_map
from .scene_effects import SceneIdentity

_LOGGER = logging.getLogger(__name__)
_CLOUD_INTERVAL = 300
_LAN_STATE_MAX_AGE = 20.0  # seconds; four nominal LAN polling intervals


@dataclass
class CoordinatorDeviceData:
    """All data needed to manage a single device."""

    device_id: str
    gateway_id: str
    name: str
    product_id: str
    device_type: str          # 'light' | 'switch' | 'unknown'
    schema: list
    dps_map: dict[str, str]   # code → dps_number_string
    dps: dict[str, object]    # dps_number_string → value
    local_key: str
    mac: str
    is_online: bool
    ip: str | None = None       # cloud-reported IP (typically WAN) — diagnostic only
    lan_ip: str | None = None   # tinytuya LAN-discovered IP — used for local control
    version: str | None = None  # Tuya protocol version (e.g. "3.3") — used by tinytuya
    fw_version: str | None = None  # firmware/base version (e.g. "40") — shown in device panel
    room_name: str = ""  # Tuya room name; empty if unassigned
    lan_reachable: bool = False
    dps_seen: dict[str, float] = field(default_factory=dict)  # runtime only


def _merge_lan_state(dev: CoordinatorDeviceData, observed: dict | None,
                     now: float) -> CoordinatorDeviceData:
    """Merge only observed values; never refresh timestamps for absent DPS."""
    if not observed:
        return replace(dev, lan_reachable=False, is_online=False, dps_seen={})
    patch = {str(k): v for k, v in observed.items() if v is not None}
    merged = {**dev.dps, **patch}
    seen = {**dev.dps_seen, **{k: now for k in patch}}
    mapping = dev.dps_map
    required: set[str] = set()
    if dev.device_type == "light":
        switch = mapping.get("switch_led") or next(
            (v for k, v in mapping.items() if k.startswith("switch")), None)
        if switch:
            required.add(str(switch))
        mode = mapping.get("work_mode")
        if mode and (not switch or merged.get(str(switch)) is True):
            required.add(str(mode))
            active = merged.get(str(mode))
            if not isinstance(active, str):
                active = ""
            codes = {
                "white": ("bright_value", "bright_value_v2", "temp_value", "temp_value_v2"),
                "colour": ("colour_data", "colour_data_v2"),
                "scene": ("scene_data", "scene_data_v2"),
            }.get(active, ())
            required.update(str(mapping[c]) for c in codes if c in mapping)
    elif dev.device_type in ("switch", "socket_strip"):
        required.update(str(v) for k, v in mapping.items()
                        if k == "switch" or k.startswith("switch_"))
    # Unknown schemas: any fresh observed DP suffices; no device-specific IDs.
    stale = {k for k in required if k not in seen or now - seen[k] > _LAN_STATE_MAX_AGE}
    if dev.device_type == "light" and switch and type(merged.get(str(switch))) is not bool:
        stale.add(str(switch))
    online = not stale and bool(patch)
    if stale:
        _LOGGER.debug("LAN state incomplete/stale for %s: DPS %s", dev.device_id, sorted(stale))
    return replace(dev, dps=merged, dps_seen=seen, lan_reachable=True, is_online=online)


# Type alias for the coordinator data dict
DevicesData = dict[str, CoordinatorDeviceData]  # keyed by device_id



def merge_inventory_metadata(
    known: DevicesData, inventory: dict[str, CloudDeviceInfo], *, mode: str,
) -> DevicesData:
    """Build a metadata-only cache snapshot without mutating live device data.

    Cloud inventory is not a LAN state observation. Keep missing devices and
    last known LAN addresses/protocol versions; never use cloud pv for LAN.
    Validate the entire incoming inventory before it can be persisted.
    """
    if mode not in CONNECTION_MODES:
        raise ValueError("Unsupported connection mode")

    merged = {
        key: replace(dev, dps={}, is_online=False, lan_reachable=False, dps_seen={})
        for key, dev in known.items()
    }
    for key, info in inventory.items():
        previous = merged.get(key)
        if key != info.dev_id or not key or not info.name or not info.gateway_id:
            raise ValueError("Invalid cloud device identity")
        if not isinstance(info.schema, list) or not info.schema or any(
            not isinstance(item, dict)
            or not isinstance(item.get("code"), str)
            or not item["code"]
            for item in info.schema
        ):
            raise ValueError("Incomplete cloud device schema")

        local_key = info.local_key or (previous.local_key if previous else "")
        if mode == MODE_LAN_ONLY and not local_key:
            raise ValueError("Local key missing for LAN-only device")
        product_id = info.product_id or (previous.product_id if previous else "")
        merged[key] = CoordinatorDeviceData(
            device_id=key,
            gateway_id=info.gateway_id,
            name=info.name,
            product_id=product_id,
            device_type=detect_device_type(info.schema, product_id),
            schema=info.schema,
            dps_map=get_dps_map(info.schema),
            dps={},
            local_key=local_key,
            mac=info.mac or (previous.mac if previous else ""),
            is_online=False,
            ip=info.ip or (previous.ip if previous else None),
            lan_ip=previous.lan_ip if previous else None,
            version=previous.version if previous else None,
            fw_version=info.fw_version or (previous.fw_version if previous else None),
            room_name=info.room_name,
        )
    return merged


def build_device_info(dev: CoordinatorDeviceData) -> DeviceInfo:
    """Build a HA DeviceInfo for a Ledvance/Tuya device.

    Populates the device panel with manufacturer, model, firmware version,
    serial number, and MAC address so they appear like first-party integrations.
    """
    connections: set[tuple[str, str]] = set()
    if dev.mac:
        connections.add((CONNECTION_NETWORK_MAC, dev.mac.lower()))
    return DeviceInfo(
        identifiers={(DOMAIN, dev.device_id)},
        name=dev.name,
        manufacturer="Ledvance / Tuya",
        model=dev.product_id or None,
        serial_number=dev.device_id,
        sw_version=dev.fw_version,
        connections=connections,
    )


class LedvanceTuyaCoordinator(DataUpdateCoordinator[DevicesData]):
    """Polls device states — LAN-first with cloud fallback — and scans for local IPs."""

    def __init__(self, hass: HomeAssistant, api: TuyaAPI, entry_id: str,
                 *, mode: str = MODE_HYBRID, cloud_poll_interval: object = None) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name="Ledvance/Tuya",
            update_interval=None,
        )
        if mode not in CONNECTION_MODES:
            raise ValueError("Unsupported connection mode")
        self.mode = mode
        self.cloud_poll_interval = normalize_cloud_poll_interval(cloud_poll_interval)
        self._cloud_effective_interval = self.cloud_poll_interval
        self._cloud_rate_limit_seen = api.rate_limit_events
        self._cloud_clean_cycles = 0
        self._stopping = False
        self._cloud_io_lock = asyncio.Lock()
        self._sync_pending_reload = False
        self._last_cloud_inventory = 0.0
        self._cloud_confirmation_tasks: set[asyncio.Task] = set()
        self._lan_scan_task: asyncio.Task | None = None
        self._scan_wakeup = asyncio.Event()
        self._cache_write_lock = asyncio.Lock()
        self.api = api
        self._lan_cache: dict[str, dict] = {}   # device_id → {ip, version}
        self._last_lan_scan: float = 0.0
        self._lan_monitor_task: asyncio.Task | None = None
        self._cloud_unavailable = False
        # Domain-wide fixed stripes survive entry reload and bound lock memory.
        self._poll_locks = hass.data.setdefault(
            f"{DOMAIN}_lan_io_locks", tuple(threading.Lock() for _ in range(256))
        )
        self._command_locks: dict[str, asyncio.Lock] = {}
        self._command_revision: dict[str, int] = {}
        self._commands_pending: set[str] = set()
        self._cloud_wakeup = asyncio.Event()
        self._startup_pending = True
        self._startup_sync_task: asyncio.Task | None = None
        self._store = Store(hass, 1, f"{DOMAIN}.{entry_id}.devices", private=True)
        self._saved_devices: DevicesData = {}
        self._saved_payload: dict | None = None
        self.scene_storage = None
        self.oem_catalog = ()
        self.scene_identity = SceneIdentity()

    async def async_load_scene_storage(self, entry_id: str) -> None:
        """Load scenes independently of device availability or cloud access."""
        from .scene_storage_ha import create_scene_storage
        from .scene_catalog import load_catalog

        self.oem_catalog = await self.hass.async_add_executor_job(load_catalog)

        storage = create_scene_storage(self.hass, entry_id)
        try:
            await storage.async_load()
        except Exception as exc:
            _LOGGER.warning("Scene storage unavailable: %s", type(exc).__name__)
            return
        self.scene_storage = storage

    def _scene_device(self, device_id: str):
        if self._stopping:
            raise HomeAssistantError("Integration is reloading")
        device = (self.data or {}).get(device_id)
        if device is None:
            raise HomeAssistantError("Device no longer available")
        return device

    async def async_apply_scene(self, device_id: str, payload: str, *, scene_id: str | None = None) -> None:
        """Apply a scene through the existing serialized command path."""
        from .scene_commands import build_scene_command

        def command():
            try:
                device = self._scene_device(device_id)
                if scene_id and scene_id.startswith("ledvance:"):
                    from .scene_catalog import builtins_for
                    if not any(s.id == scene_id and s.payload == payload for s in builtins_for(self, device)):
                        raise ValueError("OEM scene unavailable for device")
                return build_scene_command(device, payload)
            except ValueError as exc:
                raise HomeAssistantError(str(exc)) from exc

        await self.async_execute_command(device_id, command, scene_id=lambda: scene_id)

    async def async_refresh_scene_catalog(self, device_id: str):
        """Explicit refresh only; LAN-only never contacts the cloud."""
        async with self._cloud_io_lock:
            from .scene_commands import supports_scene

            device = self._scene_device(device_id)
            if self.mode == MODE_LAN_ONLY:
                raise HomeAssistantError("Cloud catalog refresh disabled in LAN-only mode")
            if not supports_scene(device):
                raise HomeAssistantError("Device does not support scene catalog")
            if self._sync_pending_reload or self.scene_storage is None:
                raise HomeAssistantError("Scene storage unavailable or reload pending")
            language = getattr(self.hass.config, "language", "en")
            data = await self.hass.async_add_executor_job(
                self.api.scene_catalog, device_id, language
            )
            if self._stopping:
                raise HomeAssistantError("Integration is reloading")
            return await self.scene_storage.async_cache_catalog(device_id, data)


    async def async_load_device_cache(self) -> None:
        """Restore metadata, never assume cached availability."""
        try:
            payload = await self._store.async_load()
            if not isinstance(payload, dict):
                return
            for key, raw in payload.get("devices", {}).items():
                try:
                    dev = CoordinatorDeviceData(**raw)
                    if dev.device_id == key:
                        self._saved_devices[key] = replace(dev, dps={}, is_online=False, lan_reachable=False, dps_seen={})
                except (TypeError, ValueError):
                    _LOGGER.warning("Ignoring invalid cached device %s", key)
            self._saved_payload = payload
            _LOGGER.info("Loaded %d cached devices", len(self._saved_devices))
        except Exception as exc:
            _LOGGER.warning("Cannot load device cache: %s", type(exc).__name__)

    async def async_prepare_lan_only(self) -> bool:
        """Ensure the metadata survives a mode change."""
        devices = self.data or {}
        if not devices or any(not dev.local_key or not dev.schema for dev in devices.values()):
            return False
        return await self._async_save_device_cache(devices)

    async def async_sync_device_inventory(self) -> dict[str, int]:
        """Explicitly fetch and stage a complete inventory for the next reload.

        The caller must reload this config entry after success. No live DPS or
        entities are changed here. Normal cache writes remain blocked until
        the reload, preventing stale snapshots from replacing the new inventory.
        """
        async with self._cloud_io_lock:
            if self._stopping or self._sync_pending_reload:
                raise HomeAssistantError("Integration is stopping or synchronization awaits reload")
            inventory = await self.hass.async_add_executor_job(self.api.device_inventory)
            async with self._cache_write_lock:
                if self._stopping:
                    raise HomeAssistantError("Integration is reloading")
                known = {**self._saved_devices, **(self.data or {})}
                snapshot = merge_inventory_metadata(known, inventory, mode=self.mode)
                if not await self._async_write_device_cache(snapshot):
                    raise HomeAssistantError("Could not save synchronized device metadata")
                self._saved_devices = snapshot
                self._sync_pending_reload = True
                return {
                    "added": len(inventory.keys() - known.keys()),
                    "refreshed": len(inventory.keys() & known.keys()),
                    "retained": len(known.keys() - inventory.keys()),
                }

    async def _async_save_device_cache(self, devices: DevicesData) -> bool:
        async with self._cache_write_lock:
            if self._sync_pending_reload:
                return False
            return await self._async_write_device_cache(devices)

    async def _async_write_device_cache(self, devices: DevicesData) -> bool:
        # Store metadata only; do not write changing DPS on every poll.
        payload = {"devices": {key: {k: v for k, v in asdict(replace(dev, dps={}, is_online=False)).items()
                                     if k not in {"lan_reachable", "dps_seen"}}
                               for key, dev in devices.items()}}
        if payload == self._saved_payload:
            return True
        try:
            await self._store.async_save(payload)
        except Exception as exc:
            _LOGGER.warning("Cannot save device cache: %s", type(exc).__name__)
            return False
        else:
            self._saved_payload = payload
            _LOGGER.debug("Saved %d cached devices", len(devices))
            return True

    # ------------------------------------------------------------------

    async def _async_update_data(self) -> DevicesData:
        """Serialize inventory refreshes with explicitly requested synchronization."""
        async with self._cloud_io_lock:
            if self._sync_pending_reload:
                return self.data if self.data is not None else {}
            return await self._async_update_data_locked()

    async def _async_update_data_locked(self) -> DevicesData:
        """Fetch device states with the cloud I/O lock already held."""
        if self._stopping:
            return self.data or self._saved_devices
        if self.mode == MODE_CLOUD_ONLY:
            return await self._async_cloud_only_update()
        if self.mode == MODE_LAN_ONLY:
            if self._startup_pending:
                self._startup_pending = False
                if not self._saved_devices:
                    raise UpdateFailed("LAN-only requires initialized device metadata; select Hybrid first")
                _LOGGER.info("LAN-only mode: automatic cloud communication disabled")
                self._startup_sync_task = self.hass.async_create_background_task(
                    self._async_startup_sync(), "ledvance_startup_sync")
                return {key: replace(dev, dps={}, is_online=False, lan_reachable=False, dps_seen={})
                        for key, dev in self._saved_devices.items()}
            return self.data or self._saved_devices
        if self._startup_pending:
            self._startup_pending = False
            if self._saved_devices:
                started = time.monotonic()
                devices = {key: replace(dev, dps={}, is_online=False)
                           for key, dev in self._saved_devices.items()}
                _LOGGER.info("Cached metadata startup: %d devices in %.3f seconds",
                             len(devices), time.monotonic() - started)
                self._startup_sync_task = self.hass.async_create_background_task(
                    self._async_startup_sync(), "ledvance_startup_sync"
                )
                return devices

        revisions = dict(self._command_revision)
        # First discovery needs LAN addresses before the initial inventory.
        # Subsequent scans are owned by the independent LAN discovery task.
        if not self._last_lan_scan and self._lan_scan_task is None:
            await self._async_scan_lan()

        try:
            devices_data = await self.hass.async_add_executor_job(
                self._fetch_all_devices
            )
        except (CannotConnect, TooManyRequests, InvalidAuthentication) as exc:
            known = self.data or self._saved_devices
            if not known:
                raise UpdateFailed(f"Cloud unavailable and no cached devices: {exc}") from exc
            if not self._cloud_unavailable:
                _LOGGER.warning("Cloud unavailable; using cached devices and LAN: %s", exc)
            self._cloud_unavailable = True
            devices_data = {key: replace(dev, is_online=False)
                            for key, dev in known.items()}
        else:
            if self._cloud_unavailable:
                _LOGGER.info("Cloud connection restored")
            self._cloud_unavailable = False
            # A partial cloud response must not erase known devices.
            known = {**self._saved_devices, **(self.data or {})}
            missing = {key: dev for key, dev in known.items() if key not in devices_data}
            if missing:
                devices_data.update(missing)
            self._saved_devices = dict(devices_data)
            await self._async_save_device_cache(devices_data)

        # A refresh started before/during a command must not publish stale DPS.
        for key, current in (self.data or {}).items():
            if (current.lan_ip and current.local_key and current.version
                or key in self._commands_pending
                or revisions.get(key, 0) != self._command_revision.get(key, 0)):
                if key in devices_data:
                    devices_data[key] = replace(devices_data[key], dps=current.dps,
                                                is_online=current.is_online,
                                                lan_reachable=current.lan_reachable,
                                                dps_seen=current.dps_seen)
                else:
                    devices_data[key] = current
        self._start_lan_monitor()
        self._start_lan_scan()
        if self._startup_sync_task is None or self._startup_sync_task.done():
            self._startup_sync_task = self.hass.async_create_background_task(
                self._async_startup_sync(initial_delay=_CLOUD_INTERVAL), "ledvance_cloud_sync"
            )
        for key, dev in devices_data.items():
            if key not in self._commands_pending and revisions.get(key, 0) == self._command_revision.get(key, 0) and not (dev.lan_ip and dev.local_key and dev.version):
                self.scene_identity.observe(key, dev)
        return devices_data

    async def _async_cloud_only_update(self) -> DevicesData:
        """Cloud state is authoritative; never schedule LAN work."""
        if self._startup_pending:
            self._startup_pending = False
            _LOGGER.info("Cloud-only mode: LAN communication disabled; status interval %ds", self.cloud_poll_interval)
            if self._saved_devices:
                self._startup_sync_task = self.hass.async_create_background_task(
                    self._async_startup_sync(), "ledvance_cloud_startup")
                return {key: replace(dev, dps={}, is_online=False,
                                     lan_reachable=False, dps_seen={})
                        for key, dev in self._saved_devices.items()}
        known = dict(self.data or self._saved_devices)
        revisions = dict(self._command_revision)
        pending = set(self._commands_pending)
        inventory = (not self._last_cloud_inventory or
                     time.monotonic() - self._last_cloud_inventory >= _CLOUD_INTERVAL)
        try:
            if self._stopping:
                return known
            if inventory:
                devices = await self.hass.async_add_executor_job(self._fetch_all_devices)
            else:
                devices = await self.hass.async_add_executor_job(self._fetch_cloud_states, known)
        except Exception as exc:
            if not known:
                raise UpdateFailed("Cloud unavailable and no cached devices") from exc
            if not self._cloud_unavailable:
                _LOGGER.warning("Cloud-only: cloud unavailable (%s)", type(exc).__name__)
            self._cloud_unavailable = True
            devices = {key: replace(dev, is_online=False, dps={}, lan_reachable=False,
                                    dps_seen={}) for key, dev in known.items()}
        else:
            if inventory and devices:
                self._last_cloud_inventory = time.monotonic()
            if self._cloud_unavailable:
                _LOGGER.info("Cloud-only: cloud connection restored")
            self._cloud_unavailable = False
            for key, dev in known.items():
                if key not in devices:
                    devices[key] = replace(dev, is_online=False, dps={},
                                           lan_reachable=False, dps_seen={})
            if inventory:
                self._saved_devices = dict(devices)
                await self._async_save_device_cache(devices)
        # Do not publish a state observation crossing a command transaction.
        for key, current in (self.data or {}).items():
            if key in pending or key in self._commands_pending or revisions.get(key, 0) != self._command_revision.get(key, 0):
                if key in devices:
                    devices[key] = replace(devices[key], dps=current.dps,
                                           is_online=current.is_online)
                else:
                    devices[key] = current
        if self._startup_sync_task is None or self._startup_sync_task.done():
            self._startup_sync_task = self.hass.async_create_background_task(
                self._async_startup_sync(initial_delay=self.cloud_poll_interval), "ledvance_cloud_sync")
        for key, dev in devices.items():
            if key not in pending and key not in self._commands_pending and revisions.get(key, 0) == self._command_revision.get(key, 0):
                self.scene_identity.observe(key, dev)
        return devices

    def _fetch_cloud_states(self, known: DevicesData) -> DevicesData:
        """Read cloud device detail, including online flag, without LAN I/O."""
        if self.mode != MODE_CLOUD_ONLY:
            raise RuntimeError("Cloud-only state fetch called in another mode")
        if self.api.sid is None:
            self.api.login()
        result = {}
        for key, dev in known.items():
            try:
                info = self.api._device_info(key)
            except (CannotConnect, TooManyRequests, InvalidAuthentication):
                raise
            except Exception as exc:
                _LOGGER.warning("Cloud-only device state unavailable: %s", type(exc).__name__)
                result[key] = replace(dev, is_online=False, dps={}, lan_reachable=False, dps_seen={})
            else:
                result[key] = replace(dev, is_online=bool(info.is_online and info.dps),
                                      dps=info.dps if info.is_online else {},
                                      lan_reachable=False, dps_seen={})
        return result

    def _start_lan_monitor(self) -> None:
        if self.mode != MODE_CLOUD_ONLY and not self._stopping and (self._lan_monitor_task is None or self._lan_monitor_task.done()):
            self._lan_monitor_task = self.hass.async_create_background_task(
                self._lan_monitor_loop(), "ledvance_lan_monitor"
            )

    async def _async_startup_sync(self, initial_delay: float = 5) -> None:
        """Independent cloud clock; LAN updates cannot postpone it."""
        while self.data is None and not self._stopping:
            await asyncio.sleep(0.05)
        if self._stopping:
            return
        self._start_lan_monitor()
        self._start_lan_scan()
        if self.mode == MODE_LAN_ONLY:
            return
        delay = initial_delay
        while not self._stopping:
            try:
                await asyncio.wait_for(self._cloud_wakeup.wait(), timeout=delay)
            except asyncio.TimeoutError:
                pass
            self._cloud_wakeup.clear()
            if self._stopping:
                break
            if (self.mode == MODE_CLOUD_ONLY and
                    self.api.rate_limit_events != self._cloud_rate_limit_seen):
                delay = self._cloud_poll_delay()
                continue
            started = time.monotonic()
            _LOGGER.debug("Independent cloud refresh starting")
            await self.async_refresh()
            _LOGGER.debug("Independent cloud refresh finished in %.3f seconds",
                          time.monotonic() - started)
            if self.mode == MODE_CLOUD_ONLY:
                interval = self._cloud_poll_delay()
                # Never immediately restart after a slow API cycle.
                delay = max(0.1, interval - (time.monotonic() - started))
                if interval > self.cloud_poll_interval:
                    delay = interval  # backoff starts after the cycle completes
            else:
                delay = max(0, _CLOUD_INTERVAL - (time.monotonic() - started))

    def _cloud_poll_delay(self) -> int:
        """Back off on any rate-limit event, including successful API retries."""
        count = self.api.rate_limit_events
        if count != self._cloud_rate_limit_seen:
            self._cloud_rate_limit_seen = count
            self._cloud_clean_cycles = 0
            self._cloud_effective_interval = min(
                300, max(30, self._cloud_effective_interval * 2))
            _LOGGER.warning("Cloud polling rate-limit backoff: %ds",
                            self._cloud_effective_interval)
        elif self._cloud_effective_interval > self.cloud_poll_interval:
            if not self._cloud_unavailable and self.last_update_success:
                self._cloud_clean_cycles += 1
                if self._cloud_clean_cycles >= 3:
                    self._cloud_clean_cycles = 0
                    self._cloud_effective_interval = max(
                        self.cloud_poll_interval, self._cloud_effective_interval // 2)
                    _LOGGER.info("Cloud polling recovery: %ds",
                                 self._cloud_effective_interval)
            else:
                self._cloud_clean_cycles = 0
        return self._cloud_effective_interval

    def _start_lan_scan(self) -> None:
        if self.mode != MODE_CLOUD_ONLY and not self._stopping and (self._lan_scan_task is None or self._lan_scan_task.done()):
            self._lan_scan_task = self.hass.async_create_background_task(
                self._lan_scan_loop(), "ledvance_lan_discovery")

    async def _async_scan_lan(self) -> None:
        if self.mode == MODE_CLOUD_ONLY:
            return
        try:
            scan = await self.hass.async_add_executor_job(self._scan_lan)
            self._lan_cache.update(scan)
            _LOGGER.debug("Independent LAN scan found %d devices", len(scan))
        except Exception as exc:
            _LOGGER.warning("LAN scan failed (non-fatal): %s", type(exc).__name__)
        finally:
            self._last_lan_scan = time.monotonic()

    async def _lan_scan_loop(self) -> None:
        while not self._stopping:
            delay = max(0, LAN_SCAN_INTERVAL - (time.monotonic() - self._last_lan_scan)) if self._last_lan_scan else 0
            try:
                await asyncio.wait_for(self._scan_wakeup.wait(), timeout=delay)
            except asyncio.TimeoutError:
                pass
            if self._stopping:
                break
            self._scan_wakeup.clear()
            await self._async_scan_lan()

    async def _async_poll_cached_devices(self, known: DevicesData) -> DevicesData:
        """Poll known devices locally without requiring cloud metadata."""
        result: DevicesData = {}
        for dev_id, dev in list(known.items()):
            lan = self._lan_cache.get(dev_id, {})
            ip = lan.get("ip") or dev.lan_ip
            version = lan.get("version") or dev.version
            dps = await self.hass.async_add_executor_job(
                self._poll_dps_local, dev_id, ip, dev.local_key, version, dev.schema
            )
            current = (self.data or {}).get(dev_id, dev)
            result[dev_id] = _merge_lan_state(
                replace(current, lan_ip=ip, version=version), dps, time.monotonic())
            _LOGGER.debug("Offline LAN poll for %s: %s", dev_id, dps is not None)
        return result

    def _device_io_lock(self, device_id: str) -> threading.Lock:
        """Shared worker-thread lock for all LAN reads and writes."""
        return self._poll_locks[hash(device_id) % len(self._poll_locks)]

    def music_lan_adapter(self, device_id: str):
        """Resolve a supported local light using the existing LAN I/O lock.

        Internal only; callers still require lifecycle ownership and recovery.
        No cloud lookup, connection attempt or automatic music activation.
        """
        from .music_lan import MusicLANAdapter, tiny_tuya_factory

        device = (self.data or {}).get(device_id)
        if self._stopping or self._sync_pending_reload or self.mode == MODE_CLOUD_ONLY:
            raise HomeAssistantError("Local music unavailable in current integration state")
        if device is None or device.device_id != device_id or device.device_type != "light":
            raise HomeAssistantError("Unknown or unsupported music device")
        mapping = {
            "switch_led": "20", "work_mode": "21", "bright_value": "22",
            "temp_value": "23", "colour_data": "24", "scene_data": "25",
            "music_data": "27",
        }
        if any(str(device.dps_map.get(code)) != dp for code, dp in mapping.items()):
            raise HomeAssistantError("Unsupported music DPS mapping")
        modes = [item.get("property", {}).get("range", [])
                 for item in device.schema if item.get("code") == "work_mode"
                 and isinstance(item.get("property"), dict)]
        if not any(isinstance(values, list) and "music" in values for values in modes):
            raise HomeAssistantError("Music mode not declared")
        if not (device.lan_ip and device.local_key and device.version):
            raise HomeAssistantError("Local music connection metadata unavailable")
        connection = (device.lan_ip, device.local_key, device.version)

        def validate():
            current = (self.data or {}).get(device_id)
            if (self._stopping or self._sync_pending_reload or self.mode == MODE_CLOUD_ONLY
                    or current is None or current.device_id != device_id
                    or (current.lan_ip, current.local_key, current.version) != connection):
                raise OSError("Music LAN metadata changed; recovery requires reconciliation")

        return MusicLANAdapter(
            self.hass,
            tiny_tuya_factory(device_id, device.lan_ip, device.local_key, device.version),
            self._device_io_lock(device_id), validate=validate, monitor_mode=True,
        )

    async def async_execute_command(
        self, device_id: str, command: dict | Callable[[], dict],
        *, scene_id: Callable[[], str | None] | None = None
    ) -> None:
        """Coordinate explicit commands with the domain-wide music controller."""
        from .music_lifecycle import MUSIC_DATA

        lifecycle = self.hass.data.get(MUSIC_DATA)

        if lifecycle is None or not lifecycle.recovery_enabled:
            await self._async_execute_command(device_id, command, scene_id=scene_id)
            return

        def build():
            if self._stopping:
                raise HomeAssistantError("Integration is reloading")
            return command() if callable(command) else command

        async def operation(values):
            return await self._async_execute_command(device_id, values, scene_id=scene_id)

        await lifecycle.async_override_command(device_id, build, operation)

    async def _async_execute_command(
        self, device_id: str, command: dict | Callable[[], dict],
        *, scene_id: Callable[[], str | None] | None = None
    ) -> str | None:
        """Serialize commands and reject stale poll results."""
        from .local_control import async_send_command

        lock = self._command_locks.setdefault(device_id, asyncio.Lock())
        async with lock:
            if self._stopping:
                raise HomeAssistantError("Integration is reloading")
            dps = command() if callable(command) else command
            if not dps:
                return
            device = (self.data or {}).get(device_id)
            if device is None:
                raise HomeAssistantError("Device no longer available")
            selected_id = scene_id() if scene_id else None
            def record_success(success):
                mode = dps.get(str(device.dps_map.get("work_mode")))
                payload = dps.get(str(device.dps_map.get("scene_data")))
                # Any accepted command supersedes an unconfirmed scene selection.
                self.scene_identity.pending.pop(device_id, None)
                if mode is not None or payload is not None:
                    self.scene_identity.accepted(device_id, selected_id, payload, lan=success == "lan")
            self._commands_pending.add(device_id)
            self._command_revision[device_id] = self._command_revision.get(device_id, 0) + 1
            try:
                # Keep the command transaction alive if its caller is cancelled.
                async def send():
                    if self.mode == MODE_CLOUD_ONLY:
                        async with self._cloud_io_lock:
                            return await async_send_command(
                                self.hass, self.api, device, dps, self._device_io_lock(device_id),
                                allow_lan=False)
                    return await async_send_command(
                        self.hass, self.api, device, dps, self._device_io_lock(device_id),
                        allow_cloud=self.mode != MODE_LAN_ONLY,
                        cloud_io_lock=self._cloud_io_lock)
                task = asyncio.create_task(send())
                try:
                    success = await asyncio.shield(task)
                except asyncio.CancelledError:
                    success = await task
                    if success:
                        record_success(success)
                        if self.mode != MODE_CLOUD_ONLY:
                            self.async_optimistic_update(device_id, dps, confirmed_lan=success == "lan")
                        if success == "cloud":
                            if self.mode == MODE_CLOUD_ONLY:
                                self._schedule_cloud_confirmation(device_id, dps, self._command_revision[device_id] + 1)
                            else:
                                self._cloud_wakeup.set()
                    raise
                if not success:
                    raise HomeAssistantError(f"Command failed for {device.name}")
                record_success(success)
                if self.mode != MODE_CLOUD_ONLY:
                    self.async_optimistic_update(device_id, dps, confirmed_lan=success == "lan")
            finally:
                self._command_revision[device_id] += 1
                self._commands_pending.discard(device_id)
            if success == "cloud":
                if self.mode == MODE_CLOUD_ONLY:
                    self._schedule_cloud_confirmation(device_id, dps, self._command_revision[device_id])
                else:
                    self._cloud_wakeup.set()
            return success

    def _schedule_cloud_confirmation(self, device_id: str, dps: dict, revision: int) -> None:
        if self._stopping or self.mode != MODE_CLOUD_ONLY:
            return
        task = self.hass.async_create_background_task(
            self._async_confirm_cloud_command(device_id, dict(dps), revision),
            "ledvance_cloud_confirmation")
        self._cloud_confirmation_tasks.add(task)
        task.add_done_callback(self._cloud_confirmation_tasks.discard)

    async def _async_confirm_cloud_command(self, device_id: str, dps: dict, revision: int) -> None:
        """Confirm a cloud write from observed DPS, without replay or optimistic state."""
        from .local_control import _missing

        target = {str(k): v for k, v in dps.items()}
        started = time.monotonic()
        def current_command(stage: str) -> bool:
            if self._stopping or self.mode != MODE_CLOUD_ONLY:
                reason = "integration stopping or mode changed"
            elif (device_id in self._commands_pending
                  or self._command_revision.get(device_id, 0) != revision):
                reason = "superseded by newer command revision"
            else:
                return True
            _LOGGER.debug(
                "Cloud confirmation discarded for %s: revision %d, stage %s, reason %s",
                device_id, revision, stage, reason)
            return False

        for attempt, deadline in enumerate((0.5, 1.5, 3.0), 1):
            await asyncio.sleep(max(0, deadline - (time.monotonic() - started)))
            if not current_command("before lock"):
                return
            async with self._cloud_io_lock:
                if not current_command("after lock"):
                    return
                device = (self.data or {}).get(device_id)
                if device is None:
                    _LOGGER.debug("Cloud confirmation discarded for %s: revision %d, device missing", device_id, revision)
                    return
                try:
                    states = await self.hass.async_add_executor_job(
                        self._fetch_cloud_states, {device_id: device})
                except Exception as exc:
                    _LOGGER.debug("Cloud confirmation unavailable for %s: %s", device_id, type(exc).__name__)
                    return  # regular polling handles recovery/rate limits
                if not current_command("after readback"):
                    return
                observed = states.get(device_id)
                if observed is None or not observed.is_online:
                    _LOGGER.debug("Cloud confirmation device unavailable for %s", device_id)
                    return
                hex_dps = {str(device.dps_map[c]) for c in
                           ("colour_data", "colour_data_v2", "scene_data", "scene_data_v2")
                           if c in device.dps_map}
                missing = _missing(target, observed.dps, hex_dps)
                _LOGGER.debug("Cloud confirmation readback for %s: attempt %d, target DPS %s, mismatched DPS %s",
                              device_id, attempt, sorted(target), missing)
                if not missing:
                    latest = (self.data or {}).get(device_id)
                    if latest is None:
                        _LOGGER.debug("Cloud confirmation discarded for %s: revision %d, device missing after readback", device_id, revision)
                        return
                    # Invalidate any periodic snapshot that predates this observation.
                    self._command_revision[device_id] = revision + 1
                    updated = replace(latest, dps=observed.dps, is_online=True,
                                      lan_reachable=False, dps_seen={})
                    self.scene_identity.observe(device_id, updated)
                    self.async_set_updated_data({**self.data, device_id: updated})
                    _LOGGER.debug("Cloud confirmation verified for %s: attempt %d in %.3f seconds",
                                  device_id, attempt, time.monotonic() - started)
                    return
        _LOGGER.debug("Cloud confirmation pending for %s; regular polling continues", device_id)

    def async_optimistic_update(self, device_id: str, dps_patch: dict, *, confirmed_lan: bool = False) -> None:
        """Immediately apply a DPS patch to the cached data without a network round-trip.

        Call this right after sending a command so the UI reflects the intended
        state instantly, avoiding the flicker that would otherwise occur while
        waiting for the next coordinator poll to return the new device state.
        The next real poll will confirm (or correct) the value.
        """
        if self.data is None or device_id not in self.data:
            return
        dev = self.data[device_id]
        patched = (_merge_lan_state(dev, dps_patch, time.monotonic()) if confirmed_lan
                   else replace(dev, dps={**dev.dps, **dps_patch},
                                dps_seen={k: v for k, v in dev.dps_seen.items() if k not in dps_patch}))
        self.async_set_updated_data({**self.data, device_id: patched})

    def _fetch_all_devices(self) -> DevicesData:
        """Synchronous: fetch all devices from all groups."""
        # Re-login if needed (API auto-re-logins on session expiry,
        # but explicit login on first run or after auth error)
        if self.mode == MODE_LAN_ONLY:
            raise RuntimeError("Cloud fetch forbidden in LAN-only mode")
        if self.api.sid is None:
            self.api.login()

        result: DevicesData = {}
        try:
            groups = self.api.groups()
        except InvalidAuthentication:
            raise
        except Exception as exc:
            raise CannotConnect(f"Failed to fetch groups: {exc}") from exc

        for group in groups:
            group_id = str(group.get("groupId") or group.get("locationId") or "")
            if not group_id:
                continue
            try:
                devices: list[CloudDeviceInfo] = self.api.devices(group_id)
            except (CannotConnect, InvalidAuthentication):
                raise
            except Exception as exc:  # noqa: BLE001
                _LOGGER.warning("Failed to fetch devices for group %s: %s", group_id, exc)
                continue

            for dev_info in devices:
                # Get fresh DPS — try LAN first, fall back to cloud
                previous = (self.data or {}).get(dev_info.dev_id) or self._saved_devices.get(dev_info.dev_id)
                lan = self._lan_cache.get(dev_info.dev_id, {})
                if previous:
                    lan = {"ip": lan.get("ip") or previous.lan_ip,
                           "version": lan.get("version") or previous.version}
                # Known LAN devices are owned by the independent LAN monitor.
                # Cloud metadata must not overwrite their live state.
                if self.mode == MODE_CLOUD_ONLY:
                    dps = dev_info.dps if dev_info.is_online else {}
                    lan_reachable = False
                elif previous and previous.lan_ip and previous.local_key and previous.version:
                    dps = previous.dps
                    lan_reachable = previous.is_online
                else:
                    dps = self._poll_dps_local(
                        dev_info.dev_id, lan.get("ip"), dev_info.local_key,
                        lan.get("version"), dev_info.schema,
                    )
                    lan_reachable = dps is not None
                    if dps is None:
                        try:
                            dps = self.api.get_dps(dev_info.dev_id)
                        except InvalidAuthentication:
                            raise
                        except Exception:
                            dps = dev_info.dps

                device_type = detect_device_type(dev_info.schema, dev_info.product_id)
                dps_map = get_dps_map(dev_info.schema)

                # If the device responded on LAN it's definitely online;
                # fall back to cloud's is_online only when LAN isn't available.
                lan_ip = lan.get("ip")
                is_online = (bool(dev_info.is_online and dps) if self.mode == MODE_CLOUD_ONLY
                             else lan_reachable or dev_info.is_online)

                result[dev_info.dev_id] = CoordinatorDeviceData(
                    device_id=dev_info.dev_id,
                    gateway_id=dev_info.gateway_id,
                    name=dev_info.name,
                    product_id=dev_info.product_id,
                    device_type=device_type,
                    schema=dev_info.schema,
                    dps_map=dps_map,
                    dps=dps,
                    local_key=dev_info.local_key,
                    mac=dev_info.mac,
                    is_online=is_online,
                    ip=dev_info.ip,
                    lan_ip=lan_ip,
                    version=lan.get("version"),  # LAN scan only — cloud pv is unrelated
                    fw_version=dev_info.fw_version,
                    room_name=dev_info.room_name,
                )
                if self.mode != MODE_CLOUD_ONLY and previous and previous.lan_ip and previous.local_key and previous.version:
                    result[dev_info.dev_id] = replace(result[dev_info.dev_id],
                        is_online=previous.is_online, lan_reachable=previous.lan_reachable,
                        dps_seen=previous.dps_seen)
                elif lan_reachable:
                    result[dev_info.dev_id] = _merge_lan_state(
                        replace(result[dev_info.dev_id], dps={}), dps, time.monotonic())

        _LOGGER.debug("Fetched %d devices from cloud", len(result))
        return result

    @staticmethod
    def _local_dps_requests(schema: list) -> tuple[list[int], list[int]]:
        """Derive readable and actively refreshed DPS from the device schema."""
        readable: set[int] = set()
        refresh: set[int] = set()
        for item in schema or []:
            if not isinstance(item, dict):
                continue
            mode = str(item.get("mode") or "").lower()
            if mode not in ("", "ro", "rw"):
                continue
            raw_id = item.get("id")
            if isinstance(raw_id, bool) or not str(raw_id).isdigit():
                continue
            dp = int(raw_id)
            if not 1 <= dp <= 255:
                continue
            readable.add(dp)
            code = str(item.get("code") or "")
            if code in {
                "switch_led", "work_mode", "bright_value", "bright_value_v2",
                "temp_value", "temp_value_v2", "colour_data", "colour_data_v2",
                "scene_data", "scene_data_v2", "switch",
            } or code.startswith("switch_"):
                refresh.add(dp)
        return sorted(readable), sorted(refresh)

    def _poll_dps_local(self, device_id: str, ip: str | None,
                        local_key: str, version: str | None, schema: list) -> dict | None:
        """Serialize status reads, including reads from the cloud refresh worker."""
        if self.mode == MODE_CLOUD_ONLY:
            return None
        with self._device_io_lock(device_id):
            return self._poll_dps_local_impl(device_id, ip, local_key, version, schema)

    @staticmethod
    def _poll_dps_local_impl(
        device_id: str,
        ip: str | None,
        local_key: str,
        version: str | None,
        schema: list,
    ) -> dict | None:
        """Try to read DPS state from a device over LAN via tinytuya.

        Returns a normalised {dps_number_str: value} dict on success,
        or None if the device cannot be reached or tinytuya is unavailable.
        """
        if not (ip and local_key and version):
            return None
        try:
            import tinytuya  # noqa: PLC0415
        except ImportError:
            return None
        try:
            d = tinytuya.OutletDevice(
                dev_id=device_id,
                address=ip,
                local_key=local_key,
                version=float(version),
            )
            d.set_socketTimeout(2)
            d.set_socketRetryLimit(1)
            d.set_socketRetryDelay(0)
            readable, refresh = LedvanceTuyaCoordinator._local_dps_requests(schema)
            if readable:
                d.add_dps_to_request(readable)
            combined_dps = {}
            _LOGGER.debug("LAN DPS request for %s: readable=%s refresh=%s",
                          device_id, readable, refresh)

            updated = None
            if refresh:
                try:
                    updated = d.updatedps(refresh)
                except Exception as exc:
                    _LOGGER.debug("LAN updatedps failed for %s: %s", device_id, exc)
            _LOGGER.debug("RAW LAN UPDATEDPS: %r", updated)

            if isinstance(updated, dict) and str(updated.get("Err")) in {"901", "905"}:
                return None

            status = None
            try:
                status = d.status()
            except Exception as exc:
                _LOGGER.debug("LAN status failed for %s: %s", device_id, exc)
            _LOGGER.debug("RAW LAN STATUS: %r", status)

            for response in (updated, status):
                if isinstance(response, dict) and "Error" not in response and str(response.get("Err", 0)) == "0":
                    raw = response.get("dps")
                    if isinstance(raw, dict):
                        combined_dps.update(
                            {str(k): v for k, v in raw.items()}
                        )

            _LOGGER.debug("COMBINED LAN DPS: %r", combined_dps)
            if combined_dps:
                return combined_dps
        except Exception as exc:  # noqa: BLE001
            _LOGGER.debug("Local DPS poll failed for %s (%s): %s", device_id, ip, exc)
        return None

    async def _lan_monitor_loop(self) -> None:
        """Background task: LAN-poll devices one at a time, staggered across a 5-second window.

        Each device is polled roughly every 5 seconds. With N devices the gap
        between polls is 5/N seconds, so only one device is being queried at
        any given moment and the network is never flooded.
        """
        first_poll = True
        try:
            while True:
                if not self.data:
                    await asyncio.sleep(0.05)
                    continue

                device_ids = list(self.data.keys())
                n = len(device_ids)
                gap = 5.0 / n if n > 0 else 5.0

                for dev_id in device_ids:
                    if self.data is None:
                        break
                    dev = self.data.get(dev_id)
                    if dev is None:
                        await asyncio.sleep(gap)
                        continue

                    lan = self._lan_cache.get(dev_id, {})
                    ip = lan.get("ip") or dev.lan_ip
                    version = lan.get("version") or dev.version

                    if ip and dev.local_key and version:
                        if first_poll:
                            _LOGGER.debug("LAN monitor first poll starting")
                            first_poll = False
                        revision = self._command_revision.get(dev_id, 0)
                        pending = dev_id in self._commands_pending
                        dps = await self.hass.async_add_executor_job(
                            self._poll_dps_local, dev_id, ip, dev.local_key, version, dev.schema
                        )
                        # Only accept a poll from the current command revision.
                        current = self.data.get(dev_id) if self.data else None
                        if (not pending and dev_id not in self._commands_pending
                            and revision == self._command_revision.get(dev_id, 0)
                            and current is not None):
                            updated = _merge_lan_state(
                                replace(current, lan_ip=ip, version=version) if dps else current,
                                dps, time.monotonic(),
                            )
                            # Only fresh complete observations can confirm identity.
                            before = self.scene_identity.confirmed.get(dev_id)
                            required = {str(current.dps_map.get(code)) for code in ("switch_led", "work_mode", "scene_data")}
                            if dps and required.issubset(dps):
                                self.scene_identity.observe(dev_id, updated)
                            identity_changed = before != self.scene_identity.confirmed.get(dev_id)
                            # Keep timestamps even when the visible state is unchanged.
                            metadata_changed = (updated.lan_ip, updated.version) != (current.lan_ip, current.version)
                            if identity_changed or replace(updated, dps_seen=current.dps_seen) != current:
                                self.async_set_updated_data({**self.data, dev_id: updated})
                            else:
                                self.data = {**self.data, dev_id: updated}
                            if metadata_changed and dps and self.mode == MODE_LAN_ONLY:
                                await self._async_save_device_cache(self.data)

                    await asyncio.sleep(gap)
        except asyncio.CancelledError:
            pass

    async def async_shutdown(self) -> None:
        """Drain in-flight cloud work before a mode switch; stop periodic tasks."""
        self._stopping = True
        self._cloud_wakeup.set()
        self._scan_wakeup.set()
        for task in (self._startup_sync_task, self._lan_scan_task):
            if task and not task.done():
                await task
        if self._lan_monitor_task and not self._lan_monitor_task.done():
            self._lan_monitor_task.cancel()
            try:
                await self._lan_monitor_task
            except asyncio.CancelledError:
                pass
        for lock in list(self._command_locks.values()):
            async with lock:
                pass
        if self._cloud_confirmation_tasks:
            await asyncio.gather(*tuple(self._cloud_confirmation_tasks), return_exceptions=True)
        # Drain explicit inventory and catalog operations before closing storage.
        async with self._cloud_io_lock:
            if self.scene_storage is not None:
                await self.scene_storage.async_close()

    def _scan_lan(self) -> dict[str, dict]:
        """Synchronous: scan LAN for Tuya devices. Returns {device_id: {ip, version}}."""
        if self.mode == MODE_CLOUD_ONLY:
            return {}
        try:
            import tinytuya  # noqa: PLC0415
        except ImportError:
            _LOGGER.debug("tinytuya not available — skipping LAN scan")
            return {}

        found: dict[str, dict] = {}
        try:
            # poll=True (default) actively sends a discovery broadcast so devices
            # respond — required for v3.x firmware.  poll=False only listens for
            # spontaneous device advertisements, which most devices don't send.
            # Matches exactly what the _dev/print-local-keys.py script does.
            scan_result = tinytuya.deviceScan(maxretry=5, verbose=False)
            # tinytuya's outer keys are arbitrary (often IPs); the device ID is
            # the gwId field inside each entry — same as what the cloud returns.
            for dev in scan_result.values():
                gw_id = dev.get("gwId")
                ip = dev.get("ip")
                if gw_id and ip:
                    found[gw_id] = {
                        "ip": ip,
                        "version": dev.get("ver") or dev.get("version"),
                    }
        except Exception as exc:  # noqa: BLE001
            _LOGGER.debug("tinytuya scan error: %s", exc)
        _LOGGER.debug("LAN scan result: %d device(s) found: %s", len(found), list(found.keys()))
        return found
