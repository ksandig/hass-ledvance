# Troubleshooting

Start with the exact installed HA and integration versions, operating mode, device model and the reported entity state. See [compatibility](compatibility.md) and [installation and recovery](installation.md).

| Symptom | Checks and actions |
| --- | --- |
| Integration missing after install | Confirm custom_components/hass_ledvance/manifest.json exists, not an extra nested directory. Check HA minimum version, restart and inspect logs. |
| Login fails | Verify LEDVANCE account credentials and correct region, internet/DNS access and provider availability. Do not repeatedly retry a rate-limited login. |
| Devices missing or changed keys | In Configure → Synchronize devices, confirm the explicit cloud request. This requires internet even in LAN-only. Check the completion/reload result. |
| Cannot enter LAN-only | Initialize in Hybrid, confirm usable device metadata and reachable LAN devices, then retry. Cache persistence must succeed. |
| Local device unavailable | Check actual device power, network reachability from HA, isolation/firewall rules and changed IP or key. Cached metadata does not establish availability. |
| Hybrid still accesses cloud | Expected: Hybrid performs periodic cloud refresh and confirmed LAN-failure fallback. LAN-only is the offline operating mode after initialization. |
| Cloud-only slow or rate-limited | Check internet/provider status and choose a longer configured polling interval. Effective polling can slow during rate limiting. |
| Command failed or state uncertain | Check actual device output and HA state before retrying. Do not blindly repeat an uncertain write. |
| Missing Tuya presets | Explicitly refresh the device catalog in Hybrid or Cloud-only; LAN-only uses existing cache. Do not delete the cache to force refresh. |
| OEM moods/flags missing | Verify backend version and confirmed device profile with compatible DP25 schema. OEM support is not universal. |
| Missing user scenes or scene storage unavailable | Check correct config entry, logs and backup. Avoid deleting/recreating the entry or editing storage. |
| Scene management denied | Verify HA control permissions for all known lights in the entry, or use an administrator account where appropriate. |
| Wrong or generic active scene name | Identical payloads may be ambiguous after restart/external activation. Runtime identity tracking is not persistent. |
| Scene colours/timing differ from preview | Preview is illustrative; physical firmware behaviour and channel mixing vary. |
| Stale configuration labels | Reload browser/app after backend restart; clear site cache if required. |

## Reporting a problem

Use [GitHub issues](https://github.com/ksandig/hass-ledvance/issues). Include reproducible steps, expected and actual behaviour, HA/integration versions, mode, device model, and a short relevant redacted log excerpt. Explain whether native HA controls work independently of the companion card. Never upload complete config entries, device caches, credentials, local keys, tokens, private device IDs or unredacted IP/name information. If enabling integration debug logging, disable it after reproducing the issue and review the log locally before sharing.

If a recent update caused the problem, follow the [rollback instructions](installation.md#rollback) rather than deleting persistent data.

## Companion card stale build

If native controls work but the card logs an older version, verify the installed frontend file and the actual registered resource URL separately. See the [companion troubleshooting guide](https://github.com/ksandig/lovelace-ledvance-lights/blob/main/docs/troubleshooting.md) and [candidate incident report](e2c9b5-release-candidate.md). Do not recreate the backend entry to resolve a browser cache issue.

## Duplicate companion card resources (0.5.3 and later)

Uninstall the standalone card through HACS, or remove its manually configured module resource in dashboard settings (or YAML). Keep the current bundled module and refresh the browser. The integration does not adopt, update or delete existing unowned resources, including old 0.5.2 entries. If an unowned bundled URL is stale, update it manually to the current URL documented in [resource ownership](e2e-resource-ownership.md). Do not edit storage directly.
