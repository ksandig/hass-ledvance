# E3d.2a — Android playback investigation

E3d.1 field feedback confirmed working card functionality with a radio dropout after 20–30 seconds of Android screen lock. Cause and physical acceptance remain open. See [frontend changes and device test plan](https://github.com/ksandig/lovelace-ledvance-lights/blob/2a7ee00129843ab153d78545cce0dfb4940adeaf/research/E3d2-android.md).

This test build bundles frontend 2a7ee00129843ab153d78545cce0dfb4940adeaf (145739 bytes, SHA-256 96e08ee7024aac79a180daf9504462f993726c31f99a9ff7b865c54f303127b3). Use the [E3d.1 installation and recovery procedure](E3d1-music-studio.md) with the new module URL /hass_ledvance/lovelace-ledvance-lights.js?v=96e08ee7024aac79. Keep only one card resource.

No change to the backend light lease, disconnect cleanup, stream resolver or permissions. For lock-screen tests collect the in-card event log before starting another stream. Use the existing music_connection debug summaries to verify lamp behavior separately. Optional VLC playback runs outside HA and cannot generate Direct features or report transport state to the card. Only use this handoff with music light stopped. No optical retest is required for normal restoration.
