# E2e — Dashboard resource ownership (0.5.3 candidate)

Maintainer review: https://github.com/hacs/default/pull/15608#pullrequestreview-6401605463. Baseline 0.5.2, main 783d21eacd20863c0114e769ef7065361866b4a7. E2e.A approved 2026-12-18. Candidate only.

## Contract

The integration serves the unchanged 0.1.1 module at `/hass_ledvance/lovelace-ledvance-lights.js?v=dea278671cbfabb1`. Legacy paths are read only for a once-per-runtime warning; no mutation or adoption. A single shared HA Store records the ID and exact last-written URL of a newly created module. Only an exact ID/URL/module match authorizes updates or deletion. A missing, invalid or unreadable record is not proof of ownership. A resource altered by the user is protected. Existing 0.5.2 entries have no proof of creation and are never adopted. Storage failure after creation or update can leave an unowned entry; manual correction is safer than deleting it. YAML and unrelated resources are untouched. Static route and setup locking remain unchanged. No changes to scene API, devices, credentials or card asset.

## Migration

Back up first. Uninstall the standalone card through HACS before upgrade, or remove the old manual resource through dashboard settings/YAML. Keep existing card instances and integration entries. Upgrade and restart. In storage mode verify the bundled module; in YAML mode configure its current URL manually as type module. Refresh browser and verify native and card controls. If old and bundled modules coexist, remove the old registrations using their original manager. For existing 0.5.2 bundled entries, manually update stale URLs when needed; no automatic adoption. On final uninstall, unowned resources remain and can be removed manually. Rollback to 0.5.2 restores its old resource migration behaviour; use a backup to recover original resources if needed.

## Acceptance gates

A: fresh setup, all legacy paths and mixed foreign resources unchanged, repeat setup, shared account lifecycle, stored ownership and URL update, manual changes and unowned entries, missing/invalid ownership, YAML/headless, removal, package digest, full regression CI. B: controlled live upgrade from 0.5.2, fresh registration, legacy preservation including HACS, manual cleanup, reload/restart, card and both editors, removal/reinstall, rollback, logs/browser. C: merge and publish only after separate project lead approval. D: reply and re-request review after publication. No CI or live results claimed yet.

## Candidate results (2026-12-18)

RC01 passed all seven CI workflows and 211/211 executed practical checks, with two destructive scenarios deferred. See [E2e.B acceptance report](e2e-b-practical-acceptance.md) for evidence and limitations. Merge and publication remain gated.
