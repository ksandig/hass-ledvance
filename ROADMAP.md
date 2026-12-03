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
- E2: explicit device synchronization; 0.3.0 release candidate in validation.
- F: native scenes and effects.
- G: sauna timer moved to a separate Home Assistant automation project.
- H: documentation.

## OEM catalog research (2026-12-02)

- Backend 0.4.2 scene identity fix is the baseline; no functional change in this documentation branch.
- E2c.5b flags and proposed E2c.5d OEM moods: research handoff in [docs/oem-catalog-research.md](docs/oem-catalog-research.md). Verify source/readback evidence and redistribution permissions before implementing a device-capability-aware immutable catalog.
- Coordinate catalog API and compatibility with lovelace-ledvance-lights after E2c.6d editor consolidation; separate approval for implementation and release.

- B01 accepted; normalized 145-entry DE/EN catalog approved for repository inclusion by the project lead on 2026-12-03. B02 data resource and production-codec regression tests added; runtime integration and confirmed product profile remain pending. See the research handoff for provenance and evidence limits. No merge or release authorized.

- B02: bundled immutable catalog loader, explicit product-ID allowlist plus DP mapping, native effects preserving existing names, shared service resolver and opt-in API-v1 list implemented. Initial B02 implementation CI passed all four workflows. Neonflex 3 m product ID 3auxeyb8jspjtof8 confirmed by project lead from HA device cache; device type and OEM profile mappings centralized in const.py. Product ID alone does not bypass schema and DP checks. Updated CI passed 4/4 workflows (211 tests, 169 subtests; 61 standalone scene tests).

- B03: 32/34 practical checks passed, zero failures, two identity checks open. See [acceptance report](docs/b03-acceptance.md). B03a implements localized native effect naming and command aliases; CI and focused live acceptance pending.
