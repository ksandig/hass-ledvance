# E2c.8f — Publication and HACS acceptance

Released 2026-12-04 (Europe/Berlin): [backend 0.5.0](https://github.com/ksandig/hass-ledvance/releases/tag/0.5.0) at 19f4b198c83980bff85836a265a976573eb917ec; [frontend 0.1.0](https://github.com/ksandig/lovelace-ledvance-lights/releases/tag/0.1.0) at fbb4f84aa128a5d5be4c2f6fee5c36dfe5522ea4. GitHub release asset digests matched prepared release references: backend ZIP f6014c63322ed4bdea6e3ec3bc38c16b524c71fb9fa7ba065bdd9dac3ace618a, frontend JS 23f164cc673a696c7c3ed58e65ab198f26253465dc10f613de47f6991fe3d663. Independent re-download from the public releases was not completed; distinguish metadata comparison from byte-level audit.

Official HACS validation after publication: [backend 10/10](https://github.com/ksandig/hass-ledvance/actions/runs/47224312073), [frontend 8/8](https://github.com/ksandig/lovelace-ledvance-lights/actions/runs/47224459928). Main frontend HACS [passed](https://github.com/ksandig/lovelace-ledvance-lights/actions/runs/47225474226). No checks ignored.

## Operator-reported practical acceptance
HA Core 2026.12.0, backend 0.5.0 / 19f4b198, frontend 0.1.0 / fbb4f84. 20 OK, 0 NOK, 0 deferred, 0 open; no observations supplied.

| ID | Check | Result |
| --- | --- | --- |
| H01 | Current full backup | OK |
| H02 | Previous backend and frontend files secured for rollback | OK |
| H03 | HACS recognizes backend release 0.5.0 | OK |
| H04 | Backend download/redownload successful | OK |
| H05 | HA restart successful | OK |
| H06 | Integration reports 0.5.0 | OK |
| H07 | Existing config entry loads without reauthentication | OK |
| H08 | Devices, entity IDs and areas unchanged | OK |
| H09 | User scenes and Tuya catalog retained | OK |
| H10 | Native light control and OEM scenes work | OK |
| H11 | Custom Dashboard repository added | OK |
| H12 | HACS recognizes frontend release 0.1.0 | OK |
| H13 | Official frontend download successful | OK |
| H14 | Correct HACS resource; no duplicate | OK |
| H15 | Build identity fbb4f84 confirmed | OK |
| H16 | Existing card configuration unchanged | OK |
| H17 | White, colour and scene modes work | OK |
| H18 | Basic and Advanced editors work | OK |
| H19 | No new relevant browser or HA errors | OK |
| H20 | Both versions correctly shown installed in HACS | OK |

Combined E2c.8 practical acceptance 126/127 (90/91 candidate, 16/16 upgrade, 20/20 HACS); one restricted-user negative live check deferred, no reported failures. T01 backup group collectively confirmed. Full backup restore, clean install, uninstall, direct upstream-to-0.5.0 migration and central catalog discovery not certified. This is operator-reported acceptance, not independent access to the HA instance. Catalog admission is separate from custom repository installation.
