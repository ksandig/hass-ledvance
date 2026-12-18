# Roadmap

## Architecture principles

- Local first: prefer LAN communication.
- Cloud optional: no automatic cloud access in LAN-only mode after initialization.
- Device native: expose supported device features, including native countdown where supported.
- Application agnostic: application-specific automations belong in Home Assistant, not this integration.
- YAGNI: avoid features without a concrete use case.

## Milestones

- E1a/E1b: local communication and operating modes; released in 0.2.0.
- E1c: cloud MQTT feasibility research archived; no production MQTT implementation.
- E2: explicit device synchronization; released in 0.3.0.
- F: native scenes and effects.
- G: sauna timer moved to a separate Home Assistant automation project.
- H: documentation.

## OEM catalog research (2026-12-02)

- Backend 0.4.2 scene identity fix is the baseline; no functional change in this documentation branch.
- E2c.5b flags and proposed E2c.5d OEM moods: research handoff in [docs/oem-catalog-research.md](docs/oem-catalog-research.md). Verify source/readback evidence and redistribution permissions before implementing a device-capability-aware immutable catalog.
- Coordinate catalog API and compatibility with lovelace-ledvance-lights after E2c.6d editor consolidation; separate approval for implementation and release.

- B01 accepted; normalized 145-entry DE/EN catalog approved for repository inclusion by the project lead on 2026-12-03. B02 data resource and production-codec regression tests added; runtime integration and confirmed product profile completed in B02. See the research handoff for provenance and evidence limits. No merge or release authorized.

- B02: bundled immutable catalog loader, explicit product-ID allowlist plus DP mapping, native effects preserving existing names, shared service resolver and opt-in API-v1 list implemented. Initial B02 implementation CI passed all four workflows. Neonflex 3 m product ID 3auxeyb8jspjtof8 confirmed by project lead from HA device cache; device type and OEM profile mappings centralized in const.py. Product ID alone does not bypass schema and DP checks. Updated CI passed 4/4 workflows (211 tests, 169 subtests; 61 standalone scene tests).

- B03 and B03a accepted: 34/34 and 18/18 practical checks, zero failures/open; 16/16 browser checks in each of all three modes. Final CI 4/4, 216 tests + 169 subtests, 65 standalone scene tests at f6b0627. See [acceptance report](docs/b03-acceptance.md). Proceed to frontend prototype 015; no merge or release.

## F13 scene block count

- Removed the advisory block-count issue from default scene validation. The explicit device-specific `max_blocks` option still enforces a supplied limit.
- Scene decode, encode and storage retain all DP25 blocks. The card warns only on DP25 import above eight blocks. See the [F13 report](https://github.com/ksandig/lovelace-ledvance-lights/blob/af5775ae1b6257bd9561e82d6bc048c392a1298b/docs/f13-colour-block-warning.md).

## E2c.8b build and test environment

- E2c.8b: completed and technically validated 2026-12-03. Reproducible frontend JS (two independent runners, identical SHA-256 and bytewise comparison), fixed Node/npm and lockfile, deterministic build identity, fixed backend Python test constraints; all validation workflows passed. See [E2c.8b report](docs/e2c8b-reproducible-build.md). E2c.8c packaging subsequently completed; see acceptance below. No merge or release.

## E2c.8c packaging

- E2c.8c.4 completed: isolated installed package validated, HA minimum 2025.8.0 confirmed by all 219 tests; modern CI 219 tests + 173 subtests, 66 standalone tests, all five workflows passed. See [backend package report](docs/e2c8c-backend-package.md). Candidate artifacts subsequently validated; see E2c.8c acceptance below. No merge or release.

- E2c.8c: technical packaging preparation complete (2026-12-03); both candidate workflows and independently verified artifacts passed. Official frontend HACS validation remains deferred until a matching published release asset exists. See [packaging acceptance](docs/e2c8c-packaging-acceptance.md). Next E2c.8d documentation, subject to project lead approval. No merge, release, tag or product version bump.

## E2c.8d documentation

- E2c.8d.1–7 implemented and statically reviewed on both feature branches, 2026-12-03. See [documentation acceptance](docs/e2c8d-documentation-acceptance.md). Four review findings corrected; 96 current document file links checked, no missing targets. Final correction/documentation CI pending verification. Practical installation/migration/rollback, screenshots and stable public links remain release-preparation gates. Next E2c.8e, subject to project lead approval. No merge, tag, release or version bump.

## E2c.8e practical acceptance

- E2c.8d final CI verified (backend 6/6, frontend 3/4 with known HACS publication caveat). Closed. E2c.8e approved, including backend version 0.5.0 and additional HA Core 2026.12.0 upgrade test. See [acceptance plan](docs/e2c8e-acceptance-plan.md). Candidate preparation started; no practical tests yet. No merge, tag or release authorized.

- E2c.8e.2 candidate acceptance complete: [report](docs/e2c8e-candidate-acceptance.md). E2c.8e.3–8 practical checks: 90/91 including collective T01 backup confirmation; read-only live test deferred, no reported failures. Manual installation/persistence/code rollback and reinstallation passed; eight original screenshots inspected, all eight PNGs uploaded and Git blob IDs verified. See [practical acceptance](docs/e2c8e-practical-acceptance.md). E2c.8e.9 [HA 2026.12.0 upgrade acceptance](docs/e2c8e-ha-upgrade.md) started; automated and live upgrade tests subsequently passed (219 tests + 173 subtests; 16/16 practical checks). Historical upstream-to-independent-repository 0.1.0 migration confirmed; direct upstream-to-0.5.0 migration, full restore, clean installation, uninstall and HACS frontend download remain unverified. No merge, tag or release.

- E2c.8e.10 started with project lead approval. E2c.8e.9a automated acceptance passed (7/7 backend workflows); E2c.8e.9b practical HA Core 2026.11.3 to 2026.12.0 upgrade passed 16/16, combined 106/107 with one deferred restricted-user live check. Eight original screenshot blobs verified. External HA Testbench reviewed; no expansion planned. Final candidate CI and artifact inspection pending; publication requires separate approval.

## E2c.8f publication

- Project lead authorized publication of backend 0.5.0 followed by frontend 0.1.0. E2c.8e.10 technical candidate acceptance recorded in [final report](docs/e2c8e-final-candidate-acceptance.md). Release-ready documentation is being finalized; publication is confirmed only by the actual GitHub Release. Official HACS installation acceptance remains a separate post-publication gate. No production code change.

## E2c.9 Marketplace

- E2c.9a preflight and E2c.9b.1 planning completed. E2c.9b.2/3 approved: branding and documentation only on feature/e2c9-marketplace. See [readiness report](docs/e2c9-marketplace-readiness.md). E2c.8f practical HACS acceptance 20/20 recorded in [publication acceptance](docs/e2c8f-publication-acceptance.md). CI and visual acceptance pending. No version bump, merge, tag, release or catalog submission authorized.

- E2c.9b.4a: final CI 11/11 on backend 5ca9f6d and frontend 2448643; visual acceptance 7/7 operator-reported before button repositioning. E2c.9b.5a–c approved for 0.5.1, Marketplace preparation only. See [candidate plan](docs/e2c9b5-release-candidate.md). No merge, tag, release or catalog submission authorized.

- E2c.9b.5d: operator-reported R01–R16 passed after R10 cache troubleshooting. E2c.9b.5e documentation finalization approved; final CI and package checks required before separate publication approval. See [candidate report](docs/e2c9b5-release-candidate.md).

## E2e — Dashboard resource ownership

- E2e.A approved 2026-12-18; candidate implementation and tests on fix/e2e-resource-ownership. See [E2e plan](docs/e2e-resource-ownership.md). CI and practical acceptance pending; no merge or release authorized.

- E2e.B: RC01 candidate CI 7/7, operator-reported practical checks 211/211, two destructive scenarios deferred. See [acceptance report](docs/e2e-b-practical-acceptance.md). E2e.C requires separate approval; no merge or release.
