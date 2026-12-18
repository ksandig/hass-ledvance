# E3c.3 — Package D station library

The baseline 4dc9d4f passed six push workflows (Tests, Scene unit tests, HACS, Hassfest, minimum HA and HA 2026.12). This branch remains experimental.

## Internal use

- E3c.5 must take the owner from the authenticated HA connection. Use `music_library.library_for(hass, user_id)` across devices and integration entries. The private HA Store key includes a hash of the user ID. One lazy instance per HA user serializes changes. No credentials, account IDs or revisions belong in portable JSON. Stored custom URLs are exported in full. Only use public streams without secrets, including in paths and query parameters. Validation rejects URL userinfo and common secret parameter names but cannot detect arbitrary secrets.
- Read `await library.snapshot()` and submit its revision with every mutation. `favorite` upserts a Radio Browser UUID/name, `custom` creates a generated ID or updates an existing custom ID, and `remove` deletes one item. Reload on RevisionConflict. Writes use atomic HA storage, readback and cancellation draining. A cancelled caller should refresh because the write may have completed.
- Use `snapshot.export_json()` and `await library.import_json(revision, payload)`. Schema 1 contains an ordered stations array of id, name and url. IDs are prefixed with radio: or custom: followed by a canonical UUID. Directory URLs are null. Merge preserves unrelated records, ignores identical records and rejects collisions. Explicit replace=True replaces the collection, including clearing it for an empty list. Validate the entire input before writing. Limits are 256 stations per user, 160 characters per name and 1 MiB per import.
- `music_radio.search` supports name, country code, language, tag, offset and limit (up to 50). The [Radio Browser API](https://de1.api.radio-browser.info/) is contacted only on explicit search or lookup. The initial HTTPS endpoint is de1.api.radio-browser.info with no mirror failover. Requests have a 12-second deadline and 512 KiB body limit. Search filters invalid rows, so use the requested page size to advance the offset.
- On selection use `await library.resolve(station_id)`. Radio favorites use fresh UUID lookup and never trust an imported directory URL. Unavailable entries remain saved. Both sources require public DNS at selection. The existing pinned transport must revalidate at connection and redirect time. Only HTTP/HTTPS on default ports are supported. Search metadata alone does not establish stream reachability, CORS or codec support. No auto playback, public API, background network task, device I/O or new dependency. Bind playback and authorization in E3c.5. UI follows in E3d.

## Verification

Automated tests use actual HA Store fixtures and simulated directory/stream I/O. Separate manual HTTPS metadata probes returned five Groove Salad rows and a matching Groove Salad 2 UUID result. The probes used curl and the production row parser, with no audio, browser playback or live HA device test.

Local Python 3.13.18 and HA 2026.2.3 ran 521 tests plus 173 subtests successfully, including 45 new library and directory cases. Remote results are tracked on the feature commit in GitHub Actions.
