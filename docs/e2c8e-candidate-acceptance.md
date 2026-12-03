# E2c.8e.2 — Versioned candidate acceptance

Candidate preparation complete; no merge, tag or release. The approved backend manifest is 0.5.0; frontend remains 0.1.0. Both changelogs remain unreleased.

## Backend
- Source: 16759dd38cc01dfb09a4f9b5befeb765433f2158.
- All six workflows passed: [tests](https://github.com/ksandig/hass-ledvance/actions/runs/47195181175), [scene tests](https://github.com/ksandig/hass-ledvance/actions/runs/47195180841), [Hassfest](https://github.com/ksandig/hass-ledvance/actions/runs/47195180972), [HACS](https://github.com/ksandig/hass-ledvance/actions/runs/47195180858), [minimum HA](https://github.com/ksandig/hass-ledvance/actions/runs/47195180902), [candidate](https://github.com/ksandig/hass-ledvance/actions/runs/47195180923).
- Candidate CI: 219 tests plus 173 subtests, 34 tracked installation files verified byte-for-byte against Git.
- Downloaded artifact 15770522198; independently verified outer ZIP CRC, exact three entries, revision file, SHA256SUMS, inner ZIP CRC and Git comment, manifest 0.5.0, domain, 34 unique component files, no traversal/cache files, JSON parsing and MIT marker.
- Inner hass-ledvance-install.zip: 102167 bytes; SHA-256 608ee8b74206826c0244fd52ab8040280b5fe9525df6d18f4e7dda7db3eb9083.
- Independently recomputed canonical OEM fingerprint ed9d7f4e921aa350e1a478bfdc81782ead146f0d6c9bda4825a2c32b48a9757d; 145 unique IDs, 103 flags and 42 moods. Matches accepted baseline.

## Frontend
- Source: dbd3b36ee97965d4d9d2827577de1caad16ab3af.
- [CI](https://github.com/ksandig/lovelace-ledvance-lights/actions/runs/47195103994), [reproducibility](https://github.com/ksandig/lovelace-ledvance-lights/actions/runs/47195103852) and [candidate](https://github.com/ksandig/lovelace-ledvance-lights/actions/runs/47195103829) passed. Both candidate builds passed 124 tests in 11 files; bytewise comparison succeeded.
- [HACS](https://github.com/ksandig/lovelace-ledvance-lights/actions/runs/47195103954) failed with known repository structure error; no matching published JS asset. Deferred publication gate, not certified.
- Downloaded artifact 15770291189; independently verified ZIP CRC, exact three entries, revision file, SHA256SUMS, embedded version/build, custom-element marker, MIT/BSD license markers and absence of sourceMappingURL=.
- lovelace-ledvance-lights.js: 120451 bytes; SHA-256 01e2c9cd5aca25e10281ba86d7bbab99463cd3f198f554ba384765b91509a032.
- Full package validator and license text checks passed in candidate CI; independent inspection checked markers, not every dependency license against upstream.

## Next
E2c.8e.2 complete; T02 candidate checks 9/9. E2c.8e.3 backup and baseline pending user evidence. No installation performed. Preserve exact candidate commits and packages for practical testing; this report is a subsequent documentation commit, not part of the tested package revision. Regenerate and verify final publication candidates after subsequent documentation/screenshots as required. HA Core 2026.12.0 remains a separate later upgrade test. See [acceptance plan](e2c8e-acceptance-plan.md).
