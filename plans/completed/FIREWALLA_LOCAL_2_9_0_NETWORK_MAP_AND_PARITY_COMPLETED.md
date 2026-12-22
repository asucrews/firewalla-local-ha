# Firewalla Local 2.9.0: network map support and Gold/AP parity (#11, #12)

Branch `feat/network-map-and-parity` from `main` (2.8.0). All read-only.

## Goal and scope

1. #11: give a topology integration (the live box runs SNMP Network Manager 0.1.7) what it needs to
   place Wi-Fi clients under the AP and the AP under its parent. That integration reads only:
   - `device_tracker` states that are `home`, with attribute `mac` (client) plus `ap_mac` (or
     `bssid` / `access_point`); it skips trackers with `is_wired: true`;
   - the AP's HA device found by a `mac` connection in the device registry;
   - a sensor on the AP device whose entity ID ends in `_uplink_mac`, state = parent MAC.
2. #12: expose data the payload already has as real sensors so the Gold and the AP have the same
   level of detail.

Out of scope: switches (no live data, #3), changing the topology integration, wired-client trackers.

## Payload facts (2.7.0 dump)

- `hosts[].staInfo` (57 Wi-Fi hosts): `assetUID` (= AP asset id, MAC-shaped, same as the
  `networkConfig.apc.assets` key), `bssid`, `ssid`, `band`, `channel`, `rssi`, ... `hosts[].mac`.
- AP live (`assets.<id>`): `activeUplink` "eth1.48" (port + VLAN); `lldp.entries[]` with `port`
  "eth1", `chassis_id` (neighbor MAC), `sys_name`; `eths.<port>`: `connected` bool, `linkSpeed`
  int (absent when down), `txBytes`, `rxBytes`, `linkState` ("forwarding"/"disabled"), `crc`;
  `ecmConnCount` int; `loadAvg` "2.22 2.19 2.10"; `freeOverlayfs` 0.8057 (fraction).
- Gold: `nicStates.<ethN>`: `speed` "2500" (str), `carrier` "1"/"0" (str), `duplex`, `rxError`,
  `txError`, `crcError`, `linkDown` (ints, cumulative); `fanSpeed` "-1" (str; -1 = no fan on this
  model). System Status already computes `cpu_usage_1m`, `memory_usage_percent`,
  `memory_free_mb`, `uptime_seconds`, `disk_usage_percent_by_mount` (6 mounts), `ports`.
- Device registry today: Firewalla Local devices have no `mac` connections. The Gold's MAC is
  already owned by a UPnP device.

## Decisions

D1 (user). Device MACs: add `(CONNECTION_NETWORK_MAC, <asset mac>)` to the AP and switch devices.
    Never add a MAC another device already owns (check the device registry first; HA raises
    `DeviceConnectionCollisionError`); log at debug and skip. The Gold device is not changed.
D2 (user). AP "Uplink MAC" sensor (diagnostic, enabled, translation key `ap_uplink_mac`, unique
    ID `ap_<asset_id>_uplink_mac`), only for APs. Value: `chassis_id` (formatted MAC) of the LLDP
    entry whose `port` equals the port part of `activeUplink` (text before the first `.`); None if
    no match. The resulting entity ID must end in `_uplink_mac` (it does with has_entity_name and
    the name "Uplink MAC"; test it).
D3 (user). Wi-Fi client trackers for the network map:
    - New option `wifi_client_trackers` (bool, default on; absent on old entries = on) in the
      options flow, with translations.
    - When on, one tracker per host MAC that has `staInfo` with an `assetUID` that resolves to a
      configured AP. Same class and unique ID scheme as the hand-picked trackers
      (`build_entity_unique_id(object_id=mac, suffix=device_tracker)`), so a MAC that is both
      picked and on Wi-Fi gets one entity, with picked behavior.
    - Auto (not picked) trackers: hidden by default (`_attr_entity_registry_visible_default =
      False`), enabled by default (override `entity_registry_enabled_default`; HA's ScannerEntity
      default would disable them), no tracked-client device created (they attach to an existing
      device with that MAC only through HA's stock ScannerEntity logic).
    - Auto tracker state: `home` iff the host currently has matched `staInfo`; otherwise
      `not_home`. Picked trackers keep their existing presence rule.
    - Attributes on every tracker while the host has matched `staInfo`: `ap_mac` (AP asset MAC,
      formatted), `bssid` (formatted), `access_point` (AP name), `ssid`, `band`, `is_wired: false`.
      When not on Wi-Fi these keys are absent (not None), so a topology tool never sees a stale AP.
      Existing attributes unchanged; `mac`/`ip`/`host_name` come from ScannerEntity.
    - New Wi-Fi MACs seen on a refresh are added without a reload (track added MACs).
    - Reconcile at setup: remove auto tracker registry entries (not picked) whose MAC is no longer
      in `hosts`, and all auto ones when the option is off. Never touch picked ones.
D4 (user). Gold health sensors on the router device: CPU usage (%), Memory usage (%), Uptime
    (timestamp, like the AP), Disk usage per mount (% , one sensor per mount in
    `disk_usage_percent_by_mount`, diagnostic, name "Disk usage {mount}"), Fan speed (rpm) only
    when `fanSpeed` parses to an int >= 0 at setup (not created on the live box). Same values the
    System Status attributes use; the attributes stay (no removal).
D5 (user). Gold port entities per `nicStates` port: binary sensor "Port {port}" (connectivity,
    on iff `carrier == "1"`, attribute `duplex`), sensor "Port {port} speed" (Mbit/s, int from
    `speed`; None when not a positive int), sensor "Port {port} link drops" (`linkDown`,
    total_increasing, diagnostic), sensor "Port {port} errors" (`rxError + txError + crcError`,
    total_increasing, diagnostic). Ports sorted by name.
D6 (user). AP Ethernet port entities per `eths` port: binary sensor "Port {port}" (connectivity
    from `connected`, attribute `link_state`), sensor "Port {port} speed" (`linkSpeed`, Mbit/s,
    None when absent), sensors "Port {port} transmitted" / "received" (bytes, data size,
    total_increasing, icon `mdi:swap-vertical`).
D7 (user). AP extras: "Active connections" (`ecmConnCount`, measurement), "Load average" (first
    number of `loadAvg`, measurement, attributes `load_5m`, `load_15m`), "Free storage" (%,
    `freeOverlayfs * 100`, diagnostic).
D8. Unique IDs: Gold entities use the router entity scheme already used for System Status-level
    entities; AP entities use `ap_<asset_id>_...` so the D12 AP reconcile keeps them. No existing
    unique ID or entity ID changes.
D9. Version 2.9.0. Docs: USER_GUIDE sections for the network-map trackers (what the attributes
    are for, hidden by default, option), Gold health/ports, AP ports/extras; README list.

## Allowed visible changes

- ~57 new hidden `device_tracker` entities (one per Wi-Fi client), more as clients appear.
- AP and both switch devices gain a MAC connection (device page shows it). No device merges.
- AP: Uplink MAC, 2 ports x 4 entities, 3 extras (12 new). Gold: CPU, Memory, Uptime, 6 disk,
  4 ports x 4 (25 new; no fan on the live box).
- New option in the options flow.
- Nothing else: existing entities, attributes, unique IDs, entity IDs unchanged.

## Verification

V1. ruff check/format, mypy (`/tmp/claude-1000/fw-venv-314`), pytest (`/tmp/claude-1000/fw-venv`),
    release packaging tests.
V2. Tests, synthetic only: D1 skip when MAC owned elsewhere; D2 uplink match/no-match and entity
    ID suffix; D3 tracker creation, dedupe with picked, hidden+enabled defaults, home/not_home,
    attributes present/absent, dynamic add, reconcile removal rules, option off; D4–D7 values,
    None/garbage handling (`fanSpeed` "-1", non-numeric `speed`, missing `linkSpeed`, bad
    `loadAvg`); reconcilers keep every new entity.
V3 (live, after release): trackers present and hidden, `home` with `ap_mac` = AP MAC; AP device
    shows its MAC; Uplink MAC = Gold-side MAC; new Gold/AP sensors have sane values; SNMP Network
    Manager map shows Wi-Fi clients under the AP after its next refresh; no new log errors.

## Tasks in order

T1. D1 device MACs, tests. One commit.
T2. D2 AP Uplink MAC sensor, tests. One commit.
T3. D3 Wi-Fi client trackers (option, trackers, attributes, dynamic add, reconcile), tests. One commit.
— CP1: T1–T3. Stop and report.
T4. D4 Gold health sensors, tests. One commit.
T5. D5 Gold port entities, tests. One commit.
T6. D6 + D7 AP ports and extras, tests. One commit.
T7. D9 docs + version 2.9.0. One commit.
— CP2: T4–T7. Stop and report.
T8 (coordinator): merge, tag 2.9.0, zip, release.

## Checkpoints

- CP1: commits, V1, V2 names, sample tracker state + attributes (synthetic), device connections
  before/after, the uplink sensor's entity ID.
- CP2: commits, V1, V2 names, full list of new entities (name, unique ID, class, unit) for a
  synthetic Gold + AP fixture.

## Gotchas

- HA's `ScannerEntity.entity_registry_enabled_default` disables trackers with no matching device;
  auto trackers must override it or the map sees no state (disabled = no state; hidden is fine).
- Adding a connection owned by another device raises; check first.
- Don't put a stale AP on a tracker: AP attributes only while `staInfo` is present.
- Entity ID of the uplink sensor must end in `_uplink_mac` (the topology tool matches the suffix).
- Gold string fields (`speed`, `carrier`, `fanSpeed`) are strings; parse defensively, `bool` is
  an `int`.
- Translation/vocabulary guard tests: every new key, purpose, attribute and icon must line up.
- The AP reconcile (D12) keeps the `ap_<asset_id>_` prefix; check the router-side reconcile (if
  any) keeps the new Gold entities.
- Fixtures synthetic only; this fork is public. Don't log payload contents or MACs above debug.

## Review log

- 2026-12-22 CP1 (T1–T3, 046fbc2..69f7d48). Pre-review (Sonnet): PASS, 0 blocking. Review (Opus,
  Codex fallback): APPROVED, 0 blocking; pytest 793 passed. Accepted change outside the allowed
  list: both device-prune loops now delete only this entry's own tracked-client / AP devices
  (auto trackers link the entry to foreign devices sharing a MAC; the old loops would have
  stripped those). Follow-ups:
  - When reconcile removes an auto tracker whose device is foreign with no other Firewalla
    entities, also unlink the config entry from that device (today it stays listed, harmless).
  - Unpicking a MAC that is still on Wi-Fi re-creates its tracker as auto, maybe with a new
    entity ID (not possible live: nothing picked).
  - V3: confirm an offline Wi-Fi client goes `not_home` (depends on Firewalla dropping staInfo).
  - D1: if another integration later registers a device with an AP/switch MAC, HA merges it
    into the Firewalla device. Watch in V3.
  - Nits: stale comment above the AP prune loop; defensive getattr for wireless_manager.
- 2026-12-22 CP2 (T4–T7, 0fc8de9..6796fbe). Pre-review (Sonnet): PASS, 0 blocking. Review (Opus,
  Codex fallback): APPROVED, 0 blocking; pytest 798 passed. Follow-ups:
  - Gold Uptime can flip by one minute (refresh time taken after the extra usage calls).
  - Mount slug collisions (`/` vs `/root`, `_` vs `/`); synthetic only.
  - Port errors total should be None unless all three counters parse.
  - Mounts/ports appearing after setup need a reload (same as AP bands).
  - USER_GUIDE AP section: Free storage and Uplink MAC bullets mis-indented under Port.

## Done

2.9.0 released and verified live 2026-12-22: 57 hidden enabled trackers home with ap_mac; AP/switch MAC connections; Uplink MAC = Gold port MAC; Gold and AP sensors sane (Gold had just rebooted, uptime matched). #11, #12 closed; follow-ups #13.
