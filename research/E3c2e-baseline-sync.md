# E3c.2e — baseline synchronization

2026-12-18. Project lead authorized integrating the released 0.5.3 baseline into the existing music development branch only.

- Music parent: `6dee05f77605c063ad9beaa74dbe6ce59ec27d85` (Package C practical acceptance).
- Stable parent: `056c3dbbfedc66a06f724fe8220c2d1172df09c3` (tag `0.5.3`).
- Three overlapping source files: coordinator and LAN transport merged automatically and were reviewed against both parents. In `__init__.py`, retain both the inactive-by-default music lifecycle and the stable dashboard lifecycle. Startup recovery precedes platform setup; idle music setup precedes optional card registration; music is unloaded before coordinator shutdown. The existing final-account removal guard remains unchanged.
- E2d authentication rejection, reauthentication, cached LAN startup and cloud fallback guard preserved. E2e exact ID/URL/type resource ownership and static card are identical to the stable parent. The bundled JavaScript SHA-256 remains `dea278671cbfabb1b71bb616f82268ff5b8a80cb4008edc78009536d04b7d3f8`.
- No new music feature, manifest dependency or release/version decision: the branch inherits the baseline manifest version 0.5.3, which does not make this experimental branch a release. The other music repositories and existing accepted physical test evidence remain unchanged.

## Verification

Local Python 3.13.18, HA 2026.2.3, pinned requirements/constraints, NumPy 2.3.2 and FFmpeg 7.1.6. `pip check` passed. Full `python -m pytest -q tests/`: **476 passed, 173 subtests passed**. Includes two new combined entry lifecycle cases (normal dashboard setup and dashboard registration failure), exercising reload, shutdown order, idle music setup, preservation of legacy resources and last-account removal through mocked HA resource storage. Separate scene unit tests: 66 passed; isolated installed package: 1 passed. Python compilation passed. Whitespace checks clean apart from known whitespace in the unchanged generated JavaScript.

No new physical or optical test was performed; prior Package C acceptance remains historical evidence. Remote branch CI (including minimum HA and HA 2026.12) is the remaining gate. Once green, proceed with E3c.3 sender library, E3c.4 profiles and E3c.5 product API/backend acceptance in separately authorized work. Do not merge to main, publish, retag or change HACS catalog submissions as part of this phase.
