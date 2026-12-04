# E2c.9b.5 — Marketplace preparation candidate 0.5.1

Approved scope E2c.9b.5a–c: versions backend 0.5.1, documentation only apart from version metadata. No merge, tag or release. Previous E2c.9b.4a revisions backend 5ca9f6dc5bba8d316dd5238073a1d780db28d105, frontend 2448643baa41ddd9f9868685f20116ae0832d86c: 11/11 workflows passed; [technical and visual report](e2c9b4-technical-acceptance.md).

Acceptance gates: 7 backend and 4 frontend workflows, HACS 10/10 and 8/8, zero BRAND_IMAGES warnings, unchanged dependencies and production sources, SHA256/CRC and source revision of independently downloaded candidate archives. Backend 35 files, only manifest version difference versus previous Marketplace candidate. Frontend two reproducible builds, only embedded version/revision differences permitted versus prior reference. Actual evidence must be tied to the tested revision; no results presumed.

Practical R01–R16 subsequently passed; see the dated results below. Final release candidate verification remains separate. Published 0.5.0 / 0.1.0 remain the production releases. Exact live catalog/Core-domain checks remain open before catalog submission. Separate merge/publication approval required.

## E2c.9b.5b–d — accepted test baseline

Backend 4d9203758023bff9a7e449d163d315c5626631d4; frontend 5210583a4ab4be6448150d3f6c8379ed05f0b185. CI 11/11 passed.

hass-ledvance: [47291854504](https://github.com/ksandig/hass-ledvance/actions/runs/47291854504), [47291854349](https://github.com/ksandig/hass-ledvance/actions/runs/47291854349), [47291854333](https://github.com/ksandig/hass-ledvance/actions/runs/47291854333), [47291854340](https://github.com/ksandig/hass-ledvance/actions/runs/47291854340), [47291854268](https://github.com/ksandig/hass-ledvance/actions/runs/47291854268), [47291854380](https://github.com/ksandig/hass-ledvance/actions/runs/47291854380), [47291854272](https://github.com/ksandig/hass-ledvance/actions/runs/47291854272)

lovelace-ledvance-lights: [47291952142](https://github.com/ksandig/lovelace-ledvance-lights/actions/runs/47291952142), [47291952225](https://github.com/ksandig/lovelace-ledvance-lights/actions/runs/47291952225), [47291952130](https://github.com/ksandig/lovelace-ledvance-lights/actions/runs/47291952130), [47291952132](https://github.com/ksandig/lovelace-ledvance-lights/actions/runs/47291952132)

Operator-reported practical acceptance on 2026-12-04: initially 15/16, R10 NOK; targeted retest successful, final 16/16, zero NOK/deferred/open.

| ID | Check | Result |
| --- | --- | --- |
| R01 | Full backup and previous installation files secured | OK |
| R02 | Candidate revisions and checksums confirmed | OK |
| R03 | Backend installed and HA restarted | OK |
| R04 | Backend version 0.5.1 confirmed | OK |
| R05 | Existing configuration and entities unchanged | OK |
| R06 | User scenes and OEM catalog retained | OK |
| R07 | Native light and scene control successful | OK |
| R08 | Normal and high-resolution branding correct | OK |
| R09 | Frontend installed and browser reloaded | OK |
| R10 | Frontend version and revision confirmed after cache invalidation | OK |
| R11 | Existing card configuration and resources unchanged | OK |
| R12 | White, colour and scene control successful | OK |
| R13 | Basic and Advanced editors working | OK |
| R14 | README button positions correct | OK |
| R15 | No new relevant HA or browser errors | OK |
| R16 | Rollback files retained | OK |

### R10 incident and resolution

The installed JS SHA256 was 3217e70f9bedf08d2fb6b8039c04527920dbe367eb0d0601f1e156ea364d4a12. Initially the console showed 0.1.0 / fbb4f84. The actual registered URL was /local/community/lovelace-ledvance-lights/lovelace-ledvance-lights.js, automatically created by Marketplace on HA 2026.12.0 according to the operator. A fresh no-store fetch of this actual path returned 0.1.1 / 5210583, while the regular module still logged 0.1.0. No .gz file was present when the directory was inspected; stale gzip was not established as the cause. Browser cache invalidation using DevTools/network cache bypass and/or a fresh resource query parameter resolved the issue, as confirmed by the operator; exact successful substep not specified. No source change required. Preserve the manager-selected resource URL, do not duplicate or force a route change.

## E2c.9b.5e finalization

Documentation-only finalization authorized; no version change, merge, tag or release. Final CI and independent package verification must refer to the final commit, not this earlier practical baseline. Published 0.5.0 / 0.1.0 remain current until separate authorization. After publication test managed updates and exact loaded build; live catalog/Core-domain checks remain required before catalog submission.
