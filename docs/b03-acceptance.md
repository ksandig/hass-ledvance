# B03 practical acceptance — 2026-12-03

Tested backend commit b9bd42be4ecca20c56c6f8803850be6c85f6362e. CI: all four workflows passed; 211 tests and 169 subtests, including 61 standalone scene tests.

Project lead reported T01 6/6, T02 3/3 (including 14/14 console checks), T03 6/6, T05 6/6 across all three modes, T06 7/7. T04 initially open. Log evidence confirms command, ACK and LAN readback equality for OEM headers 07, FF, 01, 24 and 28 (first confirmation attempt). T04 payload checks for Zauberwald, Germany, distinct Ocean Wave payloads and static Read documented as passed. Read retained original A/B 14/13; no firmware normalization observed in this test. Log alone does not establish HA effect attribute identity or rule out header-only misidentification in a practical test.

Total 32/34 passed, zero failures/deferred, two open: selected native HA effect identity and same-header/different-payload negative check. Carry both into B03a.

## B03a naming contract

Native effect names use HA system language (German or English fallback); request language controls OEM display labels only. English: custom - NAME, Tuya - NAME, OEM - scene - NAME, OEM - flag - NAME. German: Eigene - NAME, Tuya - NAME, OEM - Szene - NAME, OEM - Flagge - NAME. Tuya labels retain cached cloud names; user labels unchanged. Duplicate OEM names receive deterministic numbered suffixes; other conflicts use ID suffixes. Canonical display names are distinct from accepted command aliases. Old 0.4.2/B02 names and both supported language variants are accepted for current entries when unambiguous. Reserved mode names remain reserved. No aliases added to effect_list. Existing automations comparing the effect attribute as text need updating; use stable scene_id with hass_ledvance.apply_scene for language-independent commands. Alias mappings are derived from the current catalog, not historical deleted or renamed scenes. No data migration or transport changes. Practical compatibility and both residual identity checks passed in B03a (see final acceptance below).

No merge or release authorized.

## Final acceptance — 2026-12-03

Project lead explicitly accepted B03 and B03a. Tested B03a commit f6b06270163d5916fd401a7697a55706929a77f2. Verified CI workflows: scene unit tests [52](https://github.com/ksandig/hass-ledvance/actions/runs/47083162978), HA tests [71](https://github.com/ksandig/hass-ledvance/actions/runs/47083162915), Hassfest [71](https://github.com/ksandig/hass-ledvance/actions/runs/47083162937), HACS [71](https://github.com/ksandig/hass-ledvance/actions/runs/47083163071), all successful. 216 tests and 169 subtests passed; 65 standalone scene tests (included in the overall test count). The previous failed CI was corrected by updating the stale coordinator test expectation only.

Reported live B03a checklist: T01 installation 3/3, T02 naming 6/6, T03 identity/compatibility 5/5, T04 regression 4/4; total 18/18, no failure/deferred/open. Browser console tests 16/16 in each of hybrid, LAN-only and cloud-only (48/48 reported). Legacy user and at least one Tuya effect command verified; no visible alias duplicates; old frontend 014 works; temporary test scene removed. Both outstanding B03 checks passed: selected effect matches HA attribute, same-header/different-payload does not misidentify OEM scene. Final B03 34/34, B03a 18/18, zero failures/open. These are project-lead live reports, not a second independent hardware run; overlapping browser checks are not added to the 52-item checklist count.

Proceed to frontend prototype 015 using this accepted API v1 backend; no merge or release. Earlier deferred eight-color optical playback and save-without-changing-physical-output checks remain separate. Existing automation state-text comparisons may need migration; tested command aliases retained.
