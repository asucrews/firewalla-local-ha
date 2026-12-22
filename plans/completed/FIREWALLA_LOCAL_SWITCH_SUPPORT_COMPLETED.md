# Switch support, phase 1: switches as switches, port VLANs, controller settings

Branch: `feat/switch-support` on `asucrews/firewalla-local-ha`, from `main` (2.6.1). Fork only.
Issues: #4 (present switches as switches), #5 (per-port VLAN config), #6 (global settings).
Release: `2.7.0` (new read-only features; plain semver, manifest and pyproject match).
Phase 2 (live switch data) waits on #3 (a 2.6.1+ diagnostics dump); nothing here depends on it.

## Goal and scope

Firewalla switches (model `fwsw-*`) are listed under `networkConfig.apc.assets` with the APs.
Since 2.6.1 each switch has only the AP status binary sensor: named "AP Status", carrying AP
attributes that are always empty for a switch. The payload also has each switch's per-port VLAN
config and controller-wide switch/Wi-Fi flags that aren't exposed.

In scope, all read-only:
1. #4: the switch's existing status entity becomes a switch status (name, purpose, attributes).
2. #5: per-port VLAN config as attributes on that switch status entity.
3. #6: controller-wide flags as attributes on the router's System Status entity.

Out of scope: any write (port VLAN or setting changes), live switch data (#3), new entities,
the AP entities.

## Payload facts (2.6.0 diagnostics, one switch visible because 2.6.0 merged MAC keys)

- `networkConfig.apc.assets.<asset_id>` for a switch: `model` ("fwsw-B"), `ver` ("0.6.35", str),
  `iVer` ("1.11.2", str, meaning unconfirmed), `ip` (str), `uid` (str), `templateId`
  ("ap_default"), `publicKey`, `sysConfig` (`name`, `timezone`, `pauseWifi`, empty `channel` and
  `txPower` objects), `switchSysConfig.portSettings`.
- `switchSysConfig.portSettings`: object keyed by port number as a string ("2" … "10"; port "1"
  absent on this switch, likely the uplink). Each value: `pvid` (int), `untagged` (list[int]),
  `tagged` (list[int]), `app` (object with `lanUid`, a network UUID).
- `lanUid` is the same UUID Firewalla uses for the network elsewhere (`hosts[].intf`,
  `networkProfiles` keys), so it resolves to a network the integration already knows
  (`integration_manager.get_networks()`, `FirewallaNetwork.uuid` / `.name`).
- `networkConfig.apc.globalSysConfig`: `stp` = `{enable: bool, protocol: str ("rstp")}`,
  `stormControl` (bool), `flowControl` (bool), `lldpd` = `{enabled: bool}`, `autoSteer` (bool),
  `autoOptimizeWifi` = `{enabled: bool, cron: str, radios: list[str]}`, `useDfsChannels` (bool),
  `maxComp` (bool, meaning unknown), `disLegacyConfig` (object, meaning unknown).

## Decisions

1. D1 (user): the switch status entity is renamed to a switch status (translation key
   `switch_status`, English name "Switch Status"), with switch attributes and no AP-only attributes.
   Same class family, same unique ID (`ap_<asset_id>_system_status`), same entity ID and history.
2. D2 (user): per-port VLAN config is attributes on the switch status entity, not new entities.
3. D3 (user): controller flags are attributes on the router's existing System Status binary sensor.
4. D4 (planner): "is a switch" = model starts with `fwsw` (case-insensitive, stripped), via a helper
   on `FirewallaAccessPoint` next to 2.6.1's `is_access_point`. Everything else keeps today's AP
   status behaviour exactly.
5. D5 (planner): switch status attributes: `switch_name` (sysConfig.name), `switch_model`,
   `firmware_version` (`ver`), `ip_address` (`ip`), `ports` (sorted list of port numbers present in
   portSettings, as ints). `iVer` is not exposed (meaning unconfirmed). Plus the shared purpose/
   integration attributes from `build_state_attributes` with a new purpose key `purpose_switch_status`.
   `is_on` unchanged (present in the payload).
6. D6 (planner): per-port attributes, for each port in `portSettings`, sorted numerically:
   `port_<n>_pvid` (int|None), `port_<n>_untagged` (list[int]), `port_<n>_tagged` (list[int]),
   `port_<n>_network` (network name resolved from `app.lanUid`, else None). Non-numeric port keys and
   non-dict values are skipped; non-int list items dropped. These attributes are static config, so
   they stay recorded (no `_unrecorded_attributes`).
7. D7 (planner): router System Status new attributes, None when `apc.globalSysConfig` is missing:
   `stp_enabled` (bool), `stp_protocol` (str), `storm_control` (bool), `flow_control` (bool),
   `lldp_enabled` (bool), `wifi_auto_steer` (bool), `wifi_auto_optimize` (bool),
   `wifi_dfs_channels` (bool). `maxComp`, `disLegacyConfig`, the auto-optimize cron and radios are not
   exposed (unclear meaning / not useful as state). Names must not clash with existing System Status
   attributes (checked: none of these exist today).
8. D8 (planner): version `2.7.0`.

## Allowed visible changes

- Switch devices: the status entity's name changes from "AP Status" to "Switch Status" (entity ID
  unchanged). Its attributes change: AP-only attributes removed for switches (`ap_name`, `ap_model`,
  channels, tx power, widths, `client_count`, `led`, `country`, `mesh_mode`, `timezone`,
  `pause_wifi`, `disable_acl`, firmware/backhaul/health/upstream fields); added D5 and D6 attributes;
  `purpose` becomes `purpose_switch_status`.
- Router System Status entity: D7 attributes added. Nothing removed or renamed.
- No change to AP entities, SSID entities, watched devices, other unique IDs, services, config flow.

## Verification

- V1: `ruff check .`, `ruff format --check .`, `mypy custom_components/firewalla_local`
  (`/tmp/claude-1000/fw-venv-314`), full `pytest tests/ -q` (`/tmp/claude-1000/fw-venv`). All pass.
- V2 tests (synthetic only): payload with one AP (`fwap-F`) and two switches (`fwsw-B`): AP status
  entity unchanged (name, attributes, unique ID); each switch has "Switch Status" with D5/D6
  attributes and no AP attributes, same unique ID as before; `port_<n>_network` resolves a known
  network UUID and is None for an unknown one; ports sorted numerically (2, 3, …, 10); malformed
  portSettings (non-dict, non-numeric key, non-int list items) don't raise; System Status has D7
  attributes with correct types and None when `globalSysConfig` is missing; translations exist for
  every new attribute and the new entity/purpose keys (vocabulary test passes).
- V3 (live, user, after install): both switch entities read "Switch Status" with port attributes and
  network names; AP status unchanged; System Status shows the D7 flags.

## Tasks in order

T1. #4 switch status. `managers/wireless_manager.py` (D4 helper; expose switch fields and
    portSettings parsing in the normalized view), `binary_sensor.py` (switch branch of the status
    entity: translation key, purpose, D5 attributes), `const.py`, `translations/en.json`,
    `icons.json` if the entity icon is keyed by translation key, tests. One commit.
T2. #5 port VLANs. Same files (D6), network-name resolution through the integration manager, tests.
    One commit.
T3. #6 controller flags. `managers/wireless_manager.py` (parse `globalSysConfig`), `binary_sensor.py`
    (System Status attributes), `const.py`, `translations/en.json`, tests. One commit.
T4. Docs + version. `docs/USER_GUIDE.md` (switch section, port attributes, controller flags; note
    phase 2 depends on #3), version `2.7.0` in `manifest.json` and `pyproject.toml`. One commit.
— CP1: T1–T4. Stop and report.
T5 (coordinator, after CP1 approval): merge to `main`, tag `2.7.0`, build and attach the zip.

## Checkpoints

- CP1: diff, V1 output, V2 test names, before/after attribute list for the AP status, the switch
  status and System Status entities from the synthetic fixture.

## Gotchas

- The status entity's unique ID and entity ID must not change; only the translation key (name),
  purpose and attributes differ for switches. Check that changing `_attr_translation_key` per
  instance works with the entity naming in this repo (has_entity_name) and doesn't alter the
  registry entity ID.
- The D12 reconcile from 2.6.0 and the 2.6.1 switch rule must still keep the switch status entity.
- Type-check every payload value; `bool` is an `int` (exclude it for `pvid` and VLAN lists).
- Fixtures synthetic only; this fork is public. Don't log payload contents.
- The vocabulary/translation guard tests require an `en.json` entry for every attribute.

## Review log

- 2026-12-22 CP1 (8435065..b665632). Pre-review (Sonnet): PASS, 0 blocking. Review (Opus, Codex
  fallback): APPROVED, 0 blocking. ruff, mypy clean; pytest 783 passed. Follow-ups (non-blocking):
  - Cache the network-name lookup once per refresh instead of per attribute build.
  - V3: confirm `port_<n>_network` resolves on every live port (inventory drops bridge-member
    VLAN interfaces; a lanUid pointing at one would give None).
  - Port keys "02" and "2" would both map to port 2 (not seen live).
  - Dynamic `port_<n>_*` attributes have no en.json entries (vocabulary test forbids keys without
    ATTR_ constants); documented in USER_GUIDE instead. Accepted.
  - README.md does not mention switch status yet.
  - New installs get `..._switch_status` entity IDs; upgraded installs keep `..._ap_status`.

## Done

2026-12-22: 2.7.0 released (merge dfcc742) and verified live (V3). Both switches show
"Switch Status" with model fwsw-B, firmware, IP, ports 2-10; every port_<n>_network resolves
(no None), so the bridge-member VLAN concern did not occur. Entity IDs kept `..._ap_status`.
System Status shows all eight controller flags with the expected values. AP status unchanged.
#4, #5, #6 closed. Remaining follow-ups (review log) go to the follow-up issue.
