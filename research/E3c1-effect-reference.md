# E3c.1d.2 reference regression

2026-12-08. All six workflows at b8df04c5 succeeded. Golden vectors were generated locally by executing the unmodified archived research modules, independently of the production port.

Source SHA-256:
- music_codec.py: 15d5fd1089a972d4ecd4d0b736e891268b352884591731e2f7c1a1e5dcc931ef
- smooth_music007c.py: c74dee65609af7a8ce928b505460c515734d8cf92d8c3a4c4f2e89b0e76f8072
- dual_music007e.py: 9733b2a4208ba23aeaf8ee1d15162880fe2d7bbbbfb6855026f53c4c33c2f8c7
- music_effects.py: 0b2bbc2efea25f25856152feacc3719ab811423e95f281363073136cb04f2343

Archives: E3b_Reference_011.zip and E3b_Reference_011_Addendum.zip. Twelve synthetic runs: four profiles times RGB/adaptive white/fixed white. Each run processes 600 frames at 50 ms intervals including a two-second silent segment. Hashes cover 7200 intermediate frames plus 2400 policy outputs (9600 payloads total). The deterministic generator is in tests/test_music_effect_reference.py. This tests algorithm equivalence for these inputs, not arbitrary inputs, physical light behavior, scheduler timing, duplicate suppression or session recovery. CI on the port is pending. No private device or stream data is included. Session integration remains E3c.1d.3.
