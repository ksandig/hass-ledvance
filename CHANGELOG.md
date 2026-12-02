# Changelog

## 0.4.2 (release candidate)

- Preserve the last confirmed scene identity per device when multiple stored scenes share the same DP25 payload.
- Native effects and scene WebSocket API use the same identity; no payload or storage format changes.
- LAN confirmation records identity immediately; cloud identity waits for a matching observation. External changes invalidate known identity. Restart and indistinguishable external selection remain inherently ambiguous.
- Practical acceptance pending.

## 0.4.1

- Expose independent stored white and colour settings and the reported work mode as read-only light state attributes.
- Reuse existing HA brightness and colour conversion routines.
- Omit missing, unsupported or malformed data without fabricating values.
- Preserve existing light control, scene handling and entity identities.
- Add 17 regression test cases for work modes, off state, missing/invalid data, uninitialized coordinator and legacy RGB.
- Live acceptance (20/20) on the reference LEDVANCE SMART+ Neon Flex in LAN-only mode: independent white (35%) and colour (80%) settings, preserved values in scene/off states, mode restoration without supplying brightness, successful restart, all 44 existing scenes available and no new integration-related log errors. Other devices and transport modes were not separately live-tested for this patch.

## 0.4.0

- Add lossless DP25 scene codec, semantic validation and device-fit Tuya catalog parsing.
- Persist user scenes and per-device catalog caches across restarts.
- Expose native HA effects, scene management services and versioned WebSocket discovery/list/codec API.
- Support scene activation in Hybrid, LAN-only and Cloud-only modes; explicit catalog refresh is disabled in LAN-only.
- Enforce HA read/control permissions and shared-library management permissions.
- Add regression coverage for scene encoding, storage, permissions, transport and shutdown.
- Live acceptance on LEDVANCE SMART+ Neonflex 3 m: catalog, CRUD, all three modes, restart persistence, non-admin access and visual check. Observed white-looking intermediate in gradient transitions remains a non-blocking investigation; other devices and legacy music mode are not live-verified.

## 0.3.0 (release candidate)

- Explicit device synchronization from the integration options menu in all three operating modes.
- Strict cloud inventory retrieval; incomplete responses do not replace the existing inventory.
- Preserve known devices, identities and LAN connection metadata while refreshing device schemas and keys.
- Persist metadata before reloading the integration without changing operating mode.
- Keep LAN-only free of automatic cloud requests.
- Add automated tests for inventory, cache persistence, concurrency and options flow.

Pending: final automated validation and practical Home Assistant regression tests.

## 0.2.0

Based on buggedcom/hass-ledvance 0.1.1 and subsequent upstream fixes, with the installed E1b development snapshot imported.

- Hybrid, LAN-only and Cloud-only operating modes.
- Cached device metadata for LAN-only operation.
- Configurable cloud-only polling interval.
- LAN command confirmation and cloud readback handling.
- German and English configuration translations.
- Remove temporary cloud outage simulation and omit local backup files.
- Keep integration domain and existing configuration entry format.

- Fix PyCryptodome compatibility and remove redundant manifest dependency on requests.
- Validation: 66 automated tests, Hassfest, HACS validation, 6 migration checks and 16 practical regression checks passed.
