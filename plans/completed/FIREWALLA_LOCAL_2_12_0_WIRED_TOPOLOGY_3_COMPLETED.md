# Firewalla Local 2.12.0: wired switch topology (#3)

Branch `feat/2-12-0-wired-topology-3`, from `main` (2.11.0, c90c9e0). Issue #3 (reopened). Wi-Fi extras
are #18–#21 and are out of scope. The SNMP Network Manager side (wired host → switch port edges, and the
MoCA path) is a later, separate plan in that fork; this plan only fixes the contract it reads (see
"Interface for SNMP Network Manager").

Status: COMPLETED 2026-12-23. 2.12.0 released (merge ef8bdf5), installed and verified live (V4). Follow-ups #22 (switch telemetry), #23 (review notes).

## Goal and scope

The Firewalla app shows which host sits on which Firewalla switch port. The data comes from the box's
FWAPC service, `GET /status/wired_station` (`info.tree`), which the box returns inside `init` when the
request carries `fwapcOps`. This integration sends `fwapcOps` only in the pairing init
(`async_get_pairing_runtime_init_payload`), and that payload is used once, on the first refresh after
pairing. The coordinator poll (`async_get_runtime_init_payload`) sends none. So `switchTopology` is
never in the polled payload or in diagnostics.

In scope:
1. Poll `/status/wired_station` and `/status/switch` on the runtime init, with redaction in diagnostics.
2. Capture the real shapes (user downloads diagnostics) and record them below in "Payload facts".
3. Device trackers for hosts behind a Firewalla switch publish `switch_mac`, `switch_name`,
   `switch_port` and `is_wired: true`.
4. The Switch Status entity publishes its own uplink port and the upstream node it hangs off.

Out of scope: Wi-Fi extras (#18–#21); `/switch/metrics/<uid>` (NDJSON stream, can't go through
`fwapcOps`); new entities from `/status/switch` (capture only, see D9); any SNMP Network Manager change.

### Code facts (fork, 2.11.0)

- `api/client.py`: `_PAIRING_FWAPC_OPS_KEY = "fwapcOps"`; the pairing init builds four ops
  (`stationControls`, `switchTopology` = `/status/wired_station`, `switchInfo` = `/status/switch`,
  `fwapcCountry`). `async_get_runtime_init_payload` (~line 628) sends only `get` and the include-inactive
  flag.
- `coordinator.py` ~line 258: first refresh uses the cached pairing payload if present, otherwise the
  runtime init. `last_init_payload` is the raw payload every manager reads.
- `managers/wireless_manager.py`:
  - `_build_ap_client_counts()` uses `switchTopology` **first** when present, else `staInfo`. Today it
    is effectively always `staInfo` (the tree is never polled). Once the tree is polled, the AP Clients
    sensors would silently change source. See D6.
  - `get_wireless_connections()` walks the tree, returns `()` unless APs exist, keeps only `ap_name`,
    and ignores `switch` nodes and `parent_port`.
- `binary_sensor.py` watched-host sensor (~line 1333) prefers the tree connection over `staInfo` and
  publishes `topology_connection_type`. Today that branch only runs on the first refresh after pairing.
- `device_tracker.py` `extra_state_attributes` (~line 320): Wi-Fi `ap_mac` / `bssid` / `access_point` /
  `ssid` / `band` and `is_wired: False` come from `hosts[].staInfo` via `get_matched_sta_connection`.
  Wired trackers publish no link attributes. Auto trackers exist only for Wi-Fi clients
  (`CONF_WIFI_CLIENT_TRACKERS`); wired hosts get a tracker only when the user picks them.
- `helpers/init_payload_redaction.py`: `mac`, `ssid`, `bssid` are redacted everywhere (MACs become
  consistent `**REDACTED_MAC_n**` tokens); IPv4 by pattern. `name` and `ip` are redacted only inside
  host records (`_HOST_SENSITIVE_KEYS`). **Tree node `name` values (host and switch names) would leak
  into diagnostics today.** See D5.
- Switch Status (`binary_sensor.py` ~line 650) already publishes `switch_name`, `switch_model`,
  `firmware_version`, `ip_address`, `ports`.

### Box facts (firewalla/firewalla source)

- `controllers/netbot.js` init: `fwapcOps` run in parallel with the host build, each through
  `fwapc.apiCall` with a 10 s timeout; a failure is swallowed (`.catch(() => null)`) and the key is
  simply absent. A result is stored only when `code == 200`, as `json[key] = result.body`, so the key
  holds the raw body (expected `{info: {tree: [...]}}` for `wired_station`, matching what
  `wireless_manager` already parses).
- Init results are cached in an LRU (max 20, maxAge 15 s) keyed by an MD5 of the request data (minus
  `embeddedOps`) and options. Adding ops changes the key; with a poll interval in minutes the cache
  never serves our poll, and our poll never serves the app's cached result. No effect either way.
- `api/routes/meTopology.js` `buildHops`: node fields `type` (`box` / `switch` / `ap` / `device`),
  `name`, `mac`, `ip`, `connectionType` (`wired` / `wireless`), `child_port` (the node's own uplink
  port), `parent_port` (the port on the parent node), `ssid` / `band` / `rssi` (wireless), `children`.

### Payload facts

Captured 2026-12-23 from a live 2.11.1 redacted diagnostics dump (one install with 1 box, 1 AP, 2 Firewalla switches; no names, MACs, IPs, or equipment types):

- [x] `switchTopology` (`/status/wired_station`): top-level shape is `{"info": {"tree": [ <root> ]}, "errors": []}` with exactly 1 root (`box`) and `errors: []` on a healthy poll. (Single capture; multi-poll presence not tested here.)
- [x] Node keys, types, depth, and counts:
  - Keys on every node: `type, name, mac, ip, connectionType, parent_port, child_port, children`. Wireless `device` nodes add `ssid, band, rssi`. No other free-text keys exist in the tree.
  - Depth 0: `box` (1). Depth 1: `ap` (1), `switch` (2), `device` (7). Depth 2: `device` (61: 3 and 2 wired devices on the two switches, 56 wireless devices on the AP). No deeper nesting (switches are not nested in this install).
  - [ ] Offline hosts included or excluded: not stated in the capture summary.
- [x] Switch node: `connectionType` is `"wired"`, parent is `box`, `parent_port` is `"eth3"` (string, box LAN interface), `child_port` is `"1"` (string, the switch's own uplink port). (`switch` node `mac` vs `networkConfig.apc.assets` MAC was not explicitly compared in the capture summary; `switchInfo` has 2 entries keyed by switch MAC.)
- [x] Host node under a switch: `connectionType` is `"wired"`, `parent_port` is `"2"` / `"3"` / `"4"` (1-based string port numbers matching the app), `child_port` is `""`.
- [x] Hosts on a switch's own uplink port (`parent_port == switch.child_port`): 0 children on both switches — the box already excludes them.
- [x] Hosts directly on the box or behind a non-Firewalla switch: 7 `device` nodes directly under `box` (`type: "box"`), `parent_port: "eth3"` (string), `connectionType: "wired"`.
- [x] AP node: parent is `box`, `parent_port` is `"eth2"` (string), `child_port` is `"eth1.48"` (string, uplink interface + VLAN), `connectionType` is `"wired"`. Children are 56 `device` nodes with `connectionType: "wireless"` and `parent_port` as radio interface strings (`"ath01"`, `"ath11"`, `"ath12"`, `"ath22"`). No wired hosts behind the AP in this capture.
- [ ] AP client counts (tree vs `staInfo`): 56 wireless children under the AP in the tree; `staInfo` comparison was not recorded in the capture summary.
- [x] `switchInfo` (`/status/switch`): top-level shape is `{"info": { <switch MAC>: {...}, ... }, "errors": []}`, keyed by switch MAC (not asset UID; 2 entries). Per switch:
  - Top-level keys: `ts, mac, mac_addresses, lldps, wgPubKey, sysUptime, procUptime, version, model, fwswitchLastUpdated, epoch, lastConfigHash, lastConfigTs, lastConfigApplyTs, activeBranch, ports, systemStatus, buildTime, aclCount, maxAclCount, aclNecessaryCount, aclAccountingCount, dhcpsnp, license, firmwareInfo, systemLED, faultLED, snosMd5, snosBspVersion, healthy`.
  - `mac_addresses`: switch MAC table entries `{mac, vlanId (int), portId (string "1".."10")}` (port `"1"` holds 71–76 upstream MACs; ports `"2"`–`"4"` hold 1 each).
  - `lldps`: list of `{port (string), chassis_type, chassis_id (MAC), remote_id, remote_type, sys_name, sys_description, capability_enabled {bridge, wlan_access_point, router}}`. On a shared uplink segment, port `"1"` lists several neighbours.
  - `ports`: 10 entries `{port (string), linkUp, linkSpeed (Mb/s int), poeStatus, stp {portRole, portState}, txBytes, rxBytes, tx/rx Discard/Error/Unicast/Multicast/Broadcast Frames, statsSinceTs, mtu}`, plus SFP fields on some (`connectorType, nominalBitRate, vendorOui`).
  - `systemStatus`: `firmwareVersion, modelName, deviceName (generic model string), serialNumber (redacted), macAddress, uptime, systemDateTime, budgetUtil, powerDraw, hardwareVersion, fanStatus, temperature, protocolVersion, cpuUtil {usr,nice,sys,iowait,irq,soft,steal,guest,idle}, memUtil {total,used,free,shared,buffers}`.
  - `firmwareInfo`: partition versions, image sizes, and created times.
  - Redaction gaps in 2.11.1 `switchInfo`: `mac` / `chassis_id` / `macAddress`, `serialNumber`, `license`, and tree `name`/`ip` are redacted properly, but `wgPubKey`, `lldps[].sys_name`, `lldps[].remote_id`, `lldps[].sys_description`, `lastConfigHash`, and `snosMd5` survive redaction.
- [ ] Poll duration before/after and payload byte sizes: not recorded in the capture summary.

## Decisions

D1. **Fetch on every poll, inside the same init.** Add `switchTopology` (`/status/wired_station`) and
    `switchInfo` (`/status/switch`) as `fwapcOps` to `async_get_runtime_init_payload`. Reason: the ops
    run inside the init the poll sends anyway, so there is no extra round trip; a separate, less
    frequent init would rebuild the whole host list just for the tree, which costs more. (Corrected at
    CP1: the box runs the ops before the host build, in parallel with each other, 10 s timeout each, so
    a hung FWAPC adds at most ~10 s to a poll.)
    The box's 15 s init cache doesn't interact with minute-scale polling. Share one op-builder helper
    with the pairing init so the paths and keys are defined once. Don't add `stationControls` or
    `fwapcCountry` to the poll (not needed).
D2. **Missing tree = keep last good for a short time.** An op that fails or times out is silently
    absent. If `switchTopology` is missing or malformed in a poll, keep the last good tree for up to 2
    consecutive polls, then drop it (attributes disappear). Reason: one slow FWAPC call shouldn't make
    every wired tracker's attributes flap. Store it in the wireless manager, not in
    `last_init_payload` (diagnostics shows the real poll).
D3. **Tracker attributes** (only when the host's direct parent in the tree is a `switch` node and the
    host's `connectionType` is `wired`):
    - `switch_mac`: the parent switch node `mac`, formatted with `dr.format_mac` (lowercase, colons).
    - `switch_name`: the switch name. Prefer the name from `networkConfig.apc.assets` for that switch
      (the name HA already shows on the switch device), fall back to the tree node `name`.
    - `switch_port`: the host node's `parent_port`, converted by the D14 port rule.
    - `is_wired: true`.
    The key `switch_name` matches the existing Switch Status attribute. No key uses the word `device`
    (vocabulary rule). Wi-Fi attributes are unchanged and still come from `staInfo`; when `staInfo`
    matches, the Wi-Fi branch wins and the switch keys are not added.
D4. **No switch attributes when the attachment is unknown or upstream.** A host directly on the box,
    behind a non-Firewalla switch, behind an AP's wired port, or missing from the tree gets no
    `switch_*` keys (and no `is_wired` from the tree). A host whose `parent_port` equals its switch's own
    `child_port` (the uplink port) is upstream of the switch, not attached to it: no `switch_*` keys
    (U3 = A). CP2: the box already leaves these out (0 such hosts); keep the guard anyway. The wired
    `device` nodes directly under the `box` (on the box's LAN port, behind a non-Firewalla switch) get
    nothing from the tree, and T4 never auto-creates trackers for them.
D5. **Redaction.** In `redact_runtime_init_payload`, redact `switchTopology` and `switchInfo` subtrees
    with the host-sensitive rule set (`name`, `ip`, and the other `_HOST_SENSITIVE_KEYS`) on every
    node, on top of the global keys (`mac` → consistent MAC token, `ssid`, IPv4 pattern). Keep `type`,
    `connectionType`, `parent_port`, `child_port`, `band`, `rssi` and the tree structure, so a dump
    still shows the shape. Dict keys that are MACs are already tokenised by `_redact_key`; a uid key
    that isn't a MAC stays (it is an opaque id). CP2: this leaves `switchInfo` free text and hashes in
    diagnostics (`wgPubKey`, `lldps[].sys_name` / `remote_id` / `sys_description`, `lastConfigHash`,
    `snosMd5`). Fixed in T3 per U5.
D6. **AP client counts keep their current source.** Change `_build_ap_client_counts` to use `staInfo`
    first and the tree only when there is no `staInfo` data at all. Reason: the Clients sensors were
    verified against the app on `staInfo`; polling the tree must not change them. Recorded as a
    payload fact if the two differ.
D7. **Watched-host binary sensor keeps its tree-first logic.** It was written for the tree; once the
    tree is polled, wired watched hosts gain `topology_connection_type: wired` and wireless ones read
    `ssid` / `band` / `rssi` / AP from the tree. Listed as an allowed visible change. `get_wireless_
    connections()` must keep its `()`-without-APs behavior for this sensor.
D8. **Switch Status uplink attributes.** For each Firewalla switch found in the tree (matched by MAC to
    the switch asset): `uplink_port` (the switch node `child_port`), `upstream_type` (parent node `type`:
    `box` / `switch` / `ap`), `upstream_mac`, `upstream_name`, `upstream_port` (the switch node
    `parent_port`). Absent when the switch isn't in the tree. Reason: issue scope item 4, and SNMP NM
    needs the switch's uplink port to tell "attached" from "upstream". Ports use the D14 rule
    (`uplink_port: 1`, `upstream_port: "eth3"`-style strings stay strings). Match the switch node to
    its asset by normalized MAC (CP2: tree MAC = `apc.assets` key = `switchInfo` key).
    **Source confirmed at CP2: `switchTopology`, not `switchInfo.lldps`.** LLDP on a shared uplink
    segment lists several neighbours on the uplink port and doesn't name the logical parent or its
    port; the tree gives exactly one parent and the port on it.
D9. **`switchInfo` is captured, not published, in 2.12.0.** Poll and redact it (D1, D5/U5). CP2 shows
    it carries live switch telemetry (MAC table with `portId`, per-port link/speed/PoE/STP/counters,
    LLDP, CPU/memory/firmware/uptime). Publishing it is a separate release: the follow-up issue is
    drafted under "D9 follow-up issue (draft)"; creating it is U6.
D10. **New topology model.** Add a small parsed model (for example `FirewallaWiredAttachment`: host MAC,
    switch MAC, switch asset id, port) built once per refresh in the wireless manager, with a lookup by
    host MAC. Don't widen `FirewallaWirelessConnection`. Parsing tolerates any malformed node (skip it).
D11. **Docs and version.** USER_GUIDE: device tracker attributes (`switch_mac`, `switch_name`,
    `switch_port`, `is_wired`), the Switch Status uplink attributes, the wired-tracker option (if U1 =
    B), that only Firewalla switches are visible, and the D17 removal limits. Version per U2.
D12. **Version bumps touch two files.** `test_release_packaging.py::test_pyproject_version_matches_the_manifest`
    requires `pyproject.toml`'s version to equal `manifest.json`'s. T1b (2.11.1) and T5 (2.12.0) bump
    both; in `pyproject.toml` only the version line changes. (Planner call, CP1 question 1.)
D13. **Release notes live in the GitHub release, not in the repo.** `docs/RELEASE_CHECKLIST.md` puts
    release notes in the GitHub release body, and USER_GUIDE has no changelog. T1b is version-only:
    no USER_GUIDE edit (2.11.1 changes no user-facing attribute or entity). The coordinator writes the
    2.11.1 release body. USER_GUIDE changes come only with T5 (D11). (Planner call, CP1 question 2.)
D14. **Port rule (CP2, adopts the implementer's proposal).** Every port value the box sends is a string
    (`"2"`, `"1"`, `"eth3"`, `"eth1.48"`, `"ath01"`, `""`) or `null`. One helper converts them for
    `switch_port`, `uplink_port` and `upstream_port`: an ASCII whole-number string (`str.isdigit()`
    on the stripped value) becomes an `int`; `""`, whitespace-only and `null` mean "no port" and the
    attribute is left out; anything else is published as the string given. Reason: switch ports then
    match the ints Switch Status already uses in `ports`, and box/AP interface names stay readable.
    The D4 uplink guard compares the raw strings, before conversion.
D15. **Wired auto-tracker presence (CP2, planner call).** T4 trackers are created only for wired
    `device` nodes whose direct parent is a `switch` and whose `parent_port` isn't that switch's
    `child_port`. Their state uses `host_manager.is_device_tracker_home(host)`, the same rule as picked
    trackers, not tree presence. Reasons: the tree holds only online hosts, so tree presence would
    flip a tracker to `not_home` whenever one FWAPC call is slow or a host drops out for a poll; the
    host manager's away window is the presence the user already tuned and the picked wired trackers
    already use, so a picked and an auto wired tracker behave the same. The tree decides only which
    trackers exist and which `switch_*` keys they carry. A host the host manager doesn't know is
    `not_home`. Created trackers persist through restarts from the entity registry, like the Wi-Fi
    auto trackers; never create one for a MAC that already has a picked or Wi-Fi tracker.
D16. **T3 adds attribute labels to `translations/en.json` (T3 scope question 1, planner call).**
    Verified: `test_vocabulary.py::test_every_published_attribute_has_a_translation_label` fails when
    an `ATTR_*` value used in `device_tracker.py` / `binary_sensor.py` (and the other entity modules)
    has no `state_attributes` label anywhere in `en.json`. T3 may edit `en.json`, but only to add
    `state_attributes` name labels: `entity.device_tracker.presence` gains `switch_mac`, `switch_name`,
    `switch_port`; `entity.binary_sensor.switch_status` gains `uplink_port`, `upstream_type`,
    `upstream_mac`, `upstream_name`, `upstream_port`. Names only, no value (`state`) translations.
    `is_wired` already has a label on `presence`; `switch_name` already has one on `switch_status` and
    reuses `ATTR_SWITCH_NAME`. All eight keys are the ones D3 / D8 and "Allowed visible changes" name;
    no other key may be added. Config flow and option strings stay in T4.
D17. **Startup tracker reconcile knows the wired option (T4 scope question 2, planner call).**
    Verified: `__init__.py` calls `integration_manager.async_reconcile_device_tracker_entities(...,
    wifi_client_trackers_enabled=..., known_host_macs=...)` after the first refresh, and with the
    Wi-Fi option off that method removes every unpicked `device_tracker` entry and its MAC-only
    device. With Wi-Fi off and wired on, every wired auto tracker (with the user's name and area on
    it) would be deleted on each start and recreated on the next poll. T4 may edit
    `managers/integration_manager.py` (that method only: signature, docstring, keep rule) and
    `__init__.py` (that call only). New keyword arguments, defaulting to today's behavior:
    `wired_client_trackers_enabled: bool = False` and `wifi_station_macs: frozenset[str] =
    frozenset()` (formatted MACs from `wireless_manager.get_sta_connections()`). Keep rule for an
    unpicked tracker:
    - Wi-Fi on: unchanged (kept when its MAC is in `known_host_macs`).
    - Wi-Fi off, wired on: kept when its MAC is in `known_host_macs` and not in `wifi_station_macs`,
      so former Wi-Fi auto trackers still go when only the wired option is on.
    - Both off: unchanged (every unpicked tracker removed).
    - The empty-inventory skip applies when either option is on.
    Reason: keeping on host inventory, not tree presence, matches D15. The tree holds only online
    hosts, so a tree-based keep set would delete and recreate the tracker of every wired host that is
    offline at startup. `device_tracker.py` restores registry trackers when either option is on (today
    only when Wi-Fi is on). Accepted limits, noted in Gotchas and USER_GUIDE (T5): with Wi-Fi on,
    turning the wired option off leaves existing wired auto trackers until the host leaves the host
    inventory (the rule Wi-Fi auto trackers already follow); with only wired on, a former Wi-Fi auto
    tracker whose client is offline at startup survives until it is seen on Wi-Fi again or leaves the
    inventory. Existing 2.10.1 reconcile tests must pass unchanged.

### User decisions (answered 2026-12-23)

Answers: U1 = B (new "Wired client trackers" option, off by default, enabled on this instance after install). U2 = A (capture release 2.11.1 first). U3 = A (no switch keys for hosts on a switch's uplink port; confirm at CP2). U4 = yes (`is_wired: true`).


U1. **Which hosts get trackers with switch attributes?**
    - A: only trackers that already exist (picked hosts, plus auto Wi-Fi trackers). Few wired hosts are
      picked, so the map would show few wired edges.
    - B: new option "Wired client trackers" (default off), like the Wi-Fi option: hidden auto trackers
      for every wired host found behind a Firewalla switch. Each one gets its own MAC-only device on HA
      2026.10+ (as the 2.10.1 Wi-Fi trackers do), so expect one new tracker and one new device per wired
      host on the switches. Presence: the host manager's away window (D15, settled at CP2).
    - Recommendation: **B**, turned on for this instance after install. A is a subset of B's code.
U2. **Release route for the capture build.** The capture needs the new `fwapcOps` installed live.
    - A: release **2.11.1** after CP1 (fwapcOps + redaction + D6 only; no new attributes), user
      installs and downloads diagnostics, then 2.12.0 with the attributes.
    - B: one release 2.12.0 with everything, built on assumed shapes; fix in 2.12.1 if the shape
      differs.
    - Recommendation: **A**. It's the same pattern as #3's earlier capture, keeps the attribute work on
      real data, and avoids branch testing on the host.
U3. **Hosts seen on a switch's uplink port** (`parent_port == child_port`, for example the MoCA
    adapter on port 1).
    - A: no switch attributes (D4 as written). The MoCA adapter's edge comes from the later SNMP NM /
      goCoax plan.
    - B: publish them, with an extra `switch_port_is_uplink: true`, and let SNMP NM decide.
    - Recommendation: **A**, confirmed at CP2 from the payload facts (FWAPC may already leave these
      out, which would make this moot).
U4. **`is_wired: true` on trackers from the tree.** Checked: SNMP NM 0.1.12 uses `is_wired` /
    `connection_type == "wired"` only to skip the Wi-Fi client step (`topology.py` ~line 2389); wired
    trackers have no `ap_mac`, so they are skipped there anyway. Setting it changes nothing in SNMP NM
    today.
    - Recommendation: **set it** (D3). Wording for the user: "wired trackers will say is_wired: true;
      SNMP NM is unaffected until its wired-edge plan".

### PENDING USER (CP2)

U5. **How to close the `switchInfo` redaction gaps (T3)?** The 2.11.1 diagnostics keep `wgPubKey`,
    **User answer (2026-12-23): B** — allowlist for both `switchTopology` and `switchInfo`; unknown keys keep their name, value redacted.
    `lldps[].sys_name` / `remote_id` / `sys_description`, `lastConfigHash` and `snosMd5`.
    - A: blocklist. Add `wgpubkey` to `_SENSITIVE_KEYS` and a `_SWITCH_INFO_SENSITIVE_KEYS` set
      (`sys_name`, `remote_id`, `sys_description`, `lastconfighash`, `snosmd5`) applied inside
      `switchInfo`. Smallest change, but a key a future firmware adds leaks until someone notices.
    - B: allowlist for both subtrees. Keys outside the list keep their name but their value becomes
      `**REDACTED**` (so new fields still show up in a dump), and MAC values in kept keys still become
      MAC tokens. `switchTopology`: `type`, `connectionType`, `parent_port`, `child_port`, `band`,
      `rssi`, `children` (plus `mac` tokenised; `name`, `ip`, `ssid` redacted). `switchInfo`: the
      numeric, boolean and enum fields recorded in Payload facts (`ts`, `sysUptime`, `procUptime`,
      `version`, `model`, `epoch`, timestamps, `activeBranch`, `ports[]` fields, `systemStatus`
      numbers/firmware/model, `firmwareInfo` versions/sizes/times, LEDs, `healthy`, ACL counts,
      `mac_addresses[]` `vlanId`/`portId` with `mac` tokenised, `lldps[]` `port`/`chassis_type`/
      `remote_type`/`capability_enabled` with `chassis_id` tokenised).
    - Recommendation: **B for both**. Users attach diagnostics to public issues; the tree's schema
      is fully known and small, and `switchInfo` is large, vendor-owned and grows with firmware.
      Keeping the key names means the D9 follow-up can still see new fields.
U6. **Create the D9 follow-up issue** (text below) in the fork now? Recommendation: **yes**, right
    **User answer (2026-12-23): yes** — created as #22, linked from #3.
    after this plan commit, linked from #3; it's public-safe as drafted. Work on it starts only
    after 2.12.0 is verified.

### D9 follow-up issue (draft, public-safe)

Title: `Expose live switch telemetry from /status/switch`

Body:

> Since 2.11.1 the runtime poll fetches FWAPC `/status/switch` (`switchInfo`) and keeps it in the
> redacted diagnostics, but nothing publishes it. A capture from Firewalla switches shows it carries,
> per switch (keyed by switch MAC):
>
> - `systemStatus`: CPU and memory use, temperature, power draw and PoE budget use, fan status,
>   uptime, firmware and hardware version.
> - `ports[]` (one per port): `linkUp`, `linkSpeed` (Mb/s), `poeStatus`, STP `portRole` /
>   `portState`, byte / frame / error / discard counters, MTU, SFP metadata on SFP ports.
> - `mac_addresses[]`: the switch MAC table (`mac`, `vlanId`, `portId`). The uplink port holds every
>   upstream MAC, so it can't be read as "attached to this port" on its own.
> - `lldps[]`: LLDP neighbours per port (several on a shared uplink segment).
> - `healthy`, `systemLED`, `faultLED`, ACL counts.
>
> Questions for the plan:
> 1. Which of these become entities (switch CPU / memory / temperature / PoE budget sensors; per-port
>    link and speed) and which stay attributes on Switch Status?
> 2. Per-port entities: enabled by default, or created disabled (10 ports per switch)?
> 3. Counters: total-increasing sensors, or leave traffic to SNMP where it already exists?
> 4. Does the MAC table add anything over the wired topology tree from 2.12.0 (#3)?
>
> Out of scope: `/switch/metrics/<uid>` (NDJSON stream, can't go through `fwapcOps`).

## Allowed visible changes

After 2.11.1 (U2 = A):
- Diagnostics `runtime_init_payload` gains `switchTopology` and `switchInfo` (redacted: no names,
  MACs, IPs, SSIDs).
- Watched-host binary sensors may gain `topology_connection_type` (wired hosts: `wired`); wireless
  watched hosts read `ssid` / `band` / `rssi` / AP name from the tree (D7). Values may differ slightly
  from before (same AP, same SSID).
- Nothing else: AP Clients sensors unchanged (D6), no entity added or removed, no unique ID or entity
  ID change.

After 2.12.0:
- Trackers for hosts behind a Firewalla switch gain `switch_mac`, `switch_name`, `switch_port`,
  `is_wired: true`.
- Switch Status gains `uplink_port`, `upstream_type`, `upstream_mac`, `upstream_name`,
  `upstream_port`.
- If U1 = B and the user enables the option: new hidden wired trackers, one MAC-only device each,
  only for wired hosts on a Firewalla switch port (none for hosts on the box's own LAN port).
  Option off = no new entities. Startup removal per D17 (Wi-Fi-only installs behave as in 2.10.1).
- Attribute labels in the entity UI for the eight new keys (D16); no other translation change in T3.
- Diagnostics: `switchInfo` (and `switchTopology` if U5 = B) redacted more tightly; no other change.
- No existing attribute renamed or removed; no entity ID change.

## Verification

V1. `ruff check`, `ruff format --check`, mypy (`/tmp/claude-1000/fw-venv-314`), pytest on both venvs
    (`/tmp/claude-1000/fw-venv` HA 2026.2, `/tmp/claude-1000/fw-venv-314` HA 2026.10.4). Baseline
    from 2.11.0: 835 passed; 995 passed + 1 skipped.
V2. Tests, synthetic fixtures only (placeholder MACs/names):
    - client: runtime init sends the two `fwapcOps` with the right keys/paths; pairing init still sends
      its four; one shared builder.
    - redaction: a tree with names, MACs, IPs, SSIDs comes out with none of them; MAC tokens are
      consistent between a node and the matching host record; `parent_port` / `child_port` / `type`
      survive; `switchInfo` keyed by MAC is tokenised.
    - D6: with both tree and `staInfo`, AP counts equal the `staInfo` counts; tree-only still works.
    - D2: tree missing for 1–2 polls keeps attributes; on the 3rd they go; a malformed tree is
      treated as missing.
    - D14: `"2"` → 2, `" 3 "` → 3, `"eth3"` / `"eth1.48"` → unchanged string, `""` / `null` → key
      absent.
    - D3/D4: host under a switch gets the four keys; host on box / under AP / not in tree / on the
      uplink port gets none; Wi-Fi host keeps Wi-Fi keys and no switch keys; switch name from
      assets, falling back to the node.
    - D8: switch status uplink attributes (`uplink_port` int, `upstream_port` string for a box
      interface, `upstream_type: box`); switch not in tree → keys absent; asset match by normalized
      MAC.
    - redaction (U5): a synthetic `switchInfo` with `wgPubKey`, LLDP `sys_name` / `remote_id` /
      `sys_description`, `lastConfigHash`, `snosMd5` and an unknown free-text key comes out with none
      of those values; numeric port counters and `portId` survive; with B, an unknown key keeps its
      name and loses its value.
    - U1 = B / D15: option off → no new trackers; on → hidden trackers only for wired hosts whose
      parent is a switch (none for hosts under the box), no duplicates with picked or Wi-Fi trackers;
      state follows `is_device_tracker_home` (a host missing from one tree stays `home`); the removal
      path matches 2.10.1's.
    - D17: reconcile with Wi-Fi off + wired on keeps an unpicked tracker for a known non-Wi-Fi host
      (and its device), removes one whose MAC is a current Wi-Fi station, skips removal on an empty
      inventory; both off and Wi-Fi-on cases unchanged; registry trackers restored with only wired on.
    - vocabulary test still passes (no `device` in new keys; every new key labelled, D16).
V3. Live capture (after 2.11.1 install): user downloads diagnostics; T2 fills "Payload facts"; AP
    Clients values unchanged vs before install; no new Firewalla Local errors; poll duration not
    noticeably longer.
V4. Live (after 2.12.0 install): for at least 3 wired hosts on each Firewalla switch, `switch_port`
    matches the port the Firewalla app shows; `switch_mac` matches a MAC connection on the Firewalla
    Local switch device; uplink-port hosts get no switch keys (U3); hosts on the non-Firewalla switch
    get none; Wi-Fi trackers unchanged; Switch Status `uplink_port` matches the app; entity count
    change equals the expected wired tracker count (U1 = B) or zero; no repairs; no errors.

## Tasks in order

T1. D1 + D5 + D6 (+ D2's storage of the last good tree, without consumers yet). Shared op builder,
    runtime `fwapcOps`, redaction of both keys, AP-count source order. Tests per V2 (client, redaction,
    D6, D2). One commit.
T1b. If U2 = A: version 2.11.1 in `manifest.json` and `pyproject.toml` (D12), no docs (D13); commit
    this plan's D12/D13 edit with it. One commit.
— **CP1** after T1/T1b. Stop and report. Coordinator: review, then (U2 = A) merge, tag 2.11.1, zip,
  release; user installs and downloads diagnostics.
T2. Payload facts: from the user's redacted diagnostics (given to the implementer as a file path in the
    scratchpad, never committed), fill "Payload facts" in this plan with shapes only. One commit
    (plan only).
— **CP2** after T2. Stop. Coordinator brings U3 (and any shape surprise that changes D3/D4/D8) to the
    user before T3.
T3. D10 model + D14 port helper + D3/D4 tracker attributes + D8 Switch Status attributes + the
    `switchInfo` redaction fix per U5 (and the `switchTopology` allowlist if U5 = B), the D16
    attribute labels in `en.json`, with tests. One commit. Don't start T3 until U5 is answered.
T4. U1 = B only: wired client trackers option (config flow options step, translations, default off,
    tracker creation/removal like the Wi-Fi option), creation set and presence per D15, startup
    reconcile per D17 (`__init__.py` call + `integration_manager.py` method), with tests. One commit.
T5. D11 docs, version 2.12.0 in `manifest.json` and `pyproject.toml` (D12). One commit.
— **CP3** after T5. Stop and report.
T6 (coordinator): merge, tag 2.12.0, zip, release; user installs (and enables the option if U1 = B);
    V4; update #3. The D9 follow-up issue is created per U6 (not tied to T6).

## Checkpoints

- CP1: commits; V1 both venvs; V2 test names for T1; the exact op list sent by runtime and pairing
  init; a redacted synthetic sample showing what diagnostics will contain.
- CP2: the "Payload facts" section filled in; any decision the facts contradict, called out.
- CP3: commits; V1; V2 test names; the attribute table as built; confirmation no existing attribute
  or entity ID changed.

## Gotchas

- Don't touch or commit `plans/completed/FIREWALLA_LOCAL_2_11_0_GOLD_PORT_MACS_16_COMPLETED.md`; it has
  an uncommitted change from another session. Stage files by name, never `git add -A` / `git commit -a`.
- `_build_ap_client_counts` and the watched-host sensor already prefer the tree. Polling it changes
  them unless D6 lands in the same commit as D1.
- The key holds the FWAPC response body; parse `info.tree` defensively (the existing walkers do).
- `get_wireless_connections()` returns `()` without APs; don't reuse it for wired attachment
  (a switch-only network has no APs).
- Only Firewalla switches and APs appear in the tree. Hosts behind a non-Firewalla switch show up
  under the box (or not at all): no switch keys for them (D4). The FWAPC tree is the box's view; it may
  lag the app by a poll.
- The pairing payload is reused only on the first refresh after pairing; both paths must produce the
  same keys.
- Firewalla port numbers may not match the SNMP interface index or name; that mapping belongs to the
  SNMP NM plan, not here. Publish the box's value as given.
- Vocabulary rule: published keys say `host`, never `device` (`tests/.../test_vocabulary.py`).
  The same file requires a `state_attributes` label for every published `ATTR_*` value and no label
  for a key nothing publishes (D16).
- The startup reconcile in `__init__.py` deletes unpicked trackers unless an auto option keeps them;
  the wired option must reach it (D17). Wi-Fi on + wired turned off leaves wired auto trackers until
  the host leaves the inventory (accepted, D17).
- Synthetic fixtures only. Never commit diagnostics, real MACs, names, IPs or room names: this repo is
  public. Never read /srv/secure_share/userdata/.
- Releases: tag equals manifest version; build `firewalla_local.zip` with files at the archive root and
  attach it by hand (Actions are disabled on the fork). Coordinator only, after reviewer approval and
  user OK.

## Interface for SNMP Network Manager (contract for the later plan)

Device tracker (`device_tracker.*`, platform `firewalla_local`), state `home` / `not_home`:

| Attribute | Value | Present when |
|---|---|---|
| `mac` (HA standard) | host MAC | always |
| `is_wired` | `true` | host found wired in the tree (also `false` for Wi-Fi, as today) |
| `switch_mac` | parent Firewalla switch MAC, `aa:bb:cc:dd:ee:ff` | direct parent is a Firewalla switch and port is not its uplink |
| `switch_name` | switch name as HA shows it | same |
| `switch_port` | port on that switch as the Firewalla app numbers it (1-based); int, or string if not numeric (D14) | same |
| `ap_mac`, `bssid`, `access_point`, `ssid`, `band` | unchanged (Wi-Fi) | Wi-Fi host |

Switch Status (`binary_sensor.*`, Firewalla switch):

| Attribute | Value |
|---|---|
| `uplink_port` | the switch's own uplink port (int) |
| `upstream_type` | `box` / `switch` / `ap` |
| `upstream_mac`, `upstream_name`, `upstream_port` | parent node and the port on it (a box LAN interface name such as `eth3` stays a string) |

Tracker state for auto wired trackers follows the host manager's away window (D15), so `home` plus
`switch_*` keys can lag a disconnect by that window; the `switch_*` keys themselves drop after the
D2 retention once the host leaves the tree.

The switch's MAC is a MAC connection on the Firewalla Local switch device (since 2.9.0). SNMP NM sees
the same physical switch as a separate SNMP device without a MAC, so the later plan needs the
shared-MAC matching from SNMP NM 0.1.12 (or a name/model match) to find the SNMP node, and a
Firewalla-port → SNMP-interface mapping. SNMP NM today skips wired trackers only in its Wi-Fi step;
the later plan adds a wired step that reads `switch_mac` / `switch_port`, and decides precedence over
FDB-learned placement (the upstream switch learns these MACs on its port toward the Firewalla switch).
Absent `switch_*` keys mean "unknown attachment", never "not wired".

## Hand-off prompt (implementer)

```
You are the IMPLEMENTER for Firewalla Local 2.12.0 (wired switch topology, issue
asucrews/firewalla-local-ha#3). Follow .claude/agents/implementer.md in
/srv/secure_share/home-assistant and the plan
/srv/secure_share/home-assistant/firewalla-local-ha/plans/in-process/FIREWALLA_LOCAL_2_12_0_WIRED_TOPOLOGY_3_IN-PROCESS.md
(read it fully first; decisions D1–D17 and the user's answers to U1–U6 are binding).

Repo: /srv/secure_share/home-assistant/firewalla-local-ha. T1/T1b were on
feat/2-12-0-wired-topology-3 (released as 2.11.1); T3 onward continues on
feat/2-12-0-wired-topology-3b. Don't start T3 until the coordinator gives you the U5 answer. Do NOT touch, stage or commit
plans/completed/FIREWALLA_LOCAL_2_11_0_GOLD_PORT_MACS_16_COMPLETED.md (another session's
uncommitted change). Stage files by name; never git add -A or commit -a.

Allowed files: custom_components/firewalla_local/{api/client.py, managers/wireless_manager.py,
device_tracker.py, binary_sensor.py, const.py, models.py, coordinator.py, config_flow.py,
helpers/init_payload_redaction.py, translations/en.json, manifest.json},
pyproject.toml (version line only, T1b and T5), docs/USER_GUIDE.md (T5 only),
tests/components/firewalla_local/*, and this plan file (Payload facts and Review log only).
config_flow.py only for T4 (U1 = B). translations/en.json: T3 only the D16 state_attributes
labels; T4 the option strings. T4 only (D17): custom_components/firewalla_local/__init__.py (the
async_reconcile_device_tracker_entities call) and managers/integration_manager.py (that method
only). Anything else: stop and ask.

Work the tasks in order (T1, T1b, then stop at CP1; T2 then stop at CP2; T3–T5 then stop at
CP3). One commit per task, message says what and why, ending with the attribution line the
coordinator gives you. At each checkpoint stop and report: commits, ruff check + format, mypy
(/tmp/claude-1000/fw-venv-314), pytest on /tmp/claude-1000/fw-venv and
/tmp/claude-1000/fw-venv-314 with counts, the V2 test names, and anything you did differently
from the plan and why.

Rules: synthetic fixtures only (placeholder MACs/names/IPs); never commit diagnostics or any
real MAC, name, IP or room; this repo is public. Never read /srv/secure_share/userdata/.
Published keys never say "device" (vocabulary test). No service calls, no HA restarts, no
pushes, no tags, no releases: merge, tag, zip and release are the coordinator's, only after the
reviewer approves and the user says OK. If the payload facts contradict a decision, stop and
report instead of choosing.
```

## Review log

- 2026-12-23 T3 scope questions (implementer stopped before T3): planner checked both claims in the code and both hold. D16: T3 may add the eight `state_attributes` labels to `en.json`. D17: T4 may change the startup reconcile call in `__init__.py` and `async_reconcile_device_tracker_entities` in `managers/integration_manager.py`. The implementer's attribute list matches D3 / D8 exactly; nothing to drop. Hand-off Allowed files updated.
- 2026-12-23 CP2 coordinator additions (checked in the same dump, answering the open Payload facts items):
  - Offline hosts: the tree holds **only online hosts**. All 68 tree devices are in `hosts[]`, the oldest `lastActive` among them is 139 s, and 0 of the 112 hosts inactive for over an hour appear in the tree. So tree presence = online, and a host that goes offline drops out of the tree (and its switch keys go with it, after the D2 retention).
  - Switch `mac` in the tree equals the `networkConfig.apc.assets` key and the `switchInfo.info` key, for both switches. The AP `mac` equals its `apc.assets` key.
  - AP client counts: `staInfo` gives 56 clients for the one AP, and the tree gives 56 AP children. They match.
  - Still open for V3/V4: poll duration before/after, and payload size.

- 2026-12-23 CP1 (T1 + T1b, 605b90c..752cd51): pre-review (Sonnet) PASS. Codex out of credits, so Opus reviewed with the same brief: **APPROVED**, no blocking findings. Tests: 839 passed (fw-venv), 999 passed / 1 skipped (fw-venv-314). Follow-ups:
  1. T2: scan `switchTopology` / `switchInfo` in the real dump for surviving free text (`hostname`, `label`, `desc`, `description`, `alias`, `deviceName`, `vendor`, `location` survive the current redaction). If any is present, T3 adds those keys or switches both subtrees to an allowlist (`type`, ports, `connectionType`, `band`, `rssi`, `children`).
  2. Correction to the D1 reason: the box runs `fwapcOps` before the host build (`await Promise.all(optionalTasks)`), not in parallel with it. The two ops run in parallel with each other, 10 s timeout each, so the worst case is +10 s per poll if FWAPC hangs. V3 measures poll time before and after.
  3. `staInfo` present but empty → AP counts `{}` with no tree fallback (unchanged behaviour).
  4. Commit trailers say Gemini (cosmetic).
  5. `get_topology_tree()` returns the internal dicts; revisit when T3 adds consumers.
  6. Wireless watched hosts whose tree node lacks `ssid`/`band`/`rssi` may show `null` where `staInfo` used to fill them; check in V3.

### CP2 findings

Checked D1–D13, U1–U4, and T3–T5 against the 2.11.1 payload facts:

1. **Port values are strings (`switch_port` and D8 uplink ports):**
   - All `parent_port` and `child_port` values in `switchTopology` are strings: `"2"`/`"3"`/`"4"` under switches, `"1"` for switch `child_port`, `"eth3"` under `box`, `"eth2"` / `"eth1.48"` on `ap`, `"ath01"`..`"ath22"` under `ap`, and `""` (empty string) on `box.child_port` and `device.child_port` (`box.parent_port` is `null`).
   - **D3 (`switch_port`)**: Confirmed as designed — parse ASCII whole-number strings (`"2"`) to `int` (`2`, matching `Switch Status` `ports`), else keep the string as given.
   - **D8 (`uplink_port`, `upstream_port`) — proposal:** D8 does not specify int-vs-string conversion. Apply the same whole-number-to-int rule (`uplink_port: 1`, `upstream_port: "eth3"`, or `int` if upstream is another switch) and treat empty strings (`""`) as `None`/absent. Also match switch nodes to `apc.assets` via normalized MAC (`_resolve_ap_asset_id`) because the capture did not explicitly verify `switch.mac == apc.assets` key.

2. **U3 (uplink-port hosts) — confirmed:**
   - The box already excludes hosts on a switch's uplink port (`0` children with `parent_port == switch.child_port` on both switches). Keep the defensive `parent_port == switch.child_port` guard in D4 anyway.

3. **Hosts directly under the box (`parent_port: "eth3"`, wired) — confirmed + T4 clarification:**
   - 7 wired `device` nodes sit directly under `box` (`parent_port: "eth3"`). Per D3/D4, their direct parent is `box`, not `switch`, so they receive **no** `switch_*` keys and **no** `is_wired` from the tree.
   - **T4 (U1 = B) clarification:** Ensure auto wired trackers are created **only** for wired `device` nodes whose direct parent is a `switch` (and `parent_port != switch.child_port`), not for `device` nodes directly under `box`. Also note that offline-host inclusion in `switchTopology` was not recorded in the capture summary; decide for T4 whether wired auto-tracker `is_connected` uses `host_manager.is_device_tracker_home(host)` (when `host` is known) or pure tree presence.

4. **D5 redaction gaps (`switchInfo`) — proposal for T3:**
   - `switchTopology` has no surviving free-text keys (confirmed).
   - `switchInfo` leaks `wgPubKey`, `lldps[].sys_name`, `lldps[].remote_id`, `lldps[].sys_description`, `lastConfigHash`, and `snosMd5` under the current `_is_host=True` pass.
   - **Proposal for T3** (choose one before T3):
     - **Option A (blocklist additions):** Add `"wgpubkey"` to `_SENSITIVE_KEYS` and redact `sys_name`, `remote_id`, `sys_description`, `lastconfighash`, `snosmd5` inside `switchInfo` (via a dedicated `_SWITCH_INFO_SENSITIVE_KEYS` set alongside `_HOST_SENSITIVE_KEYS`). Preserves all existing counters/fields for diagnostics.
     - **Option B (allowlist on `switchInfo` / `switchTopology`):** Allowlist only known safe structural/numeric/enum keys (keeping MACs/IPs/strings outside the allowlist redacted). Harder for future firmware keys to leak, at the cost of redacting any new unparsed fields until allowlisted.
     - Recommended: Option B allowlist on `switchTopology` (exact known schema) + Option A (or tight allowlist) on `switchInfo` depending on whether full raw `switchInfo` fields are wanted while designing the follow-up.

5. **`switchInfo` richness, D8 source choice, and D9 follow-up issue proposal:**
   - `switchInfo` is much richer than assumed (`ports` with link/speed/PoE/STP/counters, `mac_addresses` FDB table with `portId`, `lldps` neighbours, `systemStatus` CPU/mem/temp/power/uptime, `firmwareInfo`).
   - **D8 source (`switchTopology` vs `switchInfo`):** Keep `switchTopology` as the source for Switch Status's `uplink_port`, `upstream_type`, `upstream_mac`, `upstream_name`, `upstream_port` in T3. On a shared uplink segment, `switchInfo.lldps` on port 1 lists **multiple** neighbours and does not identify the box or its `"eth3"` interface, whereas `switchTopology` gives the single logical parent (`box` / `switch` / `ap`) and its port. (`switchInfo.ports` link/speed/PoE belongs in the follow-up.)
   - **Proposed D9 follow-up issue text (do not create yet):**
     - *Title:* `Expose live switch telemetry from /status/switch (switchInfo)`
     - *Body:*
       > `2.11.1`/`2.12.0` already poll `/status/switch` (`switchInfo`) on runtime init with redaction. Capture shows it carries rich per-switch and per-port telemetry that is currently unused:
       > - `systemStatus`: CPU and memory utilization, temperature, power draw / PoE budget utilization, fan status, uptime.
       > - `ports[]`: per-port `linkUp`, `linkSpeed` (Mb/s), `poeStatus`, STP `portRole`/`portState`, byte/frame/error/discard counters, and SFP metadata (`connectorType`, `nominalBitRate`, `vendorOui`).
       > - `lldps[]` and `mac_addresses[]`: neighbour discovery and switch FDB entries (`portId`, `vlanId`, `mac`).
       > - `systemLED`, `faultLED`, `healthy`, `aclCount`/`maxAclCount`.
       >
       > Scope for a post-2.12.0 release: design sensors/attributes for switch health, PoE/power, and per-port link/speed/STP status (and decide whether Switch Status `uplink_speed` or per-port entities fit best).

6. **Unverified items from capture summary:**
   - Offline host presence in `switchTopology`, AP client count equality (`staInfo` vs tree), `switch.mac` vs `apc.assets` equality, and poll duration / byte size delta were not recorded in the capture summary (check `V3`/`V4` logs or live entities when testing).
- CP3 (86ef589, a35fbd2, e6ca18c): pre-review (Sonnet) PASS; review by Opus (Codex out of credits) **APPROVE**, 2026-12-23. Checks: ruff/format/mypy clean; pytest 847 (fw-venv), 1007 + 1 skipped (fw-venv-314). Deviations (a)–(c) accepted. Non-blocking follow-ups:
  1. `device_tracker.py` wired-presence branch and `_is_wired_auto` are not gated on `wired_enabled`: with only Wi-Fi on, an unpicked Wi-Fi auto tracker whose MAC moved to a switch port shows host presence + `switch_*` attrs instead of `not_home`.
  2. After restart (both options on), a wired auto tracker whose host left the tree shows `not_home` until it reappears (`_is_wired_auto` starts False); transient.
  3. Free text in `errors` strings passes redaction (MAC/IPv4 patterns only).
  4. `systemStatus.deviceName` is on the allowlist; drop it if firmware ever writes a user name there.
  5. USER_GUIDE "no extra tracked-client devices" wording could be clearer.
  6. Tracker publishes `switch_name` when None (upstream_* omit None).
- 2026-12-23 user decision after CP3: fix follow-ups 1 and 4 before release (task T6, one commit, checkpoint CP4); 2, 3, 5, 6 go to a follow-up issue. T6 scope: (1) in `device_tracker.py`, the wired-presence branch and the `_is_wired_auto` cache apply only when the wired client trackers option is on; with it off, presence of unpicked Wi-Fi auto trackers equals 2.11.1 (no host-presence fallback); `switch_*` attributes still follow D3. Keep picked trackers unchanged. (4) in `helpers/init_payload_redaction.py`, take `systemStatus.deviceName` off the allowlist (key kept, value redacted). Tests for both. Allowed files: device_tracker.py, init_payload_redaction.py, tests/components/firewalla_local/*, this plan (Review log only).
- CP4 (9bab642, T6): pre-review (Sonnet) PASS, no findings; review by Opus (Codex out of credits) **APPROVE**, 2026-12-23, branch ready to release as 2.12.0. Checks: ruff/format clean, mypy (fw-venv-314) clean, pytest 848 (fw-venv), 1008 + 1 skipped (fw-venv-314); new tests fail on pre-T6 source. CP3 follow-ups 2, 3, 5, 6 go to a follow-up issue. Note: mypy under fw-venv (older HA) shows 36 pre-existing errors in untouched files (stub mismatch).
- 2026-12-23 V4 live (2.12.0 installed, Wired client trackers on): 5 new hidden wired trackers, all with `switch_mac`/`switch_name`/`switch_port`/`is_wired`: one switch ports 2, 3, 4; the other ports 2, 3 (matches the 2.11.1 capture and, per the user, the Firewalla app). Hosts behind the non-Firewalla switch and on uplink port 1 get no switch keys; 56 Wi-Fi trackers unchanged, none with `switch_port`. Both Switch Status sensors: `uplink_port` 1, `upstream_type` box, `upstream_port` eth3 (box name empty, so no `upstream_name`). Entity count +5 (expected). No repairs, nothing unavailable; 11 unknown sensors were already unknown before the install. Log/poll time not readable via API; user checked and reported it looks good. **Done.**
