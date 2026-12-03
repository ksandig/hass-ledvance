# E2c.8e — Practical candidate acceptance (before HA upgrade)

Date: 2026-12-03. Project lead performed the practical checks on the existing HA installation with reference LEDVANCE SMART+ Neonflex 3 m. HA Core 2026.12.0 deliberately not installed yet. Tested backend 0.5.0 at 16759dd38cc01dfb09a4f9b5befeb765433f2158 and frontend 0.1.0 at dbd3b36ee97965d4d9d2827577de1caad16ab3af; see [candidate acceptance](e2c8e-candidate-acceptance.md). Previous frontend was Prototype 017 (a280f467); that prototype did not log a Git build identity. Baseline backup confirmed collectively by the project lead; detailed private records stay local. No exact pre-upgrade HA Core or old backend version independently recorded in this report.

## Acceptance matrix

| Group | OK | Total | Evidence / qualification |
| --- | ---: | ---: | --- |
| T01 Backup and baseline | 10 | 10 | Collective user confirmation that everything was backed up; individual baseline values and backup restore not independently verified |
| T02 Candidate validation | 9 | 9 | Candidate acceptance report |
| T03 Backend installation | 9 | 9 | User confirmed; entry loaded without reauthentication, old prototype still works |
| T04 Persistence and data retention | 12 | 12 | User confirmed; config entry, devices, entity IDs, assignments, cache, scenes and payloads retained; automation/effect compatibility reviewed |
| T05 Frontend migration | 10 | 10 | User confirmed; one module at standard manual community path, expected build and unchanged dashboard configuration |
| T06 Focused regression | 16 | 16 | User confirmed all three modes, offline restart, light/scene controls, both editors and save without activation |
| T07 Permissions and stability | 5 | 6 | User reported 5/6; read-only live check treated as deferred in the conversation, automated permissions passed |
| T08 Rollback/reinstallation | 13 | 13 | User confirmed original code/resource pair restored, data retained, then candidates reinstalled and verified |
| T09 UI screenshots | 6 | 6 | Eight original PNG captures inspected: six planned views (two parts for Advanced) plus dark-theme bonus; all eight repository assets uploaded and Git blob IDs verified |
| Total | 90 | 91 | 0 reported failures; 1 deferred; includes collective T01 confirmation |

Screenshot evidence shows 203 available scenes in LAN-only mode: 42 Tuya, 42 OEM moods, 103 flags and 16 user scenes. This is the reference device's actual library, not a universal count. White and colour modes, Basic editor, Advanced editor/DP25, scene list, flags and dark theme are visible. See the [frontend screenshot gallery](https://github.com/ksandig/lovelace-ledvance-lights/blob/af5775ae1b6257bd9561e82d6bc048c392a1298b/docs/images/README.md); all eight original assets are present and match the recorded Git blob IDs.

## Scope of rollback and remaining checks

Only code and dashboard resource rollback was performed on the existing installation. The project lead confirmed the historical practical migration from buggedcom/hass-ledvance to our independent repository at version 0.1.0. The direct upstream-to-0.5.0 path was not separately tested. No full HA backup restore, clean HA installation, complete uninstall or real HACS frontend download was verified in this phase. Do not equate manual candidate migration with managed installation. Read-only live test remains deferred; automated permission checks do not replace it. User-reported results are not independently observed device measurements.

Candidates remain installed. Preserve exact revisions for E2c.8e.9; subsequent documentation commits do not change the tested source package. Fresh candidates and stable public links will be needed before release. HA Core upgrade subsequently passed (16/16); final CI and explicit project lead release approval remain open. No merge, tag, release or runtime change authorized in this documentation step.

Subsequent HA Core upgrade 2026.11.3 → 2026.12.0 passed 16/16; see [upgrade acceptance](e2c8e-ha-upgrade.md). Combined 106/107, one deferred; no reported failures.
