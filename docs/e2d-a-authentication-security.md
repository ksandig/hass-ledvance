# E2d.A — HACS review security corrections

Status: implementation and candidate CI complete; practical main suite accepted. See [E2d.C report](e2d-c-practical-acceptance.md) for evidence and deferred cases.
Source: https://github.com/hacs/default/pull/15608#pullrequestreview-6327736770
Development: feature/e2d-hacs-review; internal draft PR #10. Release 0.5.1 and E3 branches are not modified.

## Changes and decisions

- A01: remove Local Key diagnostic sensor and matching obsolete sensor registry entries for the current config entry. Private device metadata remains necessary for LAN control. Registry cleanup does not erase historical recorder data or backups.
- A02/A03: use password selectors in initial setup and reauth confirmation. Validate new credentials against the existing account and region using a fresh API client. On success replace entry data without old SID, refresh token or suspension flag, and reload; on rejection retain old configuration.
- A04: API client latches rejected authentication, clears in-memory tokens, blocks subsequent API calls and invokes a callback to start HA reauth. Authentication exceptions propagate through group, inventory and DPS paths. Ordinary connectivity and rate-limit errors remain distinct.
- A05: persist suspension in the config entry across reloads/restarts; remove stored session tokens when authentication is rejected. Hybrid and LAN-only retain local commands when device metadata and connectivity permit. Cloud-only must not fall back to LAN; cloud commands fail while suspended. Without cached metadata, first setup can require reauthentication before devices become available.
- A06: English/German forms and abort messages; automated tests cover API latch, refresh rejection, new client, sensor absence, password selectors, reauth rejection/success, LAN success and blocked fallback in each command mode.
- A07: this record and the practical checklist below. A08: final CI on draft PR #10; no merge or release approval.

## Existing installations

If Local Key sensors were enabled, their previous states may remain in Recorder, exports or backups. Review affected entity history and use Home Assistant's supported recorder.purge_entities action for affected entity IDs if desired; review backups separately. No automatic history purge or device re-pairing is performed. Treat keys that were disclosed as potentially compromised and follow device-specific key rotation/re-pairing guidance. Never include keys, passwords or tokens in test evidence.

## Original practical acceptance plan

Use a disposable test account or controlled authentication fault injection; avoid repeated real invalid logins.

| ID | Check |
| --- | --- |
| A-P01 | Upgrade with previously enabled Local Key sensor; registry entry removed, other entities unchanged |
| A-P02 | Initial and reauth password fields masked |
| A-P03 | Hybrid: rejected credentials trigger one reauth prompt; observe no further login traffic across polling intervals |
| A-P04 | Hybrid: cached LAN control and state monitoring continue; failed LAN does not trigger cloud write |
| A-P05 | Cloud-only: rejected credentials make devices unavailable, no LAN traffic or repeated login |
| A-P06 | LAN-only: normal startup and local control without automatic cloud login |
| A-P07 | Reload/restart while suspended: no automatic rejected credential replay |
| A-P08 | Wrong reauth password keeps suspension and entry; correct password restores cloud with new session |
| A-P09 | Explicit inventory sync, catalog refresh and cloud confirmation respect suspension |
| A-P10 | Ordinary outage and rate limits retain normal recovery; scenes and device metadata survive |

Automated mocks do not prove physical device operation or account-side behavior. Record CI and practical evidence separately. Companion card bundling belongs to E2d.B.
