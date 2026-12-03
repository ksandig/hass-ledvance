# E2c.8e.9 — HA Core 2026.12.0 upgrade preparation

Status: preparation only, no upgrade authorization issued, no compatibility result yet. Maintain current candidate pair 0.5.0 / 0.1.0 and preserve the original baseline. The HA target was intentionally held back by the project lead.

## Source review (2026-12-03)

- [HA 2026.12 release notes](https://www.home-assistant.io/blog/2026/12/02/release-202612/) and [full changelog](https://www.home-assistant.io/changelogs/core-2026.12/). Check all installed integrations for applicable breaking changes, not just LEDVANCE; exact previous Core version must be recorded before deciding whether intermediate release notes also apply.
- [Core package metadata](https://pypi.org/project/homeassistant/2026.12.0/) requires Python >=3.14.2. Existing pinned Python 3.13.18 reference and minimum-HA CI must remain unchanged.
- [Official pytest-homeassistant 2026.12.0](https://pypi.org/project/pytest-homeassistant/2026.12.0/) is available and matched to Core. Use a separate Python 3.14 environment, new test plugin without legacy plugin; adapt imports and pytest configuration in a dedicated test-only checkout/workflow if needed. Record exact interpreter and resolved dependencies, pip check, actual HA/plugin versions and complete test output. Do not claim compatibility from merely installing dependencies. Current automated upgrade test not yet run.
- [Deprecated device-info constants](https://contributors.home-assistant.io/blog/2026/11/10/device-info-constants/) and [dict-style access](https://contributors.home-assistant.io/blog/2026/11/19/device-info-mapping/): inspect runtime and tests. The candidate's coordinator constructs DeviceInfo using keyword arguments, and the five entity platform modules assign the helper result. The inspected lines do not use the deprecated constants/mapping methods; test assertions and complete runtime logs still require verification.
- [Frontend changes](https://contributors.home-assistant.io/blog/2026/11/25/frontend-component-updates-2026.12/): removal of old list/MWC elements. Static scan of all 18 candidate TypeScript modules found only ha-card and ha-icon as HA element tags and no removed list/MWC tags. Browser test still needed.
- [Dashboard ZIP support](https://contributors.home-assistant.io/blog/2026/11/24/dashboard-cards-zip-files/) is optional; retain the validated single-file JS for older supported HA versions. No packaging redesign.

## Pre-upgrade gate

Verify the installed candidate versions/build and hashes, current HA version and install type, applicable breaking changes for other installed integrations, and fresh complete off-host recoverable backup with recovery key. Record device/entry/scene counts and payload fingerprints locally; close drafts and avoid concurrent updates. Complete separate automated 2026.12 check or explicitly approve a documented exception before production upgrade. Do not click the LEDVANCE/HACS update.

## Upgrade regression checklist

U01 record Core baseline and fresh backup; U02 verify candidate identity; U03 upgrade only Core to 2026.12.0 using supported UI; U04 successful startup and actual Core version; U05 integration entry without login, device/entity IDs/areas preserved; U06 user scenes/payloads and Tuya cache preserved; U07 OEM 42/103 and scene API v1; U08 white/colour/power and independent stored settings; U09 native effects and library activation; U10 Basic/Advanced/DP25 and save without activation; U11 Hybrid; U12 LAN-only offline/restart and restore network; U13 Cloud-only and restore original mode/light state; U14 permitted non-admin and shared management, read-only live only if actual account available; U15 frontend resource/build, light/dark theme and console; U16 HA logs, device-info deprecations, restart persistence and record outcomes. Mark deferred separately. Do not repeat destructive rollback unless needed.

Stop on failed setup, lost data, unauthorized writes, invalid command behavior or significant regressions. Use supported HA recovery/restore from pre-upgrade backup if needed, not blind version downgrade or live storage edits. Record unrelated integration issues separately. No release without explicit E2c.8f approval.
