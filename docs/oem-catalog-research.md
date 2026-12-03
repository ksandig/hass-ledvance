# OEM catalog research — 2026-12-02

Research handoff, not an implemented feature or release. Device under test: LEDVANCE SMART+ WiFi Neonflex 3 m, standard DP25 scene format. App version 2.1.49. Keep private logs, identifiers, extracted proprietary code and raw APK resources out of this repository. See the dated B01/B02 addendum for the approved normalized data resource.

## Evidence and outstanding verification

- Existing protocol: DP25 header byte followed by 13-byte blocks (A, B, transition, H, S, V, white brightness, white temperature; three bytes followed by five big-endian uint16 values). DP21 scene and DP20 on control activation. Flag examples Germany FF and France FD were previously measured; black is a zero-value block, RGB white uses S=0 rather than the white channels.
- Flag marathon: research report records 96 distinct flag payloads, plus earlier Germany reference; candidate OEM range FF–99 (103 entries), six pending readbacks F4, ED, E8, E2, D3, A5. Reported common A/B=75/75, jump transition and zero white channels. Names Namibia B9 and South Africa AF confirmed by project lead. Full extraction/count and byte-match claims require reproducible re-verification of the source archive and logs before implementation; do not treat this report as a verified fixture dataset.
- App screenshots show separate flag management, HSV blocks, global speed, no transition selector; project lead reports up to eight blocks. Germany editor order is reversed relative to list and wire sequence. Prior investigation reported embedded RN packages, defFlagList, country mapping, reverse operation and Flag_data/flagMode storage. These are source-analysis leads to reproduce, not redistributed code.
- Mood screenshots show 42 entries (4 static, 38 dynamic), including two distinct entries named Meereswelle. Full LAN inventory was reported as 42/42 after reset, with headers 00–03 and 06–2B; complete independent extraction and comparison still pending. Zauberwald reference header 07; earlier reading and work references header 01 and 02 with A/B 13/13. Prior research reported getDefMoodList and device-dependent panel variants; verify exact source, effective encoder and runtime selection. Do not equate generic Tuya scene catalog names or header-only matches with LEDVANCE OEM scenes.
- Evidence provenance: project lead's screenshots and debug sessions 2026-12-02; prior conversation research reports. Original archive/logs remain outside Git. This documentation commit does not rerun or certify the archive extraction or log analysis.

## Proposed architecture (approval needed before implementation)

A backend-owned immutable template catalog alongside existing Tuya and user scenes. Separate source-specific stable IDs from header, payload and localized display name; disambiguate native HA effect names. Existing identity safeguards must remain intact. Filter by device capabilities and supported wire format; do not assume all LEDVANCE models share the Neonflex catalog. Built-ins can be activated and copied but never directly edited/deleted; no reset or automatic creation in user storage. Copy can use full Basic/Advanced editor, including transition changes. Preserve exact repeated blocks and zero-value colours. No new transport; use existing validated LAN/cloud command paths. LAN-only catalog access must not require cloud access. Unknown or ambiguous payloads must not be assigned a guessed identity.

## Next steps

1. Reproduce source extraction and hardware inventory, compare byte-by-byte, resolve static timing differences and six missing flag references; document evidence and device selection. Review permission to redistribute catalog data before publication.
2. Agree on schema, capability filtering, localization, unique effect names, backward compatibility, permissions and API versioning; retain current Tuya catalog support.
3. Separately approve and implement backend catalog extension with unit tests and three-mode practical acceptance.
4. Frontend flag category and OEM mood category/filter/preview, immutable copy workflow and duplicate-name handling; reuse current editors.
5. Joint regression and release approval.

Frontend prototype 014 accepted at c3ce00e (CI 88/88, reported live 139/139). Earlier combined 012/013 acceptance 90/90. Two physical tests remain open. No functional backend changes, merge or release in this research step.

## B01 / B02 catalog handoff (2026-12-03)

The project lead explicitly approved committing the project-normalized technical catalog to the public repository. This decision is not a legal certification. The APK, decompiled source, internal translation keys, group metadata, graphics, raw logs and device credentials are not included. The project-owned JSON schema contains stable IDs, source/category, German and English display labels, and canonical DP25 payloads. Brand and team labels identify compatible presets, not affiliation or endorsement.

The pinned app 2.1.49 standard RGB panel was re-extracted offline with the independent B01 extractor. The resulting 103 flag and 42 mood definitions matched the local B01 JSON object exactly. Eleven B01 local regression tests passed. The bundled projection preserves all IDs, names, order and payload bytes; canonical row SHA256: ed9d7f4e921aa350e1a478bfdc81782ead146f0d6c9bda4825a2c32b48a9757d. Static mood timing A/B remains 14/13 as in the OEM reference, rather than observed 13/13. The original source archive and extraction utilities remain outside Git. Existing evidence limitations remain: six flags lack hardware readback and four static moods differ in timing A. No additional manual inventory required.

The packaged data is not yet enabled at runtime. B02 must still implement profile gating, immutable resolver, collision-safe native effects and API-v1 opt-in, permission checks, and integration tests. No merge or release in this step.
