# B03 practical acceptance — 2026-12-03

Tested backend commit b9bd42be4ecca20c56c6f8803850be6c85f6362e. CI: all four workflows passed; 211 tests and 169 subtests, including 61 standalone scene tests.

Project lead reported T01 6/6, T02 3/3 (including 14/14 console checks), T03 6/6, T05 6/6 across all three modes, T06 7/7. T04 initially open. Log evidence confirms command, ACK and LAN readback equality for OEM headers 07, FF, 01, 24 and 28 (first confirmation attempt). T04 payload checks for Zauberwald, Germany, distinct Ocean Wave payloads and static Read documented as passed. Read retained original A/B 14/13; no firmware normalization observed in this test. Log alone does not establish HA effect attribute identity or rule out header-only misidentification in a practical test.

Total 32/34 passed, zero failures/deferred, two open: selected native HA effect identity and same-header/different-payload negative check. Carry both into B03a.

## B03a naming contract

Native effect names use HA system language (German or English fallback); request language controls OEM display labels only. English: custom - NAME, Tuya - NAME, OEM - scene - NAME, OEM - flag - NAME. German: Eigene - NAME, Tuya - NAME, OEM - Szene - NAME, OEM - Flagge - NAME. Tuya labels retain cached cloud names; user labels unchanged. Duplicate OEM names receive deterministic numbered suffixes; other conflicts use ID suffixes. Canonical display names are distinct from accepted command aliases. Old 0.4.2/B02 names and both supported language variants are accepted for current entries when unambiguous. Reserved mode names remain reserved. No aliases added to effect_list. Existing automations comparing the effect attribute as text need updating; use stable scene_id with hass_ledvance.apply_scene for language-independent commands. Alias mappings are derived from the current catalog, not historical deleted or renamed scenes. No data migration or transport changes. Practical compatibility with HA service dispatch and two residual identity checks remain pending.

No merge or release authorized.
