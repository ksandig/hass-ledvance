# E3c.2 approved development sequence

2026-12-08. PL approved revised roadmap. E3c.1 checkpoint 700cd744 passed all six backend workflows.

1. E3c.2a.1 FFmpeg transport; E3c.2a.2 FFT; E3c.2a.3 reconnect and quotas; E3c.2a.4 output scheduler.
2. E3c.2b exclusive device ownership, persistent snapshot/restore, local DP27 adapter, HA command arbitration, fault handling.
3. E3c.2c automated virtual end-to-end acceptance.
4. E3c.2d short physical restore smoke test, scheduled by PL; no extensive manual intermediate tests.
5. E3c.3–5 library, profiles, authenticated API and backend acceptance; E3d frontend; E3e final mobile/Bluetooth and integration acceptance.

## E3c.2a.1 scope

Fixed mono signed little-endian 16-bit PCM at 22050 Hz, using existing subprocess ownership and exact reads. The initial adapter intentionally accepts trusted absolute local file paths only and restricts FFmpeg protocols to file/pipe. It is not a public file-access API. EOF preserves the aligned final partial block, nonzero exit raises, consumers own their generator using aclosing. No automatic stream startup, no URL resolver, no device access, no changes to manifest or installation prerequisites. Tests cover local WAV decoding where FFmpeg exists; these tests explicitly skip if absent, so a dedicated mandatory FFmpeg CI job is needed for qualification. Live HTTP(S) support requires authorization and redirect/network policy before activation. HA worker remains fail-closed. Actual FFT and paced streaming remain next steps.

Explicit HA control commands take precedence over music; an intentional replacement state must not be overwritten by later restore. Details of durable restore and conflict arbitration are to be implemented and tested in E3c.2b.

## E3c.2e baseline synchronization (2026-12-18)

Before E3c.3, merge the stable 0.5.3 baseline into the music feature branch only. Local combined regression suite passed (476 tests and 173 subtests); remote CI is the remaining gate. See [baseline synchronization](E3c2e-baseline-sync.md). The published releases and HACS submissions are not changed.

## E3c.3 — Package D (2026-12-18)

E3c.2e passed all six push workflows on 4dc9d4f. The [station library](E3c3-station-library.md) adds internal Radio Browser discovery and persistent personal stations. E3c.4 profiles and E3c.5 authenticated commands remain separate.

## E3c.4 — Package E

All six workflows passed for Package D at ac12742. [Personal music profiles](E3c4-music-profiles.md) add immutable effect templates and independent user storage. Next planned block is E3c.5 authenticated API and backend acceptance.

## E3c.5 — Package F

Package E passed six workflows on be68c32. [Music Studio WebSocket v1](E3c5-music-websocket.md) connects personal stations, profiles and managed light sessions. Local automated acceptance passed, including 32 new cases. Practical verification against the actual installation remains separate.
