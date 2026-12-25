# 2.13.0: Firewalla switch telemetry entities (#22)

Repo is PUBLIC: generic text only in code, tests, commits, PR, release notes (no MACs, IPs, hostnames,
names). Branch `feat/2-13-0-switch-telemetry`, worktree `/tmp/fw-2130`, from main `a9f7096` (2.12.3).
Closes #22.

Status: PLANNED 2026-12-24 (planner, Opus). User decisions U1–U4 recorded; no open question.

## Goal and scope

Since 2.11.1 the runtime poll fetches FWAPC `/status/switch` into the payload key `switchInfo`, kept only in
redacted diagnostics. Live shape (Switch SE, firmware 1.12.0, two switches):

```text
switchInfo = {"info": {<switch MAC>: {...}}, "errors": [...]}
per switch: mac, healthy ("Healthy"), version, model ("fwsw-B"), sysUptime (s),
  systemStatus: firmwareVersion, modelName, uptime (s), budgetUtil (int, unit unknown), powerDraw (0),
    fanStatus ("none"), temperature (0), cpuUtil {usr,nice,sys,iowait,irq,soft,steal,guest,idle} (counters),
    memUtil {total,used,free,shared,buffers} (MB)
  ports[10]: port ("1".."10"), linkUp (bool), linkSpeed (Mb/s, absent when link is down), poeStatus,
    stp, tx/rx byte/frame/error/discard counters, mtu
  mac_addresses[], lldps[], ACL counts, and secret-ish fields (wgPubKey, license, ...)
```

SNMP Switch Manager already gives each Switch SE 149 entities (per-port on/off, PoE, throughput, totals,
errors, discards; system W). Firewalla's integration has only the Switch Status binary sensor per switch.

Goal: per-switch health/CPU/memory entities and per-port link + speed entities from `switchInfo`, built the
same way as the existing AP7 live entities.

## User decisions (2026-12-24, final)

- U1: "Full set + ports": per-switch sensors and per-port link and speed entities.
- U2: per-port entities enabled by default.
- U3: counters (bytes, frames, errors, discards) are left to SNMP: no counter entities.
- U4: MAC table and LLDP list: skip (diagnostics only).

## Decisions

1. **D1 Parse.** `FirewallaWirelessManager.handle_refresh` parses `switchInfo.info` into a new frozen
   dataclass `FirewallaSwitchLive` per configured switch asset (match the dict key, then the record's `mac`,
   through `_resolve_ap_asset_id`, like `_parse_access_points_live`; only assets where `is_switch()`).
   Fields: `healthy`, `cpu_percent`, `free_memory_percent`, `uptime_seconds`, `firmware_version`
   (systemStatus.firmwareVersion), `agent_version` (top-level `version`), `poe_budget_raw`
   (systemStatus.budgetUtil), `ports: dict[str, FirewallaSwitchPortLive(port, link_up, link_speed_mbps)]`.
   Getter `get_switch_live(asset_id)`. Missing or malformed data → `None` fields, never an exception.
2. **D2 CPU %.** cpuUtil values are counters since boot: CPU % = 100 × (sum − idle) / sum over all listed
   fields, computed from the delta between two polls of the same switch; on the first poll, or if any
   counter went down (reboot), fall back to the since-boot ratio. Round to 1 decimal. Sum 0 → None.
3. **D3 Memory.** Free memory % = 100 × free / total (same meaning as the AP7 Free memory sensor), 1 decimal;
   total 0 or missing → None.
4. **D4 Entities per switch** (created only when the asset is a switch and has live data; same
   collect-new pattern as AP7 so a switch that appears later gets them):
   - sensor CPU usage (%, measurement), sensor Free memory (%, measurement),
   - binary_sensor Health (device_class problem, on when `healthy` is present and not "Healthy",
     same rule as the AP7 Health sensor), 
   - per port: binary_sensor Port N (device_class connectivity, from `linkUp`) and sensor Port N link
     speed (Mb/s, data_rate; None when the link is down or speed absent, same as AP7 port speed).
   All enabled by default (U2). Unique IDs: follow the AP7 live entity pattern with a distinct `switch_`
   purpose, so they never collide with AP7 or Switch Status IDs. Names and icons via translations/icons.json.
   Total new: 2 switches × (3 + 10×2) = 46 entities.
5. **D5 Not entities (planner call).** Temperature, fan and power draw read 0 / "none" on the Switch SE, so
   no entities for them. **PoE budget** (`budgetUtil`) reads 114 while power draw is 0 W on both switches and
   SNMP shows 0 W, so its unit can't be proven (not %, not W). It becomes a raw attribute `poe_budget_util`
   on Switch Status, not a % sensor. The user asked for a PoE budget sensor; this is a deviation, reported
   back with the reason. Reopen as a sensor when a capture with PoE load proves the unit.
6. **D6 Switch Status attributes added:** `switch_health` (raw string), `switch_uptime` (seconds),
   `switch_agent_version`, `poe_budget_util`; `switch_firmware_version` keeps its current source
   (config `ver`) and a new `switch_live_firmware_version` carries systemStatus.firmwareVersion. Attributes
   only appear when live data exists (no None noise).
7. **D7 Diagnostics unchanged.** switchInfo redaction already exists (U5 allowlist); no new raw data is
   added to diagnostics.
8. **D8 Version 2.13.0**, minor bump (new entities). USER_GUIDE gets a short "Firewalla switch" section
   listing the new entities and noting SNMP covers traffic counters.

## Allowed visible changes

- 46 new entities on the two Switch SE devices (D4), all enabled.
- Switch Status gets the D6 attributes.
- Version 2.13.0, USER_GUIDE section, translations/icons for the new entities.
- Nothing else: no change to AP7, box, host, WAN, tracker or diagnostics entities, options or defaults.

## Verification

- V1 (implementer): ruff, format, mypy clean; pytest passes on both venvs
  (`/tmp/claude-1000/fw-venv` HA 2026.2, `/tmp/claude-1000/fw-venv-314` HA 2026.10.4). New tests:
  parse (good record, missing systemStatus, missing linkSpeed on a down port, non-dict values, unknown MAC
  ignored, AP asset ignored), CPU delta incl. reboot fallback and zero sum, memory %, entity creation count
  (switch with 10 ports → 23 entities; AP7 gets none of them), late-appearing switch, unique IDs distinct
  from AP7/Switch Status, attributes absent without live data. Use made-up MACs.
- V2 (implementer): `git diff main --stat` lists only the integration, tests, translations/icons, manifest,
  pyproject, USER_GUIDE and this plan.
- V3 (coordinator, after release + install): Firewalla entity count 205 → 251; the 46 new entities have
  states (CPU and free memory plausible, Health off, Port 1–3 connected with speeds 2500/100/1000 on the
  first switch, ports 4–10 off); Switch Status shows the D6 attributes; no new unavailable entities.
- V4 (coordinator, user OK): rename the 46 new entity IDs to the workspace naming convention
  (`<domain>.<floor>_<area>_<device>_<entity>`) with `tools/ha-rename.py` or the UI, dry run first.

## Tasks in order

- T1: D1–D3 parsing + `get_switch_live` + tests. One commit.
- T2: D4 entities (sensor.py, binary_sensor.py, translations, icons.json) + tests. One commit.
- T3: D5/D6 Switch Status attributes + tests. One commit.
- T4: version 2.13.0, USER_GUIDE, Review log in this plan. One commit.
- CP1 after T4: stop and report.

## Checkpoints

- CP1: Sonnet pre-review, then Opus review (Codex out of credits). Then PR (closes #22), user merges,
  release zip, user installs, V3, V4.

## Gotchas

- `switchInfo` is `{"info": {...}, "errors": [...]}`, not the per-MAC dict directly.
- Port keys are strings "1".."10"; ports 9–10 (SFP) have no `poeStatus`; down ports have no `linkSpeed`.
- `switchInfo` may be missing on a poll (the op can fail); keep the last good live data for a bounded
  number of polls like the topology tree (`_MAX_MISSING_TOPOLOGY_POLLS`), then drop it so entities go
  unavailable instead of showing stale values.
- Do not read or expose wgPubKey, license, serialNumber, nativeIp/vpnIp, dhcpsnp, eid/gid.
- Entity IDs are generated from the device name; V4 handles renaming, don't hard-code IDs.
- AP7 entities must not change: the AP7 live parse and classes stay as they are; share code only where it
  doesn't change AP7 behaviour or unique IDs.

## Review log

- T1 (implementer, 6eee7a9): `FirewallaSwitchLive` / `FirewallaSwitchPortLive`
  parse from `switchInfo.info` in `wireless_manager.py` (key then record MAC
  through `_resolve_ap_asset_id`, switches only); CPU % from cpuUtil counter
  deltas with since-boot fallback; memory %; last-good retention bounded by
  `_MAX_MISSING_TOPOLOGY_POLLS`. New `test_switch_live.py` (11 tests). Ruff,
  format, mypy clean.
- T2 (implementer, 9ddc18c): `FirewallaSwitch*Sensor` /
  `FirewallaSwitch*BinarySensor` classes plus `_collect_new_switch_*` in both
  platforms, `switch_`-prefixed unique IDs, translations/icons. New
  `test_switch_entities.py`: 10-port switch yields 23 entities (12 sensor + 11
  binary), all enabled, AP gets none; late-appearing switch covered.
- T3 (implementer, eb2dfa5): Switch Status D6 attributes gated on live data
  (no None noise); `firmware_version` keeps config `ver` source; translation
  names added. Tests for present/absent cases appended to
  `test_switch_entities.py`.
- T4 (implementer): version 2.13.0 (`manifest.json`, `pyproject.toml`),
  USER_GUIDE per-switch section (new entities, SNMP counters note, D6
  attributes incl. the `poe_budget_util` deviation), this log.
- CP1 review verdict: APPROVED with one doc fix (T4a): retention wording
  corrected to kept-through-2/dropped-on-3rd, plus per-switch drop note.
- Follow-ups (not in this branch): (1) CPU % returns None when two polls have
  identical cpuUtil counters (delta 0) — keep the previous value instead
  (`wireless_manager.py` ~1394); (2) `get_switches_live()` unused; (3)
  USER_GUIDE ~1040 topology retention wording has the same off-by-one.
