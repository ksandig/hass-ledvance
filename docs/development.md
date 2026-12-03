# Backend development

This guide describes the development branch for the planned 0.5.0 release. The integration manifest reports the approved candidate version 0.5.0; publication remains pending. Work in a feature branch; merging, tagging and publishing require separate approval.

## Architecture

The integration lives in custom_components/hass_ledvance. It is a Home Assistant custom component, not a standalone server. The companion dashboard card is a separate repository and communicates through HA, never directly with devices.

| Module | Responsibility |
| --- | --- |
| __init__.py, config_flow.py | HA entry lifecycle, setup/unload, configuration and operating-mode options |
| coordinator.py | DataUpdateCoordinator, device inventory/cache, state refresh, LAN discovery, command coordination and confirmation |
| api.py | Mobile HTTPS API and cloud device metadata/state |
| local_control.py | Local command transport, response validation and readback |
| schema_parser.py | Device classification and DPS mapping from reported schema |
| light.py, switch.py, sensor.py, binary_sensor.py, number.py | Native HA entities and device capabilities |
| scene_codec.py, scene_validator.py | Lossless DP25 wire format and semantic authoring validation |
| scene_library.py, scene_catalog.py | Tuya preset import and immutable bundled OEM catalog/profile selection |
| scene_storage.py, scene_storage_ha.py | User scenes and cached device catalogs; HA Store adapter |
| scene_effects.py, scene_commands.py | Native effect names, payload identity and scene command construction |
| scene_permissions.py, scene_services.py, scene_websocket.py | HA authorization, scene actions and versioned API v1 |

Entity commands flow through the coordinator and selected transport. Hybrid prefers LAN and falls back only on confirmed connection failure; uncertain writes must not be blindly repeated. LAN-only must not introduce automatic cloud access after initialization. Cloud-only must not initiate LAN polling/discovery. Explicit device synchronization is an intentional exception to LAN-only cloud isolation.

Keep wire decoding distinct from semantic authoring validation. Preserve unedited DP25 fields and block order. The OEM library is immutable and separate from user storage; gate OEM support on the confirmed device profile and writable DP mapping. Keep scene IDs stable and distinguish localized display labels from command aliases. Do not silently change the v1 API or storage schema. Shared-library writes require the existing HA permission checks.

See [scene engine](scene-engine.md), [configuration](configuration.md), [B03 acceptance](b03-acceptance.md) and [OEM research](oem-catalog-research.md) for detailed contracts and evidence limits.

## Local reference tests

Use a clean Linux environment, preferably matching CI (Ubuntu 24.04, Python 3.13.18). From the repository root:

```sh
python3.13 --version
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements_test.txt -c constraints_test.txt
python -m pip check
python -m pip freeze
python -m pytest tests/ --cov=custom_components/hass_ledvance --cov-report=xml --cov-report=term-missing -v
python -m unittest discover -s tests -p 'test_scene_*.py' -v
```

Ensure the reported Python patch version is 3.13.18. The constraints file pins the reference test environment (HA 2026.2.3, pytest 9.0.0, pytest-homeassistant-custom-component 0.13.316, TinyTuya 1.21.2, PyCryptodome 4.7.0). It is not a runtime dependency lock or a hash-locked wheel manifest. Do not apply it to the minimum-HA environment or copy it into the runtime manifest. Refresh pins intentionally and rerun validation. Pip and the runner image revision are not fixed.

## Minimum HA compatibility

Create a separate clean Python 3.13.18 virtual environment:

```sh
python3.13 -m venv .venv-min-ha
source .venv-min-ha/bin/activate
python -m pip install 'homeassistant==2025.8.0' 'pytest-homeassistant-custom-component==0.13.269' 'pycares==4.9.0' -r requirements_test.txt
python -m pip check
python -m pip freeze
python -c "from importlib.metadata import version; assert version('homeassistant') == '2025.8.0'"
python -m pytest tests/ -v
```

The test-only pycares pin avoids the historical aiodns incompatibility. Remaining dependencies are resolver-selected and logged. Do not suppress failed tests to claim compatibility. OptionsFlowWithReload requires HA 2025.8.0; see [minimum-version evidence](e2c8c-backend-package.md).

## CI workflows

| Workflow | Purpose | Trigger |
| --- | --- | --- |
| [tests.yaml](../.github/workflows/tests.yaml) | Reference tests, pip check/freeze, coverage | PR, main push |
| [scene-tests.yml](../.github/workflows/scene-tests.yml) | Standalone scene unit tests | PR, manual dispatch |
| [minimum-ha.yml](../.github/workflows/minimum-ha.yml) | Separate minimum HA test environment | PR, manual dispatch |
| [hassfest.yaml](../.github/workflows/hassfest.yaml) | HA integration validation | PR, main push |
| [hacs.yaml](../.github/workflows/hacs.yaml) | HACS integration validation | PR, main push |
| [release-candidate.yml](../.github/workflows/release-candidate.yml) | Tested tracked-file installation ZIP | PR targeting main, manual dispatch |

The reference suite includes the isolated package test in tests/test_install_package.py. Coverage upload is nonblocking; inspect its warnings separately. The standalone scene count overlaps the main suite, so do not sum them as independent tests. Regular PR jobs may test GitHub's merge reference; the candidate workflow explicitly selects the PR head SHA or dispatch SHA.

## Reproducible packaging and candidates

There is no backend compilation step. The installable component is the complete tracked custom_components/hass_ledvance directory, including LICENSE, manifest, translations, services, brand assets and OEM JSON. Never include local caches, credentials, development fixtures or raw research data.

For a local archive from a clean approved commit, run:

```sh
git status --short
git rev-parse HEAD
git archive --format=zip -o hass-ledvance-install.zip HEAD custom_components/hass_ledvance
sha256sum hass-ledvance-install.zip
```

The official candidate workflow runs the reference tests, archives tracked files, compares every archived file byte-for-byte against Git, compares the installed license to the root license, and executes the isolated production catalog/codec check from an extracted ZIP. It uploads backend-release-candidate containing hass-ledvance-install.zip, SHA256SUMS and source-revision.txt. Download and independently verify the expected revision and checksum (sha256sum -c SHA256SUMS); inspect archive contents and the Git ZIP comment. The archive is for manual testing, not the future HACS release mechanism. GitHub artifacts expire; retain approved copies securely.

Tracked content is reproducible for a defined commit; byte-identical ZIP generation across different Git versions and environments has not been independently certified. See [reproducible environment](e2c8b-reproducible-build.md) and [packaging acceptance](e2c8c-packaging-acceptance.md).

## Contribution and release gates

Keep changes focused, add regression tests, preserve integration domain, entity identities and data unless an explicit migration is approved. Never commit account credentials, device IDs, local keys, tokens, private logs, raw APKs or HA storage. Redact examples. Preserve existing license notices and document provenance of new dependencies or data.

Review CI logs and candidate integrity, then perform relevant real-device tests. Automated tests and static storage checks do not replace practical HA installation, migration, backup and rollback acceptance. See [installation](installation.md), [compatibility](compatibility.md), [changelog](../CHANGELOG.md) and [roadmap](../ROADMAP.md). Regenerate final candidates after approved version and documentation changes. Publication requires explicit approval; backend first, then companion frontend.

### HA 2026.12 compatibility lane

Separate workflow `.github/workflows/ha-2026-12.yml` uses Python 3.14.2, HA 2026.12.0 and pytest-homeassistant 2026.12.0, with test-only import adaptation and isolated config-flow entry setup in the disposable checkout. Network guards remain active. Reference and minimum lanes remain unchanged. See [upgrade acceptance](e2c8e-ha-upgrade.md).
