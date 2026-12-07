# E3 music engine — research checkpoint

Date: 2026-12-07. Research only; no production implementation or release change. This is a retrospective of the project test reports and acceptance discussion, not an independent rerun or a replacement for raw logs.

## E3a: device protocol
The LEDVANCE SMART+ WiFi Neonflex 3 m was used as the reference device. Local Tuya 3.3 control was established. DP21 selects music mode; DP27 carries music data and DP28 control data. The observed encoding is MHHHHSSSSVVVVBBBBTTTT (21 hexadecimal characters): mode 0 abrupt / 1 fading, hue 0–360, saturation/value/white brightness/temperature 0–1000. DP27 nowait writes are unconfirmed, not delivery acknowledgments. Short physical tests at 300, 200, 100, 50 and 35 ms were reported successful; optical Ambient Flow quality favored 300 ms with hue smoothing. Snapshot/restore of original DP20–25 was exercised, including interruption recovery. White output was exercised separately; exact CCT orientation remains unverified.

## E3b: analysis and effects
004: mono PCM 22050 Hz, Hann FFT 2048, 50 ms hop, six spectral bands, RMS, peak, spectral flux and onset detection (not a general beat tracker). 005: real FFmpeg live stream, reported combined CPU ~1.62% of one core and summed peak RSS ~98 MiB in one short test. 006: Ambient Flow, Bass Pulse, Spectrum Color, Beat Change. 007–007f: dry-run and physical output, smoothing, duplicate suppression, white output and simulated reconnect behavior. Only Ambient Flow has substantial optical tuning; physical recovery and suppression still need integrated validation.

Ambient Flow reference: RGB, brightness 20–30%, sensitivity 65%, attack 1.5 s, release 3 s, hue tau 2 s, hue speed 15 degrees/s, hue deadband 2 degrees, brightness deadband 0.5 percentage points, fading, 300 ms output, 500 ms freshness limit. Palette: 0,35,120,190,240,290 degrees. Research comparison 008b.3d.4 reported 708/708 reference frames and 11,328/11,328 identical encoded effect payloads across 16 variants. These are reported results, not current CI checks.

## 008b: playback and transport
008b.1: HA native browser player lifecycle tied to UI; private hooks rejected. 008b.2: own player, Radio Browser library and explicit playback. 008b.3: Direct browser AudioWorklet and Hybrid separate FFmpeg analysis stream. 010a event-driven latest-feature mailbox, minimum 25 ms send interval, exclusive analysis worker, bounded retries and cleanup; reported acceptance 14/14 with shortened retry observation documented. Independent stream timebases are not proof of synchronization. 008b.4: read-only discovery of HA media players (6/6); Denon AVR source selection and HEOS music playback distinct roles; external playback tests deferred, no unsolicited source changes.

## 008b.5a: accepted integration checkpoint
- 011: common backend effect engine, virtual DP27 sink, Direct uplink and internal Hybrid feature handoff before visualization mailbox.
- 011a: aiohttp application factory for isolated event loops; combined nine-test suite.
- 011b: preserve output state across feature discontinuities within a connection; reset audio-dependent history separately. Initial practical run did not trigger internal recovery; first Direct run 107.14 s rather than 120 s.
- 011c: separate light WebSocket session, generation fencing, persistent hue/brightness across source changes and audio reconnect, 2 s and 10 s feature-gap simulations.

Project acceptance report: 19/19 automated tests on testbench (5.255 s); practical matrix reported 13/13; four simulated gaps; 480 deliberately dropped features; 3,557 accepted features, 370 virtual outputs, 217 suppressed repeats, maximum reported hue step 4 degrees, maximum reported scheduler lateness 3.17 ms. Health after stop: started=2, ended=2, errors=0, rejected=0, active=false, active_virtual=0, virtual_sessions=[], device_io=false; process search returned no matches. PLAF explicitly granted by project lead on 2026-12-07. Figures other than the directly supplied test and health results are from the preceding conversation's acceptance report; raw artifacts are not included here.

Known limitations: separate light socket loss ends light session; automatic rebuild not implemented. Enabled preference may remain true after stop but actual session must be inactive. Feature age is not end-to-end synchronization. No physical output in 011 series.

## Next steps
008b.5b / 012: explicit physical opt-in, exclusive device ownership, verified snapshot and restore, persistent recovery record, bounded LAN operations, no stale writes, safe stop, no interference with HA/app automations. 008b.5c–e: controls, fault recovery, smartphone and Bluetooth tests. 008c: measure actual audio/light offset. E3c: production async lifecycle, shared decoder/FFT per source, device sessions, HA Store and authenticated WS; avoid per-frame recorder writes. E3d: Music Studio frontend; E3e: full regression and release qualification. External players are secondary; smartphone + Bluetooth speaker is primary. No changes to main, existing releases or HACS submissions.

## Artifact provenance
Prototypes 004–011c were distributed as research ZIPs and executed on a separate testbench. This checkpoint does not claim their source files have been archived in Git. Archive only inspected, secret-free source/tests with checksums; exclude tokens, local keys, caches, private logs and device identifiers. Future PLAF milestones should be recorded here or in dedicated research reports.
