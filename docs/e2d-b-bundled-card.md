# E2d.B — Bundled dashboard card

Maintainer requirement: https://github.com/hacs/default/pull/15608#pullrequestreview-6327736770.
Historical 0.5.2 implementation and acceptance record. For 0.5.3 and later, follow [resource ownership and migration](e2e-resource-ownership.md) instead of the automatic legacy migration described below. Frontend development remains in ksandig/lovelace-ledvance-lights.

## Provenance and packaging

The tracked www/lovelace-ledvance-lights.js is the published 0.1.1 asset, 120451 bytes, SHA-256 dea278671cbfabb1b71bb616f82268ff5b8a80cb4008edc78009536d04b7d3f8. Import commit 82ca658; import and existing seven CI workflows passed. Original artifact includes dependency license notices. The temporary write-enabled import workflow is removed. No runtime download or build. Isolated installation checks verify exact bytes. Update asset, digest and package check together for subsequent versions.

## Historical resource lifecycle (0.5.2 only)

The HTTP route /hass_ledvance/lovelace-ledvance-lights.js serves only the exact bundled file without long-lived cache headers. The version query derives from the asset digest. Storage-managed dashboards get one module registration per HA instance, not per account. Known previous /hacsfiles/lovelace-ledvance-lights/, /local/community/lovelace-ledvance-lights/ and /local/ paths are migrated, retaining one resource ID and deleting duplicate known paths. External and unknown URLs are untouched. Card YAML type custom:ledvance-lights-card and entity/scene data remain unchanged.

YAML-managed resources are never rewritten: replace the old card URL with /hass_ledvance/lovelace-ledvance-lights.js?v=dea278671cbfabb1 as type module. Remove any additional registrations for the old card manually. Custom nonstandard paths also require manual review. Headless systems continue without dashboard registration. Reloads/unloads retain the shared resource; permanent removal of the last integration account removes the bundled resource. Static route persists until HA restart. Resource registration failure is logged and does not disable native device control.

## Historical migration and rollback (0.5.2 only)

Back up HA first, including existing dashboard resources, card configuration and the standalone 0.1.1 asset. Upgrade backend, restart, verify exactly one bundled resource and refresh the browser. HACS/Marketplace may still track the old standalone repository; remove that download only after confirming the bundled card works, checking resource registration again afterwards. No automatic deletion of external files or HACS configuration. Do not separately update the legacy plugin thereafter. For rollback restore the previous backend and the original standalone module URL/file (remove bundled resource), or restore the pre-update backup. YAML users manage registration themselves.

## Original practical acceptance plan

B-P01 fresh storage setup; B-P02 migrate each legacy path and duplicate paths; B-P03 preserve unrelated resources and dashboard YAML; B-P04 reload/restart and multiple accounts; B-P05 YAML/headless behavior; B-P06 HTTP module served and browser loads correct build; B-P07 white/colour/scene and both editors; B-P08 remove legacy standalone install; B-P09 last account removal and rollback; B-P10 compare packaged asset hash. Automated tests are not physical/browser acceptance. See the [E2d.C report](e2d-c-practical-acceptance.md) for executed checks and deferred cases.
