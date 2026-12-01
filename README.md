# HASS Ledvance — local-first Home Assistant integration

Independent development of [buggedcom/hass-ledvance](https://github.com/buggedcom/hass-ledvance), based on upstream release 0.1.1 and subsequent upstream fixes. Original copyright and MIT license are preserved. This project is not affiliated with LEDVANCE or Tuya.

This custom integration connects compatible LEDVANCE SMART+ / Tuya-based devices to Home Assistant. The initial setup uses your LEDVANCE account to retrieve device metadata, including the local keys and DPS schemas. No separate Tuya developer account is required for the implemented mobile API path.

## Operating modes

| Mode | LAN | Cloud |
| --- | --- | --- |
| Hybrid (default) | Preferred for control and status | Initial setup, periodic inventory/state refresh and confirmed LAN connection failures |
| LAN-only | Control and status | No automatic cloud requests after initialization; requires cached metadata |
| Cloud-only | No LAN discovery, polling or commands | Control and status through HTTPS; configurable polling |

Select the operating mode in the integration's configuration options. Cloud-only polling supports 1, 2, 5, 10 and 15 seconds (default: 5); rate limiting can temporarily increase the interval. Use a longer interval where possible to avoid unnecessary API load.

LAN-only mode requires successful device initialization and a usable metadata cache. Switch to Hybrid first if setup reports that the cache is missing. A cached device is not assumed to be online until its state is observed. Hybrid is **not** an internet-free mode: it can still make periodic cloud requests even while LAN is available. If a local write was attempted but its outcome is uncertain, the integration does not blindly repeat it via the cloud.

## Explicit device synchronization (0.3.0)

Open Settings → Devices & services → Ledvance / Tuya → Configure → **Synchronize devices**. Confirm the form to make a one-time cloud inventory request, including in LAN-only mode. Internet access from Home Assistant to the LEDVANCE cloud is required for this action.

The integration adds newly reported devices, refreshes metadata and local keys, and retains devices missing from the response. It preserves device identities and known LAN addresses/protocol versions. An incomplete inventory or unsuccessful cache save does not replace the active device inventory. After saving, the integration reloads without changing the configured operating mode; a full Home Assistant restart is not required. New devices still need a working LAN connection for local control. If reload fails after saving, manually reload the integration.

This action does not delete devices, change Home Assistant areas or add automatic cloud traffic to LAN-only mode.

## Independent light settings (0.4.1)

Compatible light entities expose additional read-only state attributes whenever the corresponding reported DPS is available and valid:

| Attribute | Meaning |
| --- | --- |
| `brightness_white` | Stored white brightness, HA scale 1–255 |
| `brightness_colour` | Stored HSV brightness, HA scale 1–255 |
| `stored_color_temp_kelvin` | Stored white colour temperature in kelvin |
| `stored_hs_color` | Stored hue (degrees) and saturation (percent) |
| `work_mode` | Reported device work mode |

These attributes are independent of the current light mode and can be available while the light is off. They reflect the last reported device data, not a fresh query or an optical measurement. Unsupported or invalid values are omitted. Legacy RGB data does not expose a separate HSV brightness. Standard HA attributes, services, entity identities and transport behaviour are unchanged.

The settings support a separate Lovelace card without requiring additional light entities. To restore a previously reported white or colour mode, use `light.turn_on` with `color_temp_kelvin` or `hs_color` respectively, omitting brightness to preserve the corresponding stored level. Only use available, valid stored values.

Live acceptance on the reference LEDVANCE SMART+ Neon Flex in LAN-only mode confirmed independent white and colour settings, retention in scene mode and while switched off, restoration without supplying brightness, restart and existing scene availability (20/20 checks). Other devices and operating modes were not separately live-tested for this patch.

## Scene engine (0.4.0)

Compatible lights expose cached Tuya presets and user-defined scenes as native Home Assistant effects. Retrieve the device-fit catalog explicitly using `hass_ledvance.refresh_scene_catalog` with the configuration entry and device IDs. Catalog refresh requires Hybrid or Cloud-only mode; LAN-only uses existing cached presets and user scenes. The catalog is not the original LEDVANCE OEM catalog.

Scene services: `apply_scene`, `create_scene`, `update_scene`, `delete_scene`, `import_scene`, `refresh_scene_catalog` (domain `hass_ledvance`). See [services.yaml](custom_components/hass_ledvance/services.yaml) for parameters. The versioned WebSocket API exposes `hass_ledvance/scenes/devices`, `list`, `decode` and `encode` (all under the same prefix). User scenes persist per configuration entry; cached catalogs persist per device. Normal users with appropriate HA entity permissions can use scene controls; shared library editing requires control of all known lights in the entry.

The reference Neonflex supports the observed DP25 format (one header byte plus 13 bytes per block). Other devices and alternate formats, including scene_data_v2, are not verified. Six blocks are the verified range, not a hard limit. An abrupt white-looking intermediate was observed in a green/magenta gradient on the reference device; the cause remains unconfirmed. Scene transition rendering is device-dependent. A dedicated Lovelace editor is planned separately.

## Device support

Supported features depend on the device's reported DPS schema. The integration exposes compatible lights, switches/socket strips, diagnostic sensors, measurements, binary sensors and device-native number controls such as supported countdowns. Light control includes on/off, brightness, colour and colour temperature when reported by the device. Compatible lights now support native scene effects; not all LEDVANCE or Tuya devices and effects have been verified.

The integration was developed around the tested LEDVANCE SMART+ Neon Flex; broader compatibility requires additional testing. This is not a general-purpose Tuya integration. Other brands and regional variants may require different endpoints or credentials and are not guaranteed to work.

## Installation via HACS

1. Open HACS in Home Assistant and select **Custom repositories** from the menu.
2. Add `https://github.com/ksandig/hass-ledvance` with the category **Integration**.
3. Install a published release of HASS Ledvance from this repository.
4. Restart Home Assistant.
5. After installing or updating, reload the Home Assistant frontend (on Windows/Linux browsers, press `Ctrl+F5`). If configuration dialogs still show old text or missing menu labels, clear the site cache or reopen the mobile app.
6. For a new installation, add **Ledvance / Tuya** via Settings → Devices & services → Add integration. Enter your LEDVANCE account email, password and region.

For an existing installation of the original integration, first make a Home Assistant backup. Both repositories use the same domain (`hass_ledvance`) and must not be installed over each other concurrently. Change the HACS installation source carefully, keeping the existing integration configuration entry; do not delete the entry just to migrate repositories. Verify entity IDs, device/area assignments and operation after the restart. The HACS migration is a release acceptance test.

Manual installation: copy `custom_components/hass_ledvance` from the chosen release into the Home Assistant configuration directory's `custom_components` folder and restart. Do not copy backup files or user data into the repository.

## Configuration and troubleshooting

- Configure rooms and areas in Home Assistant; the integration no longer automatically matches or assigns LEDVANCE room names.
- LAN access requires the Home Assistant host to reach the device on the local network. Check discovery, network segmentation and firewall rules if the LAN IP is missing.
- A device reset, new device or key change may require a device inventory refresh. Use the explicit synchronization action described below.
- Cloud-only does not depend on LAN discovery. LAN-only does not require the cloud during normal operation with initialized metadata.
- Do not share HA configuration entries, device caches, account credentials, device IDs, local keys or session tokens. Diagnostic logs can include device IDs, IP addresses, names and DPS data; redact them before posting an issue. The integration stores device metadata needed for offline operation inside Home Assistant, not in this repository.
- This project uses the existing unofficial mobile API for cloud access. Provider changes can affect initialization and cloud-dependent modes.

## Architecture principles

- **Local first:** prefer LAN communication.
- **Cloud optional:** avoid unnecessary cloud dependencies; keep LAN-only independent after initialization.
- **Device native:** expose supported native device capabilities.
- **Application agnostic:** application-specific behavior belongs in Home Assistant automations, not the integration.
- **YAGNI:** add complexity only for a concrete need.

Cloud MQTT is not implemented. See [ROADMAP.md](ROADMAP.md) and [CHANGELOG.md](CHANGELOG.md).

## Development and tests

The existing GitHub Actions workflow runs tests on pull requests and pushes to `main`. For local testing, use a compatible Linux Python 3.13 environment:

```sh
python -m venv .venv
source .venv/bin/activate
pip install -r requirements_test.txt
pytest tests/ -v
```

Automated tests complement, but do not replace, real-device tests. Do not merge or publish a release until the candidate has passed the required tests and the Home Assistant regression check.

## License and credits

MIT — see [LICENSE](LICENSE). Original project and copyright: buggedcom (Oliver Lillie), with thanks to upstream contributors. This repository preserves the original Git history.
