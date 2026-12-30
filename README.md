# HASS Ledvance — local-first Home Assistant integration

<!-- ha-marketplace:exclude-start -->

[![HACS Default](https://img.shields.io/badge/HACS-Default-41BDF5.svg)](https://github.com/hacs/default/pull/15608)
[![HACS Validation](https://github.com/ksandig/hass-ledvance/actions/workflows/hacs.yaml/badge.svg?branch=main)](https://github.com/ksandig/hass-ledvance/actions/workflows/hacs.yaml)
[![Hassfest](https://github.com/ksandig/hass-ledvance/actions/workflows/hassfest.yaml/badge.svg?branch=main)](https://github.com/ksandig/hass-ledvance/actions/workflows/hassfest.yaml)
[![Tests](https://github.com/ksandig/hass-ledvance/actions/workflows/tests.yaml/badge.svg?branch=main)](https://github.com/ksandig/hass-ledvance/actions/workflows/tests.yaml)
[![Scene tests](https://github.com/ksandig/hass-ledvance/actions/workflows/scene-tests.yml/badge.svg?branch=main)](https://github.com/ksandig/hass-ledvance/actions/workflows/scene-tests.yml)
[![Minimum HA](https://github.com/ksandig/hass-ledvance/actions/workflows/minimum-ha.yml/badge.svg?branch=main)](https://github.com/ksandig/hass-ledvance/actions/workflows/minimum-ha.yml)
[![HA 2026.12](https://github.com/ksandig/hass-ledvance/actions/workflows/ha-2026-12.yml/badge.svg?branch=main)](https://github.com/ksandig/hass-ledvance/actions/workflows/ha-2026-12.yml)
[![Release candidate](https://github.com/ksandig/hass-ledvance/actions/workflows/release-candidate.yml/badge.svg?branch=main)](https://github.com/ksandig/hass-ledvance/actions/workflows/release-candidate.yml)

[![Open in Home Assistant](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=ksandig&repository=hass-ledvance&category=integration)

<!-- ha-marketplace:exclude-end -->

Connect compatible LEDVANCE SMART+ / Tuya-based devices to Home Assistant, with local control preferred and cloud access optional after initialization.

Independent development of [buggedcom/hass-ledvance](https://github.com/buggedcom/hass-ledvance), based on upstream 0.1.1 and subsequent upstream fixes. Not affiliated with LEDVANCE or Tuya.

> This documentation describes version 0.5.3 (resource ownership correction). See [GitHub Releases](https://github.com/ksandig/hass-ledvance/releases) for available versions. Older releases have different capabilities and requirements.

## Features

- Native Home Assistant lights, switches, sensors, binary sensors and number controls, depending on the reported device schema.
- Hybrid, LAN-only and Cloud-only operation.
- Cached device metadata and explicit device synchronization.
- Independent stored white and colour settings on compatible lights.
- Native scene effects, cached Tuya presets and persistent user scenes.
- Bundled OEM library of 42 moods and 103 flags for the confirmed device profile.
- Home Assistant permission-aware scene services and WebSocket API v1.
- German and English configuration translations, masked passwords and Home Assistant reauthentication.
- Bundled dashboard card (0.5.2 and later).

## Requirements and device support

Versions 0.5.0 through 0.5.3 require Home Assistant 2025.8.0 or later. The complete automated suite passed on 2025.8.0, 2026.2.3 and 2026.12.0. The reference hardware is the LEDVANCE SMART+ Neonflex 3 m. Other devices are supported according to their reported capabilities; this is not a universal Tuya integration.

Initial setup needs a LEDVANCE account and internet access to obtain device metadata, including local keys and schemas. No separate Tuya developer account is required. Local control requires network reachability from the HA host.

See [compatibility and limitations](docs/compatibility.md).

## Installation

**Available in the HACS default catalog.** Search for **HASS Ledvance** in HACS; no custom repository is required. If you use the Home Assistant Marketplace, look for the integration there. Back up your HA configuration before migration or updates. See the [installation and migration guide](docs/installation.md).

<!-- ha-marketplace:exclude-start -->

For published releases:

1. Open HACS and search for **HASS Ledvance** (category: Integration), or use the My Home Assistant button above.
2. Install the latest compatible stable release and restart Home Assistant.
3. Open Settings → Devices & services → Add integration → **Ledvance / Tuya**.
4. Enter your LEDVANCE account credentials and region.

For manual installation, copy the selected release's `custom_components/hass_ledvance` directory into the HA configuration directory's `custom_components` folder, then restart.

<!-- ha-marketplace:exclude-end -->

After installation, restart HA and add **Ledvance / Tuya** via Settings → Devices & services if not already configured.

Before updating or switching from the original repository, make a Home Assistant backup. Both repositories use the same domain; do not install them concurrently or delete an existing config entry merely to switch installation source. Verify devices, entities and scenes after restarting. See the [installation, migration and rollback guide](docs/installation.md); the 0.5.0 manual candidate update and code rollback passed on the reference installation. The historical upstream-to-independent-repository 0.1.0 migration was performed; direct upstream-to-0.5.0 migration, clean installation and full backup restore remain unverified. Managed HACS installation passed on the reference installation.

## Operating modes

| Mode | LAN | Cloud |
| --- | --- | --- |
| Hybrid (default) | Preferred | Periodic refresh and confirmed LAN failure fallback |
| LAN-only | Control and status | No automatic requests after initialization |
| Cloud-only | Disabled | HTTPS control and configurable polling |

Hybrid is not an offline mode. LAN-only needs usable cached metadata. Explicit device synchronization accesses the cloud even in LAN-only mode. Cloud-only polling intervals are 1, 2, 5, 10 and 15 seconds (default 5).

See [configuration and operating modes](docs/configuration.md).

## Scenes and companion card

Use native HA effects or the companion [Lovelace LEDVANCE Lights](https://github.com/ksandig/lovelace-ledvance-lights) card. From 0.5.2 the card is bundled and registered automatically for storage-managed dashboards; see [bundled card migration](docs/e2d-b-bundled-card.md). No separate card installation is needed. For 0.5.3 and later, uninstall the old standalone card through HACS (or remove its manually registered resource) before upgrading. Existing foreign resources are never changed by the integration. Versions up to 0.5.1 use the separate card installation. The card provides light controls, scene previews, filters, Basic and Advanced scene editors and DP25 tools. It has no separate connection to the devices.

The bundled OEM catalog is separate from cached Tuya presets. OEM templates are immutable; copy them to user scenes to edit. User scenes are shared per configuration entry. Saving does not activate a scene. Tuya catalog refresh is available in Hybrid or Cloud-only mode.

See [scene engine, permissions and actions](docs/scene-engine.md) and the companion [screenshot gallery](https://github.com/ksandig/lovelace-ledvance-lights/blob/af5775ae1b6257bd9561e82d6bc048c392a1298b/docs/images/README.md). The gallery illustrates the tested card; all eight original assets are present and match the recorded Git blob IDs.

## Limitations and support

- Scene support depends on device schema and firmware. Alternate scene_data_v2 formats are not verified.
- Eight blocks were live-tested on the reference device, not established as a universal limit.
- Cloud access relies on an unofficial mobile HTTPS API; provider changes can affect initialization and cloud-dependent modes. Cloud MQTT is not implemented.
- Assign rooms and areas in Home Assistant.
- Never share account credentials, device IDs, local keys, tokens, configuration entries or device caches. Redact identifying data from diagnostic logs.

Report issues with the integration version, HA version, operating mode, device model and redacted relevant logs via [GitHub issues](https://github.com/ksandig/hass-ledvance/issues).

## Documentation and development

- [Installation, updates, migration and recovery](docs/installation.md)
- [Troubleshooting](docs/troubleshooting.md)
- [Configuration](docs/configuration.md)
- [Scene engine](docs/scene-engine.md)
- [Compatibility](docs/compatibility.md)
- [Changelog](CHANGELOG.md)
- [0.5.2 practical acceptance](docs/e2d-c-practical-acceptance.md)
- [Roadmap](ROADMAP.md)
- [Publication and HACS acceptance](docs/e2c8f-publication-acceptance.md)
- [Marketplace readiness](docs/e2c9-marketplace-readiness.md)
- [Marketplace release candidate](docs/e2c9b5-release-candidate.md)
- [Packaging acceptance](docs/e2c8c-packaging-acceptance.md)
- [Practical installation and rollback acceptance](docs/e2c8e-practical-acceptance.md)
- [HA 2026.12.0 upgrade acceptance](docs/e2c8e-ha-upgrade.md)
- [Final candidate acceptance](docs/e2c8e-final-candidate-acceptance.md)

<!-- ha-marketplace:exclude-start -->

For architecture, local tests, CI and candidate packaging, see the [developer guide](docs/development.md). Automated tests complement real-device testing. Candidate CI artifacts are not published releases.

<!-- ha-marketplace:exclude-end -->

## License and credits

MIT — [LICENSE](LICENSE). Original project and copyright: buggedcom (Oliver Lillie), with thanks to upstream contributors. Original Git history is preserved.
