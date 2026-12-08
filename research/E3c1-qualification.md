# E3c.1f architecture qualification checkpoint

2026-12-08. All six workflows at 141afb6e passed. Reviewed runtime, registry, effect session, decoder and HA lifecycle. Added explicit Direct generation renewal, monotonic virtual output polling, numeric overflow rejection and independent effect ordering guard. Cross-layer tests exercise Direct reconnect, shared Hybrid feature dispatch, final worker cleanup and invalid numeric input. CI pending. No device writes, public API or automatic scheduling.

## Qualification boundaries

- E3c.1a-e passed CI for their respective commits; this increment requires fresh CI.
- Virtual output is a candidate, not confirmed hardware state. E3c.2 must separate candidate from actual attempted output, provide exclusive device ownership and durable snapshot/restore, serialize LAN operations and fail closed on errors.
- Trusted internal callers only. Authentication, source canonicalization, quotas, strict external settings/feature validation and cancellation rollback of attach are prerequisites for public API exposure.
- Decoder adapter owns one direct child. Actual FFmpeg PCM worker, FFT, URL security policy, retries, and shutdown timeouts at worker level are not yet integrated.
- HA lifecycle isolates accounts; native Companion Radio Browser lock-screen playback was observed, own playback and synchronization remain unverified.
- Final hardware smoke test and E3e acceptance are still required. No manual intermediate virtual player tests.
