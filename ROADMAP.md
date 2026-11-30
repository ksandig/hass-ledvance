# Roadmap

## Architecture principles

- Local first: prefer LAN communication.
- Cloud optional: no automatic cloud access in LAN-only mode after initialization.
- Device native: expose supported device features, including native countdown where supported.
- Application agnostic: application-specific automations belong in Home Assistant, not this integration.
- YAGNI: avoid features without a concrete use case.

## Milestones

- E1a/E1b: local communication and operating modes; released in 0.2.0.
- E1c: cloud MQTT feasibility research archived; no production MQTT implementation.
- E2: explicit device synchronization; 0.3.0 release candidate in validation.
- F: native scenes and effects.
- G: sauna timer moved to a separate Home Assistant automation project.
- H: documentation.
