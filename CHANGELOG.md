# Changelog

## 0.5.1 — Marketplace Preparation

- Correct standard and high-resolution brand logo assets.
- My Home Assistant installation button below status badges; Marketplace-specific README exclusion markers.
- Record practical HACS acceptance and Marketplace visual/technical acceptance.
- No functional changes from 0.5.0; existing compatibility, configuration and data formats remain unchanged.
- Practical candidate acceptance R01–R16 passed after cache invalidation; publication remains subject to separate approval. Catalog admission is not implied.

## 0.5.0

See [GitHub Releases](https://github.com/ksandig/hass-ledvance/releases) for publication status and availability.

### Added

- Bundled immutable, bilingual OEM scene library: 42 moods and 103 flags for the confirmed LEDVANCE SMART+ Neonflex profile.
- Capability detection using explicit product allowlist and compatible writable DP25 schema/mapping; no general OEM support for unrelated devices.
- Native OEM effects and shared scene activation resolver; optional builtin catalog and language fields in scene API v1. Older clients can continue requesting the existing library.
- English and German canonical native effect labels distinguish OEM moods, OEM flags, Tuya and user scenes. Duplicate labels are disambiguated deterministically.

### Changed

- Legacy 0.4.2/B02 effect names and both supported locale aliases remain accepted for current entries when unambiguous. Aliases do not duplicate the displayed effect list.
- **Upgrade notice:** automations, templates or conditions comparing the reported effect attribute as text may need updating to the new canonical names. Prefer stable scene IDs with hass_ledvance.apply_scene for language-independent activation. Aliases do not preserve historical names of deleted or renamed scenes.
- OEM templates load separately from persistent user scenes and cached Tuya catalogs; no automatic import or cloud refresh.

### Fixed

- Remove the obsolete advisory warning for more than six blocks from default scene validation. Explicit device-specific limits remain enforceable; longer valid DP25 scenes remain losslessly encodable and persistable.

### Compatibility

- Minimum Home Assistant version is now 2025.8.0 (OptionsFlowWithReload required). Full automated suites passed on HA 2025.8.0, 2026.2.3 and 2026.12.0.
- Integration domain, scene API version 1, config entry version and device/scene storage keys and schemas remain unchanged. Manual candidate upgrade and code rollback/reinstallation passed; HA Core upgrade 2026.11.3 to 2026.12.0 passed 16/16 checks.
- Companion Lovelace LEDVANCE Lights 0.1.0 is released separately; the backend remains usable without the card.

### Packaging and documentation

- Fixed reference Python test environment and dedicated minimum-HA CI probe.
- Include project MIT license in installed component; retain existing third-party notices.
- Isolated package test validates production codec, OEM fingerprint, translations and manifest; candidate workflow creates tracked-file ZIP with source revision and SHA-256 without publishing.
- Updated README, configuration, scenes, compatibility, installation, migration, recovery and troubleshooting guides.

### Validation and limitations

- B03/B03a: 34/34 and 18/18 reported live checks, including all three operating modes; see [acceptance](docs/b03-acceptance.md).
- E2c.8c: 219 tests plus 173 subtests in reference CI; 219 tests on minimum HA; 66 standalone scene tests; six backend workflows passed at the validated candidate commit. See [packaging acceptance](docs/e2c8c-packaging-acceptance.md).
- Eight colour blocks were verified on the reference device in LAN-only mode during companion-card acceptance, not established as a universal hardware limit.
- OEM data fidelity is verified; some individual scenes lack physical readback, and device-dependent transition rendering remains a limitation. Alternate scene formats and broader device compatibility are not certified.
- Practical candidate acceptance: 106/107, one deferred restricted-user live check, no reported failures. Full HA backup restoration, clean installation, uninstall, direct upstream-to-0.5.0 migration and managed HACS installation remain separate unverified checks. See [final candidate acceptance](docs/e2c8e-final-candidate-acceptance.md).

## 0.4.2 — 2026-12-02

- Preserve the last confirmed scene identity per device when multiple stored scenes share the same DP25 payload.
- Native effects and scene WebSocket API use the same identity; no payload or storage format changes.
- LAN confirmation records identity immediately; cloud identity waits for a matching observation. External changes invalidate known identity. Restart and indistinguishable external selection remain inherently ambiguous.
- Release validation: 197 tests and 24 subtests; all four CI workflows passed. Practical validation on the reference Neonflex in all three modes; 48 existing scenes retained, no new integration-related runtime errors reported. See [release notes](https://github.com/ksandig/hass-ledvance/releases/tag/0.4.2).

## 0.4.1 — 2026-12-01

- Expose independent stored white and colour settings and the reported work mode as read-only light state attributes.
- Reuse existing HA brightness and colour conversion routines.
- Omit missing, unsupported or malformed data without fabricating values.
- Preserve existing light control, scene handling and entity identities.
- Add 17 regression test cases for work modes, off state, missing/invalid data, uninitialized coordinator and legacy RGB.
- Live acceptance (20/20) on the reference LEDVANCE SMART+ Neon Flex in LAN-only mode: independent white (35%) and colour (80%) settings, preserved values in scene/off states, mode restoration without supplying brightness, successful restart, all 44 existing scenes available and no new integration-related log errors. Other devices and transport modes were not separately live-tested for this patch.

## 0.4.0 — 2026-12-01

- Add lossless DP25 scene codec, semantic validation and device-fit Tuya catalog parsing.
- Persist user scenes and per-device catalog caches across restarts.
- Expose native HA effects, scene management services and versioned WebSocket discovery/list/codec API.
- Support scene activation in Hybrid, LAN-only and Cloud-only modes; explicit catalog refresh is disabled in LAN-only.
- Enforce HA read/control permissions and shared-library management permissions.
- Add regression coverage for scene encoding, storage, permissions, transport and shutdown.
- Live acceptance on LEDVANCE SMART+ Neonflex 3 m: catalog, CRUD, all three modes, restart persistence, non-admin access and visual check. Observed white-looking intermediate in gradient transitions remains a non-blocking investigation; other devices and legacy music mode are not live-verified.

## 0.3.0 — 2026-11-30

- Explicit device synchronization from the integration options menu in all three operating modes.
- Strict cloud inventory retrieval; incomplete responses do not replace the existing inventory.
- Preserve known devices, identities and LAN connection metadata while refreshing device schemas and keys.
- Persist metadata before reloading the integration without changing operating mode.
- Keep LAN-only free of automatic cloud requests.
- Add automated tests for inventory, cache persistence, concurrency and options flow.

Release validation: 113/113 automated tests, 46/46 practical regression checks, Hassfest and HACS passed; restart without internet succeeded. Adding a second physical LEDVANCE device was not live-tested.

## 0.3.0-rc.1 — 2026-11-30 (prerelease)

- Explicit device synchronization release candidate; 113/113 tests, Hassfest and HACS passed. See [prerelease notes](https://github.com/ksandig/hass-ledvance/releases/tag/0.3.0-rc.1).

## 0.2.0 — 2026-11-30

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

## 0.2.0-rc.1 — 2026-11-30 (prerelease)

- Local-first initial release candidate; 66/66 tests, Hassfest and HACS passed. Stable 0.2.0 contains the same code, according to its published release notes. See [prerelease notes](https://github.com/ksandig/hass-ledvance/releases/tag/0.2.0-rc.1).
