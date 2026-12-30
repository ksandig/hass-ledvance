# Installation, updates and recovery

This guide covers 0.5.3 and earlier versions; see [GitHub Releases](https://github.com/ksandig/hass-ledvance/releases) for availability. Use only a published compatible release for production; development candidates are for controlled testing. The manual 0.5.0 candidate update, data retention and code rollback/reinstallation passed on the reference installation. See [practical acceptance](e2c8e-practical-acceptance.md). Historical upstream-to-independent-repository 0.1.0 migration was performed; direct upstream-to-0.5.0 migration, full backup restore, clean installation remain unverified. Managed HACS installation passed H01–H20 on HA 2026.12.0.

## Before you start

- Check [compatibility](compatibility.md): HA 2025.8.0 or later for 0.5.0 through 0.5.3, compatible device, LEDVANCE account and internet for initial setup. For LAN control, the HA host must reach the device.
- Make a Home Assistant backup before installing, updating or migrating. Include configuration, custom components and dashboard/storage data. Keep a recoverable copy outside the HA host and retain its recovery credentials securely. Verify that the backup is complete and accessible.
- Record HA version, installed integration version/source, operating mode, entity IDs, device/area assignments, existing scene names and relevant automations. Keep a copy of the previous integration directory or exact published release. Do not publish these records if they contain private data.
- The paths below assume /config is your HA configuration directory; adapt for other installations.

## New installation through HACS (published releases)

1. Open HACS and search for **HASS Ledvance** (category: Integration). No custom repository is required.
2. Download the latest compatible stable release and restart HA.
3. Go to Settings → Devices & services → Add integration → Ledvance / Tuya. Enter your LEDVANCE account email, password and region.
4. Confirm devices and entity states. Hybrid is the default. Test a known safe light command and confirm the physical response before enabling automations.
5. Configure the operating mode according to [configuration](configuration.md). Initialize the cache before selecting LAN-only.

From 0.5.2 the companion card is included; no separate download is necessary. For older versions only, install the [standalone companion card](https://github.com/ksandig/lovelace-ledvance-lights) if desired.

## Manual installation / candidate test

Obtain the selected release source or a project-approved backend-release-candidate artifact from its GitHub Actions run. A candidate is not a HACS release. In the outer artifact, source-revision.txt identifies the source commit and SHA256SUMS covers hass-ledvance-install.zip. Verify the expected commit and checksum (for example, run sha256sum -c SHA256SUMS in the extracted artifact directory on a trusted Linux machine). A checksum confirms integrity against the expected value, not trust in an unknown publisher.

Extract the inner ZIP to a staging directory. Its custom_components/hass_ledvance directory must contain manifest.json, Python modules, translations, services, LICENSE and catalogs/ledvance_oem.json. For a published source archive, use the same component directory from the selected tag. Do not copy the repository root or the outer artifact into custom_components.

Stop HA Core using the supported controls for your installation before replacing component files. Keep the previous directory outside custom_components. Copy the complete new directory to /config/custom_components/hass_ledvance; avoid mixing old and new files or nesting an extra custom_components directory. Start HA. Use the same setup and verification steps as above for a new installation. Do not delete existing config entries during a candidate update.

## Regular update

1. Read the target changelog and check the HA minimum version. Back up and record the baseline described above.
2. For 0.5.3 and later, first uninstall any standalone LEDVANCE card through HACS or remove its manually configured module resource. Do not remove the integration entry or dashboard card configuration. For a HACS-managed installation, select the published update in HACS, download and restart HA. For a manual installation, use the stopped-Core directory replacement procedure.
3. Verify that the existing config entry, devices, entity IDs, areas, automations, mode, user scenes and cached Tuya catalog are still present. Verify ordinary control and a known scene. Review automations and templates comparing the effect attribute as text: canonical effect names change in 0.5.0, even though compatible legacy activation aliases remain accepted. See [scene engine](scene-engine.md). Reload the frontend if dialog labels are stale.
4. When updating to 0.5.3 or later, verify a single current bundled module after restart and browser refresh. Remove obsolete registrations using their original manager; the integration does not rewrite or delete them. For the historical 0.5.2 upgrade, verify that exactly one bundled dashboard module is registered and the card works after browser refresh. Only then uninstall the old standalone card from its manager and recheck the resource. Do not delete the integration entry to resolve a failed update.

For YAML-managed resources replace the old URL manually with `/hass_ledvance/lovelace-ledvance-lights.js?v=dea278671cbfabb1` (type `module`). See [resource ownership and migration](e2e-resource-ownership.md) for 0.5.3 and later.

## Migration from the original buggedcom repository

Both integrations use domain hass_ledvance. They cannot coexist as two independent installations in the same HA instance. Migration changes the code source, not the account or config entry. The shared domain alone does not guarantee compatibility with every upstream release.

Back up first. Record the upstream version and all baseline data. For HACS-managed installations, inspect how your installed HACS version allows changing the repository source without removing the HA config entry. If removal of the HACS download is required, remove only the downloaded code/repository registration, not the integration entry in Settings → Devices & services. Do not restart between removing old code and installing the replacement. If the UI cannot clearly distinguish these operations, stop and use a controlled manual replacement or test on a restored backup first. Do not maintain two HACS repositories managing the same folder.

Install the target compatible version, restart, and check the existing account entry and entity identities. If setup fails or identities change unexpectedly, roll back rather than recreating the entry. The project lead confirmed a practical migration from the original repository to our independent repository at version 0.1.0. Direct migration to 0.5.0 has not been separately tested; this does not certify every upstream release or HACS version.

## Persistent data

| Location under /config | Purpose |
| --- | --- |
| custom_components/hass_ledvance/ | Replaceable integration code and bundled OEM catalog |
| .storage/hass_ledvance.<entry_id>.devices | Cached device metadata, including sensitive local connection data |
| .storage/hass_ledvance.<entry_id>.scenes | User scenes and cached per-device Tuya catalogs |
| .storage/hass_ledvance.frontend_resource | Shared ownership record for an integration-created dashboard module (0.5.3+) |
| .storage/core.config_entries | HA-managed configuration entries, including sensitive account data |
| HA entity/device registries and dashboard configuration | Entity IDs, assignments and card configuration |

Do not edit or delete .storage files to troubleshoot. Use HA backups and supported UI operations. Storage keys and schema versions are unchanged compared with 0.4.2; this is static evidence, supplemented by successful practical retention checks on the reference installation, not a guarantee for every installation. OEM templates are loaded from code separately from stored user scenes.

## Rollback

Stop using affected automations if necessary. Restore the previous compatible published version via HACS if available, or stop Core and replace the component directory with the saved exact version. Restart and verify. If configuration, registries or scene data changed incompatibly, restore the pre-update HA backup using HA's supported restore procedure rather than selectively overwriting live .storage files. A backup restore can revert other changes made since the backup; plan downtime accordingly. When rolling back from 0.5.2 to 0.5.1 or earlier, remove the bundled resource and restore the matching standalone card and its original module URL; refresh the browser. Verify the baseline again before enabling automations.

## Uninstall

Back up first and decide whether you intend temporary removal or permanent deletion. Remove dependent card instances or automations only if no longer needed. For permanent removal, remove the integration entry in Settings → Devices & services, then remove the HACS download/repository as appropriate, or stop Core and remove the component directory for a manual installation. Restart and verify the integration is gone. Removing an entry may remove entities and associations; retained storage is not a supported reinstall strategy. Do not promise that deleting code erases all account or scene data. For complete data cleanup, use supported HA procedures and review any remaining storage with Core stopped, keeping a backup. Never delete unrelated HA storage. Removing only the frontend card does not uninstall this integration. From 0.5.3 only a proven owned module is automatically removed with the final account; remove other registrations manually if no longer needed.

See [troubleshooting](troubleshooting.md).

## Marketplace and My Home Assistant

[Open in Home Assistant](https://my.home-assistant.io/redirect/hacs_repository/?owner=ksandig&repository=hass-ledvance&category=integration). The integration is included in the [HACS default catalog](https://github.com/hacs/default/pull/15608). Search for **HASS Ledvance** in HACS, or look for it in the Home Assistant Marketplace if you use that catalog. Existing installations must retain their configuration entries.

Version 0.5.2 addresses the HACS review; see [practical acceptance](e2d-c-practical-acceptance.md). Candidate installation and post-publication managed update remain distinct checks.

For standalone companion-card updates on older backend releases preserve the actual manager-selected resource URL. From 0.5.2 use the bundled resource instead. The E2d-RC01 migration, standalone uninstall, rollback and reinstallation passed on the reference installation.
