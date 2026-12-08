# E3c.2b.5d.3a attempted-output anchoring

All six workflows at 88fa0714 passed. Physical output candidates no longer commit the virtual policy anchor before transport. Successful unconfirmed attempts commit only if the effect object and producer still match. Expired candidates remain eligible at the next normal interval; no immediate retry or queue. Virtual tick behavior is unchanged. The physical path conservatively resets smoothing credit on attempted output rather than carrying unused fractional credit; precise low-speed equivalence needs separate qualification. Two regression cases added. CI pending.

Remaining hardening: source change inside executor wait, cancellation/override races, activation cleanup, actual coordinator binding, automatic startup reconciliation, network worker and independent FFT comparison. No hardware commands or main changes.
