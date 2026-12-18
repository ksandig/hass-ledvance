# E2e.B — Practical acceptance, 0.5.3 RC01

Date: 2026-12-18. Tested candidate commit `186b0b85b411483ea81afad8ec91b1aeafaefea9`, based on 0.5.2. Internal PR #11. Operator-reported practical results on the existing reference HA installation; not independently executed by the assistant.

## Automated evidence

All seven candidate workflows completed successfully: HACS Validation (50257832632), Hassfest (50257832614), Tests (50257832626), Scene unit tests (50257832604), minimum HA compatibility (50257832688), HA 2026.12 compatibility (50257832665), Backend release candidate (50257832599). Links: https://github.com/ksandig/hass-ledvance/actions/runs/50257832599 and the corresponding run IDs. Artifact 17208383625, backend-release-candidate, 131347 bytes; GitHub-reported outer digest sha256:d80e1aff21c3e7a8ff8b4f4f783dc83e05d8d72222b9328172ec9cf8a33d7d80. Operator confirmed source revision and inner checksum. The existing package test validates the unchanged bundled 0.1.1 asset.

## Practical results

| Group | Passed | Evidence |
| --- | ---: | --- |
| B01 | 27/27 | Baseline, backup, candidate verification, upgrade, existing unowned resource retained without adoption |
| B02 | 19/19 | Three simulated legacy paths and unrelated resource preserved across reloads; byte comparison and warning behavior |
| B03 | 10/10 | Manually changed unowned bundled URL preserved; no ownership adoption; restored URL |
| B04 | 20/20 | Real Marketplace standalone 0.1.1 installation, resource preservation and manager-driven removal |
| B05 | 18/18 | Fresh resource registration, matching persistent ID/URL/module, reload idempotence |
| B06 | 19/19 | Core restart, byte-identical stores, protection of manually modified owned URL and restoration |
| B07 | 36/36 | Native controls, card, OEM moods/flags, user scenes, both editors, logs and storage |
| B08 | 19/19 | Backup, control resources and snapshots, cleanup; destructive test deferred |
| B09 | 27/27 | Code rollback to 0.5.2 and reinstall of RC01; existing config and stores retained |
| B10 | 16/16 | Final clean installation state, functional and storage integrity checks |
| Total | 211/211 | Zero reported failures in executed checks |

Two additional practical scenarios deferred: actual deletion of final production config entry and subsequent fresh installation. Counting these separately gives 211 passed, 2 deferred, 0 failed (213 planned/executed-or-deferred checks). Automated tests cover resource removal and preservation, not a substitute for live full account removal. Multiple-account lifecycle and storage failure behavior were not independently exercised in the live environment; current-mode functional regression only. Full backup restore not performed. No claim of exhaustive A01–A16 coverage.

During B04 the operator initially selected the backend uninstall entry and cancelled before any deletion. Correct standalone entry subsequently uninstalled normally; no Marketplace defect established. Spook warnings for intentionally absent test resources were expected and cleared after cleanup. Operator supplied screenshots showing persistent ownership ID matching resource ID and URL, and confirmed byte comparisons and final checks. No private identifiers included here.

## Decision gate

E2e.B practical checks complete with the stated exclusions. Final state: RC01 0.5.3, bundled 0.1.1, standalone removed, one bundled resource, original configuration retained. E2e.C merge/release and E2e.D HACS reply/re-review require separate project lead authorization. No production code change in this report commit. Final CI on the actual merge/release revision remains required.
