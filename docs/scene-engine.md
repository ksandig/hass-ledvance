# Scene engine

For compatible lights, the integration exposes native Home Assistant effects and a versioned scene API (v1). The companion [Lovelace LEDVANCE Lights card](https://github.com/ksandig/lovelace-ledvance-lights) provides a graphical library and editors; the integration also works without the card.

| Source | Scope | Editing |
| --- | --- | --- |
| OEM | Bundled 42 moods and 103 flags, only for the confirmed device profile | Immutable templates; copy to user scene to edit |
| Tuya | Explicitly fetched, cached per device | Copy to user scene |
| User | Shared within one integration configuration entry | Create, rename, modify, delete |

OEM templates require the confirmed product profile and compatible writable scene schema. They are loaded from the installed catalog without cloud access. Tuya catalogs are separate from the OEM library; fetch explicitly in Hybrid or Cloud-only. Existing cached catalogs and user scenes remain available in LAN-only mode. Invalid or incomplete refreshes do not replace a good cache.

## Effects and permissions

Use the light entity's effect selector or the standard light.turn_on action with an effect from its current effect list. Displayed names distinguish OEM moods, flags, Tuya and user scenes; German and English labels are supported. Legacy effect names and both supported locale aliases remain accepted for commands. Duplicate labels are disambiguated. Native effect names follow the HA system language; OEM library display labels follow the requested frontend language. Automations comparing the reported effect attribute as text may need updating after upgrading from 0.4.2. For language-independent activation, use stable scene IDs with hass_ledvance.apply_scene. Identical payloads may be indistinguishable after restart or external selection; the integration tracks confirmed scene identity only at runtime.

Reading and activating scenes respects HA entity read/control permissions. Shared user-library changes require an administrator or control permission for all known lights in the configuration entry. Saving a scene does not activate it.

## Actions

All actions below use the hass_ledvance domain. See [services.yaml](../custom_components/hass_ledvance/services.yaml) for field definitions.

| Action | Fields |
| --- | --- |
| apply_scene | entry_id, device_id, scene_id |
| create_scene | entry_id, name, payload |
| import_scene | entry_id, name, payload |
| update_scene | entry_id, scene_id; optional name and/or payload |
| delete_scene | entry_id, scene_id |
| refresh_scene_catalog | entry_id, device_id |

The read-only WebSocket API exposes hass_ledvance/scenes/devices, list, decode and encode (all with the same prefix). The list request optionally includes builtin templates and language. The card discovers IDs via this API; do not guess device IDs or expose them in public reports.

## DP25 format and limits

The observed format consists of one header byte followed by ordered 13-byte blocks. It is not a universal Tuya scene format. Eight blocks, including black blocks, were practically verified on the reference Neonflex in LAN-only mode. This is not a firmware-wide limit. The card limits manual additions to eight and preserves longer existing/imported payloads. Its import warning above eight blocks is not a prohibition. Backend authoring validation remains authoritative; the backend import action preserves wire-valid data, which need not be authoring-valid.

Actual transition timing and optical colour mixing depend on firmware. The card previews are illustrative, not a physical simulation. Alternate scene_data_v2 formats are not verified. See [compatibility](compatibility.md).

The installed companion card demonstrated 203 available scenes in LAN-only mode on the reference installation (42 Tuya, 42 OEM moods, 103 flags, 16 user scenes). This is an example, not a guaranteed count. See [the practical acceptance report](e2c8e-practical-acceptance.md) and [the companion screenshot gallery](https://github.com/ksandig/lovelace-ledvance-lights/blob/af5775ae1b6257bd9561e82d6bc048c392a1298b/docs/images/README.md).
