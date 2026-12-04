# E2c.9b.8 — Marketplace publication acceptance (2026-12-04)

## Release provenance
Backend [0.5.1](https://github.com/ksandig/hass-ledvance/releases/tag/0.5.1), published 13:30:52 UTC, tag/main 18f920acbde04c9dc385e8600ad47d43104210c4, artifact source 4909e5c6c4c38fd3882fbe1dba66e2b873954c7a, CI artifact 15844441252.
Frontend [0.1.1](https://github.com/ksandig/lovelace-ledvance-lights/releases/tag/0.1.1), published 13:35:13 UTC, tag/main e2c7f8ec1e396ac91287cf9422eaa478103d8b5c, artifact source f85c77821c3e3e1fd54b74b9d905ecae85e49335, CI artifact 15842522302. Both tag trees match their accepted source trees. Tags are merge commits rather than artifact source commits. Initial frontend asset 5210583 was replaced by the final build f85c778. No further release or tag changes authorized.

| Asset | Bytes | GitHub SHA256 |
| --- | ---: | --- |
| backend install ZIP | 112746 | 78783e98822032f645b9cd061703c1759891de437632fabb0d15c0a6a899d6dd |
| backend SHA256SUMS | 92 | ef63ad82dc2fee2c794bbd66017661c5d7d7ebe70fc6ea68c892cae5ed330a0e |
| frontend JS | 120451 | dea278671cbfabb1b71bb616f82268ff5b8a80cb4008edc78009536d04b7d3f8 |
| frontend SHA256SUMS | 94 | 1cf6bc26de06e7cf7ca9953397237e406b83880971a176e9bd9bacf7e14b016a |

Metadata matches previously accepted CI references. Independent public download of all four assets passed on the operator's ha-testbench; see E2c.9b.8a evidence below. Operator confirmed installed frontend hash (P15). Do not treat metadata or the installed frontend alone as proof of all public downloads.

## Post-release validation
[Backend HACS](https://github.com/ksandig/hass-ledvance/actions/runs/47343505481), rerun job 145093434596, 10/10 at 13:53:55 UTC, last_version 0.5.1.
[Frontend HACS](https://github.com/ksandig/lovelace-ledvance-lights/actions/runs/47343532468), rerun job 145093468258, 8/8 at 13:54:00 UTC, last_version 0.1.1.
Original automatic main CI 6/6; final candidate CI 11/11. Zero BRAND_IMAGES warnings in prior main Hassfest; existing CONFIG_SCHEMA and categories warnings retained. No validation ignored.

## Operator-reported Marketplace update acceptance
HA 2026.12.0; 20/20 passed, zero NOK, deferred or open, no observations. Both installed via Marketplace custom repositories, not default catalog discovery.

| ID | Check | Result |
| --- | --- | --- |
| P01 | Current backup and rollback files | OK |
| P02 | Marketplace offers backend 0.5.1 | OK |
| P03 | Marketplace offers frontend 0.1.1 | OK |
| P04 | Backend downloaded through Marketplace | OK |
| P05 | HA restart successful | OK |
| P06 | Backend version 0.5.1 confirmed | OK |
| P07 | Existing configuration loads without reauthentication | OK |
| P08 | Devices, entities and areas unchanged | OK |
| P09 | User scenes and OEM catalog retained | OK |
| P10 | Native light and scene control works | OK |
| P11 | Brand icon and logo correct | OK |
| P12 | Frontend downloaded through Marketplace | OK |
| P13 | Single resource registration | OK |
| P14 | Manager-selected resource path correct | OK |
| P15 | Installed JS SHA256 matches final release | OK |
| P16 | Console version 0.1.1 / f85c778 confirmed | OK |
| P17 | Card configuration unchanged | OK |
| P18 | White, colour and scene control works | OK |
| P19 | Basic and Advanced editors work | OK |
| P20 | Both versions installed, no new relevant HA or browser errors | OK |

Screenshot evidence: /local/community/lovelace-ledvance-lights/lovelace-ledvance-lights.js?v=1479828685-0.1.1, JavaScript module; console 0.1.1 / f85c77821c3e3e1fd54b74b9d905ecae85e49335. Marketplace automatically updated the query parameter on this installation. Preserve the manager-selected resource URL. R10 manual candidate cache incident resolved previously. E2c.9b practical total 43/43 (7 visual, 16 candidate including retest, 20 managed update).

## Catalog and domain preflight
Current hacs/default source revision 8d8d745fc824f5b03bf0fb7cf1de9e857ad49ca5: all seven categories, blacklist, removed, critical and removed publishers checked; neither repository listed, owner ksandig not blocked. Core component path hass_ledvance returned HTTP 404 on dev and 2026.12.0. Exact live checks subsequently passed during operator execution of read-only SSH verification against https://data-v2.hacs.xyz/{category}/repositories.json (all seven categories), https://data-v2.hacs.xyz/removed/repositories.json and https://next.home-assistant.io/integrations.json. Validator reference: https://github.com/hacs/default/tree/8d8d745fc824f5b03bf0fb7cf1de9e857ad49ca5/scripts/check . Actual output recorded below.

## Closure boundary
Technical, practical and external release acceptance passed; the documentation PR remains pending review and CI. Documentation-only PR, not merged; no functional change, version bump, release/tag modification, catalog fork or submission. Separate approval required for catalog preparation/submission.

## E2c.9b.8a — external verification completed

Operator-supplied output from ha-testbench, Python 3.13.5, 2026-12-04T14:07:07.014953+00:00. HAOS SSH environment lacked python3; testbench used instead. Read-only public HTTPS checks, temporary files removed. Total 23, OK 23, NOK 0, ERROR 0, OVERALL PASS.

All four independently downloaded public assets match the sizes and SHA256 values in the table above. Both SHA256SUMS contents match their corresponding payload names and computed digests. This is operator-executed evidence, not an assistant-local download.

| Live category | Count | Both repositories absent |
| --- | ---: | --- |
| appdaemon | 55 | PASS |
| integration | 6158 | PASS |
| netdaemon | 4 | PASS |
| plugin | 1370 | PASS |
| python_script | 9 | PASS |
| template | 12 | PASS |
| theme | 136 | PASS |
| removed | 569 | PASS |

Exact live Core domain endpoint: hass_ledvance absent, no conflict. All 14 category checks, two removed checks, one Core check, four asset hashes and two checksum-content checks passed. External evidence closed for this dated snapshot; repeat if required before submission. No catalog fork or submission. Documentation-only PR remains unmerged pending separate approval.
