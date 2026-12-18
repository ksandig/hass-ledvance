# E3c.4 — personal effect profiles (Package E)

Package D at ac12742 passed all six push workflows. This development branch keeps the released baseline unchanged.

## Internal interface for E3c.5

- Derive the owner from the authenticated HA connection. Use `music_profiles.profiles_for(hass, user_id)` and await `snapshot()`. The private per-user HA Store has its own key and revision, independent of the station library. Both libraries use the same locking, readback, cancellation and import logic in music_collection.py. The existing station schema and storage keys are preserved.
- List the four immutable `PRESETS` alongside the snapshot's personal `profiles`. The ID suffixes ambient_flow, bass_pulse, spectrum_color and beat_change correspond to the existing engine presets. Each profile exposes `data()` for JSON-compatible presentation. Translate preset labels by ID in the frontend.
- For a personal copy use `await library.create(revision, name, source=profile_id, changes=overrides)`. The source defaults to preset:ambient_flow. Use `update(revision, profile_id, name=..., changes=...)` for partial edits and `remove(revision, profile_id)` for deletion. Preset IDs cannot be edited or imported. Resolve by ID, never by display name. Reload after a revision conflict or interrupted write.
- Obtain immutable engine settings from `snapshot.get(profile_id).settings`. Apply them only after explicit session authorization. Saving or deleting a profile does not touch the runtime, control a light or start a stream. The existing engine owns output limits, FFT band weights, onset timing, attack/release, smoothing, deadbands, pacing and palette behavior. Brightness and white channel values use the engine's 0–1000 scale. RGB hues are 0–359. White temperature values are device units, not kelvin.
- Export via `snapshot.export_json()`. Schema 1 contains an ordered profiles array with user UUIDs, names and complete settings. No owner, revision or presets are included. Import via `await library.import_json(revision, payload)`. Merge rejects conflicting IDs and accepts identical rows. Explicit replace=True can clear the library. Unknown fields, invalid types, ranges and duplicate IDs are rejected before a write. Initial limits are 128 personal profiles per user, 100 characters per name, 64 entries per palette, six band weights and 1 MiB per import.

## Verification

The HA fixture tests cover storage reload, owner isolation, copy/edit/delete, stale writes, invalid data and portable imports. Synthetic features exercise actual EffectSession output for every preset with RGB, fixed white and adaptive white. The comparison uses the same engine with directly supplied settings. Optical behavior, mobile UI and real device timing remain separate acceptance work.

Local Python 3.13.18 and HA 2026.2.3 passed 565 tests plus 173 subtests, including 44 new profile cases. GitHub Actions records remote results for this commit.
