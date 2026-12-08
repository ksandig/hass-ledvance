# E3c.2b.5d.2 managed activation checkpoint

All six workflows at e86d20de passed. Trusted internal async_start_device prepares a durable snapshot, attaches the canonical device subscription, configures the effect, switches to music mode and verifies DP20/21 before starting one managed output task. Explicit stop and entry cleanup fence and drain output before restore. Activation failure attempts detach and restore; unresolved recovery is retained. Output task cancellation delegates cleanup to the session manager. Two simulated HA fixture cases cover successful activation/output/stop and failed mode verification. CI pending.

No public API or actual coordinator adapter binding. Source authorization, actual live streams, cancellation during preparation, repeated cancellation during cleanup, override/task races, attempted-vs-candidate suppression, source handoff fencing, and automatic startup reconciliation remain open. No hardware commands or main changes.
