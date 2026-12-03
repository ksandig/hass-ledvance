# E2c.8b — Reproducible build and test environment

Status: completed and validated, 2026-12-03. Scope: feature branches only; no merge, tag, release or version bump. E2c.7 and F13 practical acceptance retained.

## Frontend

- Node 22.14.0, bundled npm 10.9.2 (CI checks both), Ubuntu 24.04; local Node selection via .nvmrc.
- npm-generated lockfile v3, installed with npm ci; CI rejects modifications to the lockfile. Initial lockfile from [run 47156555324](https://github.com/ksandig/lovelace-ledvance-lights/actions/runs/47156555324), uploaded at 5e55a9d, verified SHA-256 718ed1e7e59b6832ecf131226923310edd7fc6efafa3bc4988168d14bb4ba52a.
- Build identity from package.json (0.1.0) and git rev-parse HEAD; browser console reports identity at first registration of ledvance-lights-card. No generated timestamps. Source archives without Git metadata use unknown; release builds must require a valid revision. Normal PR CI may build a synthetic merge commit; reproducibility workflow explicitly checks out the PR head.
- Initial identity build 3e1c0c8 passed 124 tests but failed TypeScript TS2307 for node:fs and node:child_process. npm-generated correction with exact dev-only @types/node 22.14.0 passed [run 47158709644](https://github.com/ksandig/lovelace-ledvance-lights/actions/runs/47158709644). Both files uploaded together at 0d9fb8a and verified:
  - package.json SHA-256 d6471722f4a8ec330a6860d7c16a904525c5a74c5bcc98ad98221f4d6e7dcf7e
  - package-lock.json SHA-256 c4ddc22546f2fa8a2e68754245c9966884658e5e0a4dd03b49d21ccda6b84848
- Temporary preparation workflows removed. Permanent CI and reproducibility workflow retain read-only repository permissions.
- [Reproducibility run 47159591458](https://github.com/ksandig/lovelace-ledvance-lights/actions/runs/47159591458): independent jobs 144443038464 and 144443038932, compare job 144443240767, all successful. Source feb061b0879d1fe368a98854045afc7e7049e6e9. Both JS files SHA-256 f05d8edeb0bf55f0a2d74c5885671658006b498f285be44044166bc532a385ca. Embedded source revision, unchanged lockfile, both artifact file checksums and bytewise cmp verified. ZIP archive hashes differ; the JS payloads match. [Regular CI 47159591317](https://github.com/ksandig/lovelace-ledvance-lights/actions/runs/47159591317) passed. This proves reproducibility for the tested source and environment, not all OSes or future runner images.
- Local build: use Node 22.14.0 and npm 10.9.2, run npm ci, npm test, npm run build from a clean Git checkout. Output dist/lovelace-ledvance-lights.js. Dirty working trees are not certified by the commit identifier; use clean checkouts for official builds.

## Backend

- constraints_test.txt contains 140 exact package versions recovered from successful [F13 CI 47150875052](https://github.com/ksandig/hass-ledvance/actions/runs/47150875052). Python 3.13.18, Ubuntu 24.04, Home Assistant 2026.2.3, pytest 9.0.0, pytest-homeassistant-custom-component 0.13.316, TinyTuya 1.21.2, PyCryptodome 4.7.0. Constraints apply only to test installs, not integration runtime or minimum supported HA version.
- Main CI uses requirements_test.txt with constraints_test.txt, pip check and pip freeze. Standalone scene CI uses the same exact Python version. Local Linux x64: create a clean Python 3.13.18 virtual environment; python -m pip install -r requirements_test.txt -c constraints_test.txt; python -m pip check; python -m pytest tests/; python -m unittest discover -s tests -p 'test_scene_*.py' -v.
- Commits 705ac0c (constraints), 19d07ca (main tests), 4584dc5 (scene tests). Validation at 4584dc55595956d7ccbac8075f1f6e30bf7cd938: [218 tests and 173 subtests, pip check clean](https://github.com/ksandig/hass-ledvance/actions/runs/47160046818); [66 standalone scene tests](https://github.com/ksandig/hass-ledvance/actions/runs/47160046864); [Hassfest](https://github.com/ksandig/hass-ledvance/actions/runs/47160046872); [HACS validation](https://github.com/ksandig/hass-ledvance/actions/runs/47160047179). All four passed.
- Constraints are version pins, not a fully hash-locked wheel manifest; pip itself and runner image revision are not pinned. Refresh intentionally and revalidate on dependency updates. Runtime manifest unchanged (0.4.2).

## Completion and next step

E2c.8b technical acceptance complete. No functional changes to light/scene control; no new live functional acceptance performed for this build-only phase. E2c.8c packaging is next, subject to project lead direction. HACS installation/migration and release approval remain separate gates. Target versions remain planned backend 0.5.0 and frontend 0.1.0; API v1 unchanged. No publication authorized.
