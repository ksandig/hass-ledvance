# E2c.9b.4 — Technical acceptance (2026-12-04)

Tested backend 33d9960705d5fa5438ce4609ee15a42494eeff26 and frontend 089b2fe4ac3f4a74f9fe2be4282831df630941ed. All 11 workflows completed successfully.

| Workflow | Run | Result |
| --- | --- | --- |
| Tests | [47235886181](https://github.com/ksandig/hass-ledvance/actions/runs/47235886181) | PASS |
| Hassfest | [47235886284](https://github.com/ksandig/hass-ledvance/actions/runs/47235886284) | PASS |
| HACS | [47235886174](https://github.com/ksandig/hass-ledvance/actions/runs/47235886174) | PASS |
| Scene unit tests | [47235886206](https://github.com/ksandig/hass-ledvance/actions/runs/47235886206) | PASS |
| Minimum HA | [47235886240](https://github.com/ksandig/hass-ledvance/actions/runs/47235886240) | PASS |
| HA 2026.12 | [47235886283](https://github.com/ksandig/hass-ledvance/actions/runs/47235886283) | PASS |
| Backend candidate | [47235886335](https://github.com/ksandig/hass-ledvance/actions/runs/47235886335) | PASS |
| Frontend CI | [47235891573](https://github.com/ksandig/lovelace-ledvance-lights/actions/runs/47235891573) | PASS |
| HACS | [47235891580](https://github.com/ksandig/lovelace-ledvance-lights/actions/runs/47235891580) | PASS |
| Reproducibility | [47235891460](https://github.com/ksandig/lovelace-ledvance-lights/actions/runs/47235891460) | PASS |
| Frontend candidate | [47235891487](https://github.com/ksandig/lovelace-ledvance-lights/actions/runs/47235891487) | PASS |

Hassfest full 211-line log: brand_images validation executed; zero BRAND_IMAGES warnings, so the catalog workflow's additional grep condition is satisfied on this run. CONFIG_SCHEMA warning remains. HACS backend 10/10 (missing categories warning), frontend 8/8 including images. Reference and HA 2026.12 tests 219 passed, 173 subtests; minimum HA 219 passed; frontend 124 passed in 11 files. Existing Node 20 and HA 2026.12 upstream warnings remain. No checks suppressed.

## Independent candidate audit
Downloaded Actions artifacts 15788652362 and 15788317326. Local SHA-256, CRC, source-revision and internal checksum checks passed. Backend outer SHA256 84c64b7d081cb428b4770f89a7634edceb79bad48dd9f34b2a5eb7edc5ccb651; inner ZIP 112746 bytes, SHA256 1691346efd842de87eab1259c5b4e442b51099605682f7079b87bca84cfd40e7, 35 files. Compared against local 0.5.0 reference ZIP: only logo.png changed and logo@2x.png added; other 33 files identical. Brand blob hashes match expected repository objects. Frontend outer SHA256 1227937f780e30d9dc90736cbf512aa8827130eac6917191e588f0594ab91582; JS 120451 bytes, SHA256 7c53a48f55168b12c55ebfaf9c23dfe64189a77b03598c900663fc093bbdad13. CI two builds byte-identical; local comparison with 0.1.0 reference JS after replacing embedded revision is byte-identical. These are development artifacts, not releases. Independent public release re-download is not certified by this candidate audit.

## Source and README audit
Full Git blob comparison to main: backend 7 changed/new files (README, ROADMAP, installation, two acceptance docs, two brand files); frontend 5 (same documentation only). All original screenshots and runtime code, tests, workflows, manifests and dependencies unchanged. Main and release tag revisions unchanged. Both README exclusion blocks balanced; no missing relative file targets; backup and migration warnings visible in simulated exclusion-stripped text; frontend four original images remain visible. My Home Assistant hrefs have expected owner, repository and category. Actual rendered GitHub/Marketplace views and end-to-end redirect behavior not independently exercised. Frontend resource registration guidance remains in linked installation guide; no duplicate warning visible.

## Open practical and external checks
- Inspect GitHub branch README rendering, four image tiles and links.
- Test both My Home Assistant buttons on the actual HA instance without changing installations.
- Verify Marketplace rendering with the new README (current published releases may still display old content; defer until suitable preview/release).
- Repeat exact live catalog and next Core domain endpoint checks before submission.
- Independently verify downloaded public release assets if required; prior practical HACS acceptance 20/20 remains valid for current releases only.
- Version bump, final candidate validation, merge, release and catalog submission require separate approval.

This report is documentation only; adding it creates a new revision and may trigger CI again. The package audit and run links above apply to the explicitly identified tested revisions, not a subsequent report commit. No functional change, version bump, merge, tag or release.

## Operator-reported visual acceptance — 2026-12-04

7/7 OK; 0 NOK, 0 deferred, 0 open. Project lead confirmed the following on the pre-layout-adjustment Marketplace branches:

| ID | Check | Result |
| --- | --- | --- |
| V01 | Backend README renders correctly on GitHub | OK |
| V02 | Frontend README renders correctly on GitHub | OK |
| V03 | Four screenshots visible and sensibly arranged | OK |
| V04 | Backend installation button opens correct repository in HA | OK |
| V05 | Frontend installation button opens correct repository in HA | OK |
| V06 | Marketplace README renders correctly | OK |
| V07 | Brand icon and logo render correctly in HA | OK |

Observation: consider moving the Marketplace link button directly below the status badges; otherwise looks good. E2c.9b.4a explicitly approved: both README buttons moved below badges inside the same exclusion block. No change to button URLs or Marketplace-visible content. Visual results above are operator-reported, not an independent browser inspection; final layout recheck remains appropriate. Exact live catalog/Core endpoint checks and independent public-release re-download remain open. No version bump, merge, tag or release authorized.
