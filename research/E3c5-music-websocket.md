# E3c.5 — Music Studio WebSocket API v1 (Package F)

Package E at be68c32 passed all six push workflows. Package F registers commands in domain setup and resolves config entries dynamically. Use HA's authenticated WebSocket, prefix every command below with `hass_ledvance/music/v1/`, and use the standard increasing HA message ID. Successful results carry `version: 1`. No local test grant is required for this API. The synthetic testbench has its own separate opt-in grant.

## Personal data and discovery

The active HA user owns both collections. Never send a user ID. See [station storage](E3c3-station-library.md) and [profiles](E3c4-music-profiles.md) for field meanings and limits.

| Command | Fields and result |
| --- | --- |
| devices | Lists locally supported lights with entry_id, device_id, name and available. Both read and control permissions are required. Availability is a hint, subject to ownership and recovery checks at start. |
| search | Optional name, tag, country, language, limit and offset. Returns stations with uuid and name. |
| stations/resolve | Exactly one station_id or radio_uuid. Returns a URL after directory lookup where needed and public DNS validation. The browser must independently respect its own network, TLS and CORS restrictions. |
| stations/list, profiles/list | Returns schema, revision and the personal collection. Profile results include immutable presets separately. |
| stations/favorite | revision, uuid, name |
| stations/custom | revision, name, url and optional existing station_id |
| stations/remove | revision, station_id |
| profiles/create | revision, name and optional source profile ID and changes object |
| profiles/update | revision, profile_id and optional name and changes object |
| profiles/remove | revision, profile_id |
| stations/export, profiles/export | Returns payload as a JSON string. Treat exported custom URLs as private. |
| stations/import, profiles/import | revision, payload string and optional replace boolean. Merge is the default. |

Mutations return the updated collection and revision. On revision_conflict reload before editing again. Lookups are limited to two concurrent requests per user and eight across the domain. No implicit search, playback, device activation or state change on library edits.

## Explicit light sessions

One session per connection and one lease per physical device. Keep the same HA connection throughout. A second tab cannot take over, even with the same user. The start request installs a connection cleanup hook under its request ID. Send start as a one-shot request via callWS. Never register start with an auto-resubscribing client. The start result is the initial state. No periodic WebSocket events are pushed. Poll status when needed. Use stop for a confirmed shutdown. Unsubscribe or disconnect also initiates cleanup.

| Command | Fields and result |
| --- | --- |
| start | entry_id, device_id, profile_id, confirm=true and mode. Direct uses mode=direct without station fields. Hybrid uses mode=hybrid with exactly one station_id or radio_uuid. This can switch the light on. Returns session, generation, mode, profile_id, active and state. |
| status | Connection-local state. idle, starting, hold, live, stopping or stopped. Active denotes an authorized device session. Live means fresh analysis, not a physical frame acknowledgement. |
| feature | Direct only. session, generation, sequence (integer), audio_time (seconds), rms and peak (0–1), flux and bands (six nonnegative powers, subbass to treble). HA assigns arrival time. Send at 50 ms intervals. Below 25 ms or out of order returns accepted=false. Do not retry stale frames. |
| switch | session and the same source fields as start. Replaces the analysis generation while preserving the original snapshot and effect state. Use the returned generation for subsequent Direct frames. |
| apply_profile | session and profile_id. Explicitly applies the current saved settings, resetting effect history inside the device I/O fence. |
| stop | session. Returns active=false and recovery_pending. Pending means inspect the light and recovery state before any new attempt. Never automatically restart after disconnect. |

Use the returned session ID for control and the current generation for features. Direct audio remains in the browser. Hybrid uses a separately resolved server stream and requires FFmpeg and NumPy. The optional source and user permissions are checked before activation. A failed pre-write admission releases the prepared journal without writing the light. Device output checks permission continuously. An explicit HA override supersedes the original snapshot. Disconnect, permission loss, watchdog and entry unload initiate cleanup. Pending recovery or a superseded journal can block further starts. A stop only concerns lighting and analysis, leaving control of browser audio to the player.

HA handles schema errors. Application errors use unauthorized, invalid_input, not_found, busy, revision_conflict, directory_unavailable or unavailable. Responses omit internal exceptions. Keep credentials, raw audio, stream secrets, local keys and arbitrary DPS out of requests and logs.

## Acceptance

Local Python 3.13.18 and HA 2026.2.3 passed 597 tests plus 173 subtests. The 32 new cases include authenticated HA WebSocket clients, personal storage, profile switches, permission loss, failed lookup, Direct and simulated Hybrid analysis, handover, repeated and invalid frames, same-user isolation, disconnect during snapshot and playback, override, unload and failed recovery. The tests use a virtual LAN light. Existing engine tests cover separate FFmpeg processing. This is automated acceptance only.

Practical follow-up on an explicitly selected test installation: verify listing and personal edits, Direct output and stop, a supported Hybrid stream, handover, connection loss, control override, final physical state and empty recovery journal. No new hardware run or optical timing measurement is claimed. Browser player and dashboard UI follow in E3d.
