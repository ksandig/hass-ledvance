# E2c.9 — Marketplace readiness

Preflight 2026-12-04, catalog source [8d8d745](https://github.com/hacs/default/tree/8d8d745fc824f5b03bf0fb7cf1de9e857ad49ca5). Both repositories public, MIT, descriptions/topics/issues present; HACS actions without ignore; backend Hassfest present. Existing published versions 0.5.0 and 0.1.0 unchanged during E2c.9b.2/3.

## Changes and evidence
- Backend brand icon original 256x256 (blob 3bb123ed9faf1467b23a6666c65017a8c1cddb9f) also used as standard logo; original 512x512 logo (76f4f2aa0107b78424640d9412fc0092d9330a9c) retained as logo@2x.png. Both motifs visually inspected from the matching installation ZIP. No resampling. Strict catalog Hassfest rejects BRAND_IMAGES warnings; fresh CI verification required.
- Frontend README embeds four original screenshots; gallery of eight original PNGs retained. My Home Assistant hacs_repository links in both READMEs with category integration/plugin. Marketplace exclusion comments hide badges, installation mechanics and developer material; visible safety and migration instructions retained.
- [Publication acceptance](e2c8f-publication-acceptance.md) records H01–H20.
- Source catalog all seven categories, blacklist, removed and blocked publishers checked; neither repository found. Core component path hass_ledvance absent at Core 2026.12.0 and dev. Exact next.home-assistant.io/integrations.json and full live data-v2.hacs.xyz checks not confirmed; repeat before submission.
- [Catalog checks](https://github.com/hacs/default/blob/8d8d745fc824f5b03bf0fb7cf1de9e857ad49ca5/.github/workflows/checks.yml) and [PR template](https://github.com/hacs/default/blob/8d8d745fc824f5b03bf0fb7cf1de9e857ad49ca5/.github/PULL_REQUEST_TEMPLATE.md) require individual repository additions, editable PRs, successful validation and subsequent release. Submit from owner account, no requested reviews, casefold sort, one new entry per PR.
- Existing frontend 0.1.0 first successful HACS validation followed publication; next release must follow successful checks. Backend brand correction likewise needs a separately approved release. No new versions authorized yet.
- CONFIG_SCHEMA and categories warnings are separate decisions; not changed. No functional source, tests, dependencies or manifests modified by this scope.

## Gates
Fresh CI on Marketplace branches, no BRAND_IMAGES warning, GitHub/Marketplace rendering and actual button behavior, complete live catalog/domain checks, version bump and release approval, final package validation, merge/publication approval, then separate hacs/default fork/PR approval. No central catalog submission yet. No guarantee of acceptance or review timing.
