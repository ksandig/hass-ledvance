# E2d.C — Practical acceptance of E2d-RC01

Date: 2026-12-14. Operator: project lead. Candidate source: 8f8c1d202e373b7c795fd42e95a21e0de86c2007; internal draft PR #10. Backend manifest 0.5.1 (candidate, not a published release), bundled frontend 0.1.1. Reference installation: HA Core 2026.12.2, LEDVANCE SMART+ Neonflex 3 m, HA Testbench 0.9.0. All results below are operator-reported or supported by console/UI screenshots supplied during the practical session; no remote HA access is claimed.

## Candidate and automated evidence

All seven workflows passed on the exact candidate: [Tests #183](https://github.com/ksandig/hass-ledvance/actions/runs/49363897109), [scene tests #161](https://github.com/ksandig/hass-ledvance/actions/runs/49363896964), [minimum HA #99](https://github.com/ksandig/hass-ledvance/actions/runs/49363897082), [HA 2026.12 #73](https://github.com/ksandig/hass-ledvance/actions/runs/49363897107), [Hassfest #183](https://github.com/ksandig/hass-ledvance/actions/runs/49363897105), [HACS #183](https://github.com/ksandig/hass-ledvance/actions/runs/49363897272), [candidate #47](https://github.com/ksandig/hass-ledvance/actions/runs/49363897364). [Installation artifact 16795899505](https://github.com/ksandig/hass-ledvance/actions/runs/49363897364/artifacts/16795899505). Card size 120451 bytes; SHA-256 dea278671cbfabb1b71bb616f82268ff5b8a80cb4008edc78009536d04b7d3f8.

## Results

| Group | Checks | Passed | Failed |
| --- | --- | ---: | ---: |
| C02.1 | a–f: backup, versions, original resource, light and user scenes | 6 | 0 |
| C03.2 | a–h: candidate install, Core, entities, resource migration and uniqueness, card, scenes, logs | 8 | 0 |
| C04.1 | a–d: local-key sensor removal including disabled entities, other diagnostics, LAN | 4 | 0 |
| C04.2 | a–c: setup dialog, password masking, cancel | 3 | 0 |
| C04.3 | a–j: simulated rejection, reauth prompt, suppression, LAN, restart persistence, masked reauth, rejection, successful recovery, preserved data, prompt cleared | 10 | 0 |
| C04.4 | a–f: marker removed, original file, exact directory comparison, restart, read test, no prompt | 6 | 0 |
| C05.1 | a–f: Hybrid, sync, no prompt, local control, status, sight test | 6 | 0 |
| C05.2 | a–g: LAN-only, availability, no automatic cloud traffic observed, control, status, sight test, no prompt | 7 | 0 |
| C05.3 | a–g: Cloud-only, availability, cloud status, no LAN traffic observed, control, sight test, no prompt | 7 | 0 |
| C06.1 | a–j: card load, identity, console, switch, white, brightness, temperature, colour, hue/saturation, modes | 10 | 0 |
| C06.2 | a–m: moods, flags, user scenes, previews, filters, static/dynamic activation, both editors, create/activate/edit/delete | 13 | 0 |
| C07.1 | a–f: standalone uninstall, bundled resource retained and unique, card, control, editors | 6 | 0 |
| C07.2 | a–g: reload, uniqueness, card, restart, URL, logs, control | 7 | 0 |
| C08.1 | a–h: rollback to original backend and standalone frontend, resource, preserved data, function, no prompt | 8 | 0 |
| C08.2 | a–k: exact candidate reinstall, start, repeat migration, standalone removal, unique resource, preserved data, function, no prompt, LAN-only, final read test | 11 | 0 |
| Total | Main practical checks | 112 | 0 |

Additional Testbench baseline: 3/3 passed (version, REST/WS read, catalog). One visible-cycle attempt was blocked by prerequisites (lamp off); no write or restoration was needed. Repeated with light on in white mode, passed. Not counted as a product failure or an extra passed main check.

## Evidence and limits

- Original resource: /local/community/lovelace-ledvance-lights/lovelace-ledvance-lights.js?v=1479828685-0.1.1. Migrated resource: /hass_ledvance/lovelace-ledvance-lights.js?v=dea278671cbfabb1. Operator confirmed repeat migration and standalone uninstall.
- Authentication rejection was injected before HTTP transport using the real USER_PASSWD_WRONG handler. This demonstrates integration behavior, not a server-side rejection or account lockout. One fault was logged; repeated sync attempts did not increment the visible count. Later bounded log output no longer contained the original line, so it is not a continuous traffic capture. Restart with marker active yielded zero visible fault lines and a passing independent monitor. Operator confirmed reauth rejection/recovery and preserved data; details of marker timing during reauth were not separately captured.
- Testbench report IDs: initial baseline fc171367bfdc4d7ea0316790413c4502; blocked sight test f4a4a620957241f49b95be5aeca4350e; successful sight test under suspension fab04be12c374577ae997404066c251a; restart 96c68a28b0b048aeb8fd77455f1098cc; post-cleanup read 58e08cc9d0f442aa8f94e36d1f1ae3f6; Hybrid sight e4234b12b55f406eabfe1024183aee4a; LAN-only sight 6c3b7a2a06334089ae3a83832ceca2e3. Report bodies were not all independently inspected; no secrets or raw device payloads retained here.
- Cleanup: temporary local injection removed, original api.py restored, cache removed while Core stopped, recursive diff exit 0, marker absent, Core restart and read test passed. No injection code committed.
- Cloud-only log showed one-second polling and approximately 88–103 ms successful device reads. LAN-only log showed disabled automatic cloud communication and LAN polling. These are bounded observations, not exhaustive packet captures.
- Out of live scope: multiple accounts, permanent removal of last account, fresh installation, YAML-managed and headless resources, every legacy/duplicate path individually, cloud-only rejection injection, separately induced connectivity/rate-limit faults. Do not equate operator acceptance with exhaustive coverage. Some cases have automated coverage; remaining live checks are deferred, not passed.
- Final state per operator: candidate installed, standalone frontend removed, LAN-only active, existing devices/scenes intact.

## Disposition

E2d.C practical main suite accepted: 112/112, no NOK; documentation completed on feature branch. Recommend release preparation E2d.D subject to explicit project lead approval. No merge, tag, release, version bump or HACS catalog PR action authorized by this report. This documentation commit does not change the tested executable candidate.
