# E2c.8e — Practical installation, migration and rollback acceptance

Approved by project lead on 2026-12-03. Backend version bump to 0.5.0 authorized; frontend remains 0.1.0. No merge, tag or release authorized. Do not update HA Core or accept HACS updates until the corresponding test stage. Existing E2c.7 and F13 acceptance remains valid.

## Sequence
1. E2c.8e.1: plan approved.
2. E2c.8e.2: version backend, reconcile current documentation, generate candidates from exact final feature heads, verify CI, source revisions, SHA-256, installed contents and OEM fingerprint. Frontend HACS failure remains an explicit publication gate.
3. E2c.8e.3: record actual HA installation type, version, HACS version, installed backend source/version and frontend build; make verified recoverable off-host backup and retain exact old code/resource/YAML. Record config-entry identity, entity IDs, assignments, scene IDs/names/payload fingerprints and relevant automations locally; no secrets in reports.
4. E2c.8e.4: stop Core, replace backend directory completely, start Core, verify existing entry and state without reauthentication or deleting storage.
5. E2c.8e.5: install verified JS in /config/www/community/lovelace-ledvance-lights/ and replace old resource with /local/community/lovelace-ledvance-lights/lovelace-ledvance-lights.js as module. Exactly one registration; retain old file off-path. Dashboard YAML unchanged. Verify console revision.
6. E2c.8e.6: focused smoke tests, modes, permissions, restart persistence and save without activation.
7. E2c.8e.7: restore old frontend resource/build and exact old backend code (Core stopped for backend replacement); verify old pair and data, reinstall candidate pair and verify again. Full backup restore, clean install, upstream repository migration and uninstall preferably on isolated test instance; if not performed, record deferred, never claim passed.
8. E2c.8e.8: real screenshots, redact private data, document results and prepare durable public links; regenerate candidates if source changes.
9. E2c.8e.9: additional HA Core 2026.12.0 upgrade test before release approval. Project lead deliberately retained existing Core version. First review actual release notes/breaking changes and validate automated compatibility in a separate test environment where feasible; do not silently replace the existing reference or minimum CI environments. Back up again, record baseline, upgrade Core only with candidate versions unchanged, verify integration setup, entities, permissions, scenes, all modes and frontend behavior. Record actual installed version and regressions. If failure, use supported HA recovery; avoid simultaneous component upgrades. No claim of 2026.12 compatibility until verified.

## Practical checklist (91 items)

| Group | Checks |
| --- | --- |
| T01 (10) | HA version/type; HACS version/source; backend version; frontend build; complete HA backup; off-host backup; old backend directory; old JS; resource URL/YAML; config-entry/entities/scenes/automations baseline |
| T02 (9) | backend 0.5.0; frontend 0.1.0; backend revision; frontend revision; backend SHA-256; frontend SHA-256; complete backend package; OEM fingerprint; frontend identity/licenses |
| T03 (9) | stop Core; old code outside component directory; complete candidate installed; Core starts; entry loads without login; backend version; no new startup errors; operating mode retained; old card works |
| T04 (12) | config-entry identity; device inventory; entity IDs; device/area associations; usable cache; user scene IDs; names; payloads; cached Tuya catalog; 145 OEM scenes on reference profile; automations reviewed; effect-text comparisons and legacy aliases |
| T05 (10) | new JS path; old resource replaced; one registration; module type; full browser reload; build revision; console errors; unchanged YAML; entity association; existing card loads |
| T06 (16) | power; white/temp; colour/brightness; independent stored settings; static; dynamic; OEM mood; flag; user scene; Basic save; Advanced/DP25; save no activation; remove disposable scene/restore light; Hybrid; LAN-only/offline restart; Cloud-only/restore original mode |
| T07 (6) | non-admin control; read-only no writes; management permissions; restart persistence; backend logs; frontend console |
| T08 (13) | old JS; old resource; old build; old backend code; restart; old version; entry/entity identity; user scenes; old pair smoke; reinstall backend; reinstall frontend; final versions/build; persistence/smoke |
| T09 (6) | screenshots: white, colour, library, flags, Basic, Advanced |

Record each item OK/NOK/Deferred/Open with evidence; only performed checks can pass. HA upgrade is an additional separate test group, not part of the 91-item count.

## Stop criteria

Stop for entry/entity/scene loss, changed existing payloads, failed startup, unauthorized writes, unexpected automatic cloud access in LAN-only, unexplained checksum/version mismatch, or save causing activation. Never delete config entries or edit live .storage as a repair. Keep unaffected automations safe; restore original mode/light state. Use [installation](installation.md) for rollback details.

## Release gates

Manual candidate testing does not validate HACS frontend download. Official HACS frontend validation and actual managed download remain deferred until matching authorized publication. Stable cross-repository public links, final candidates and explicit E2c.8f approval required. No official HACS catalog submission authorized.
