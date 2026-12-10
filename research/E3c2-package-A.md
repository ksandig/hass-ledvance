# Package A — Licence to Match

Baseline e7685bb7: 6/6 green, independently queried. Single combined commit, no main changes.

Reference: audio_analyzer.py extracted from E3b_Reference_011.zip (archive SHA256 575a844d2d30e2ed115e0f41c9f4656e56fa2a6cd7ac2ee83becd8f53d1678ba). The analyzer digest d62735f325c2b72449277478522175fa3c61c51fd717fe7d416ab7575b7250a6 is recorded in bridge011/REFERENCE.sha256 of E3b_Licence_to_Bridge_011.zip. The bridge analyzer imports this code. Eleven deterministic PCM inputs, 59 windows each, compare sequence, timestamp, RMS, peak, flux and six band powers; tolerance rtol 1e-12, atol 1e-14. This is a Python FFT comparison, not browser worklet, onset or physical synchronization qualification.

Physical candidate now carries remaining movement credit and effect epoch; commits only same source and effect, resets credit if recovery intervened. Fresh newer features alone no longer invalidate an otherwise fresh candidate. Live worker reconnects on >1 s backlog and rechecks authorization before reconnect. Attach transitions are shielded; worker admission failure cleans affected subscriptions and releases reservations. Worker tokens explicitly released after retirement, idempotent with done callback. Three additional regression cases. CI pending.

Limitations: cancellation can complete an attach before cancellation is returned; caller must detach if abandoning session. Failed worker admission may remove affected subscriptions rather than restore old source. Full cancellation rollback, active capability revocation, physical external-state checks during hold, cross-entry cache coherence and real radio/TLS tests remain for package B qualification. No physical commands. No claim of numerical results before tests execute.
