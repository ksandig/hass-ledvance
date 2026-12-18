# Compatibility

This document describes published backend 0.5.0 and Marketplace preparation candidate 0.5.1. Older versions may differ.

| Component | Evidence |
| --- | --- |
| Home Assistant 2025.8.0 | Minimum; full automated suite passed |
| Home Assistant 2026.2.3 | Reference environment; full automated suite passed |
| HA 2025.7.0 and older | Missing required OptionsFlowWithReload API |
| LEDVANCE SMART+ Neonflex 3 m | Reference hardware, practical acceptance |
| Other LEDVANCE / Tuya-based devices | Feature support depends on reported DPS schema; not universally verified |
| OEM scenes | Confirmed Neonflex product profile and compatible standard DP25 mapping only |
| Alternate scene_data_v2 | Not verified |
| Cloud MQTT | Not implemented |

The two tested HA releases are not evidence of testing every intermediate release. See [backend package report](e2c8c-backend-package.md) and [packaging acceptance](e2c8c-packaging-acceptance.md).

## Entity capabilities

Depending on schema, the integration exposes lights, switches/socket strips, sensors, binary sensors and device-native number controls. Lights may support brightness, colour, colour temperature and native scenes. Unsupported fields are omitted rather than invented.

Additional read-only light attributes: brightness_white and brightness_colour (HA scale 1–255), stored_color_temp_kelvin (kelvin), stored_hs_color (degrees and percent), work_mode. They represent last reported data, not optical measurements or fresh queries. Legacy RGB does not expose independent HSV brightness. Restore a stored white/colour mode with valid stored temperature or HS values without specifying brightness to preserve the corresponding level.

Hybrid, LAN-only and Cloud-only have been exercised on the reference hardware; not every feature was individually live-tested in every mode. Eight scene blocks were verified in LAN-only mode. Some OEM presets lack individual hardware readback and optical rendering is device-dependent. A white-looking intermediate in a green/magenta gradient was observed; cause unconfirmed. OEM catalog fidelity is verified at the data level, not a guarantee of every physical effect. Other regional brands and endpoints are not guaranteed.

The integration uses an unofficial mobile HTTPS API. Provider changes can affect initialization and cloud-dependent operation. LAN-only requires usable cached metadata.

## Versioned candidate acceptance

The 0.5.0 candidate passed manual update, persistence, three-mode regression (including LAN-only offline restart) and code rollback/reinstallation on the reference device, as reported by the project lead. See [E2c.8e practical acceptance](e2c8e-practical-acceptance.md). The read-only live check remains deferred; full backup restore and clean install are unverified. HA 2026.12.0 automated backend compatibility and practical upgrade acceptance passed; see [upgrade report](e2c8e-ha-upgrade.md).

The 0.5.1 candidate retains the 0.5.0 compatibility contract. Practical candidate acceptance R01–R16 passed on the recorded candidate revisions; see [candidate report](e2c9b5-release-candidate.md). Managed post-publication update remains untested.

The 0.5.3 candidate retains the HA 2025.8.0 minimum, scene API v1 and bundled 0.1.1 card. Resource ownership validation is pending; see [E2e](e2e-resource-ownership.md).
