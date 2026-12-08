# E3c.2b qualification increment: cross-entry LAN locking

All six workflows at 7ae4d399 succeeded. Coordinator LAN locks now use 256 domain-wide fixed stripes stored separately in hass.data; same canonical ID shares a worker lock across entries and reloads. Unrelated IDs may collide, deliberately bounding memory. Added tests for lock identity across entries/reload and an end-to-end simulated Coordinator adapter -> managed activation -> DP27 attempt -> normal Coordinator command override, using actual recovery storage. No live hardware. CI pending.

Remaining gates: source handoff during executor waits, external device changes, stale LAN metadata, actual Neonflex schema, journal failure reconciliation, live URL authorization and FFT reference comparison, global quotas. Cross-entry LAN serialization is not a guarantee of coherent cached state or cloud arbitration. This increment does not expose a public activation API or qualify E3c.2b in full. No main modifications.
