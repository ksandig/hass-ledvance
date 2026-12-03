# E2c.8d — Documentation acceptance

Date: 2026-12-03. Scope: documentation on both feature branches; no runtime changes, version bump, merge, tag or release.

## Baseline CI

- Backend b843d034839d9aa702678a747b243f06057fb4f6: all six workflows passed ([tests](https://github.com/ksandig/hass-ledvance/actions/runs/47191155221), [scene tests](https://github.com/ksandig/hass-ledvance/actions/runs/47191155486), [minimum HA](https://github.com/ksandig/hass-ledvance/actions/runs/47191155527), [Hassfest](https://github.com/ksandig/hass-ledvance/actions/runs/47191155292), [HACS](https://github.com/ksandig/hass-ledvance/actions/runs/47191155352), [candidate](https://github.com/ksandig/hass-ledvance/actions/runs/47191155385)).
- Frontend 67090c41045bd00eb68b4748c55bcf5b80dbea73: [CI](https://github.com/ksandig/lovelace-ledvance-lights/actions/runs/47191171028), [reproducibility](https://github.com/ksandig/lovelace-ledvance-lights/actions/runs/47191171081) and [candidate](https://github.com/ksandig/lovelace-ledvance-lights/actions/runs/47191171115) passed. [HACS](https://github.com/ksandig/lovelace-ledvance-lights/actions/runs/47191170794) still reports repository structure not compliant; no matching published bundle. No suppression.

## Review

Reviewed the 16 current user/developer documents (eight per repository), including README, changelog, configuration, scene engine/editor, compatibility, installation, troubleshooting and development guides. Historical acceptance reports retain their original scope. Compared relevant code and workflow definitions, including config regions/poll intervals, OEM profile and API v1, scene validation/permissions, editor preview and picker registration, packaging and build identity.

Corrected four findings:
- D01 frontend scene editor: fully dark RGB blocks without white output are black, not stored chromaticity (b3c040a).
- D02 frontend card picker: registered name LEDVANCE Lights (189bdda).
- D03 backend scene engine: distinguish HA system language for native effects from requested OEM display language, explain effect-state text compatibility (d7dda48).
- D04 backend installation: explicitly review effect attribute comparisons during update (48173a1).

Automated Markdown link-target review: 95 relative/cross-repository file links initially, 96 after corrections, zero missing targets. Checked against current Git trees and headings of reviewed documents where applicable. This is not a general HTTP crawl or a check of every historical report. Repository roots, issue pages and historical release links are distinct from the counted file links. Feature-branch cross-repository links currently resolve; switch to stable published targets before branch removal.

Versions verified: backend manifest 0.4.2, planned 0.5.0 Unreleased, hacs.json minimum HA 2025.8.0; frontend package and lockfile root versions 0.1.0, planned first 0.1.0 Unreleased, HACS filename lovelace-ledvance-lights.js. No release date assigned to planned releases. API v1, domain and card type unchanged.

## Remaining gates

Documentation implementation and static review complete; CI for the correction and acceptance commits remains to be verified. No practical migration, backup restore, HACS frontend download or rollback was performed during this documentation review. Actual screenshots from installed UI remain E2c.8e. Final version change, fresh approved candidates and stable public links must be coordinated before publication. E2c.8e practical acceptance and E2c.8f explicit publication approval remain separate. See [packaging acceptance](e2c8c-packaging-acceptance.md) and [installation](installation.md).

## Final CI closure — 2026-12-03

Backend 0d292a4: [tests](https://github.com/ksandig/hass-ledvance/actions/runs/47192640777), [scene tests](https://github.com/ksandig/hass-ledvance/actions/runs/47192640970), [minimum HA](https://github.com/ksandig/hass-ledvance/actions/runs/47192640727), [Hassfest](https://github.com/ksandig/hass-ledvance/actions/runs/47192641060), [HACS](https://github.com/ksandig/hass-ledvance/actions/runs/47192641216), [candidate](https://github.com/ksandig/hass-ledvance/actions/runs/47192641222): all passed. Frontend 87bd16a: [CI](https://github.com/ksandig/lovelace-ledvance-lights/actions/runs/47192654620), [reproducibility](https://github.com/ksandig/lovelace-ledvance-lights/actions/runs/47192654904), [candidate](https://github.com/ksandig/lovelace-ledvance-lights/actions/runs/47192655332) passed; [HACS](https://github.com/ksandig/lovelace-ledvance-lights/actions/runs/47192654773) confirmed known structure failure. E2c.8d closed with existing publication caveat. E2c.8e approved separately, including backend version bump. Historical baseline versions above are unchanged as evidence.
