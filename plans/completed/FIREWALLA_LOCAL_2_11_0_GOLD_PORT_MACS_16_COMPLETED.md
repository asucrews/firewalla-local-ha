# Firewalla Local 2.11.0: Gold port MACs on the primary device (#16)

Branch `feat/2-11-0-gold-port-macs-16`, from `main` (2.10.2). The workspace plan
`integrations/firewalla-local/PLAN-gold-nic-macs-merge.md` (merge into the UPnP device) is replaced by
this one. Pairs with SNMP Network Manager fork 0.1.12 (workspace
`integrations/snmp-network-manager/PLAN-0-1-12-shared-mac-uplink.md`).

## Goal and scope

SNMP Network Manager can't draw the gateway → AP link. The AP's Uplink MAC sensor reports a gateway
port MAC that no HA device holds. Put the gateway's physical port MACs (`nicStates`) on this entry's
primary device so the uplink MAC resolves to a device.

Why not merge (the old plan): from HA 2026.10, a device belongs to exactly one config entry, so this
entry can't join another integration's device. HA 2026.10+ also checks connection uniqueness per config
entry (`device_registry._validate_connections`: "Connections are unique per config entry"). So
this entry's device can hold a MAC that another integration's device also holds. The live box runs
2026.12.3.

User decision (2026-12-22): "MACs + SNMP NM 0.1.12". Firewalla Local adds the MACs to its own device.
SNMP NM matches devices that share a MAC. No merge and no device deletion.

## Decisions

D1. Primary-device MACs. On the single-entry model (`hasattr(dr.DeviceEntry, "config_entry_id")`,
    HA 2026.10+), the primary device's MAC connections are the `mac` of every port in
    `get_system_ports()`, formatted with `dr.format_mac`. Invalid and empty values are skipped. Add them
    with `new_connections={*device.connections, *macs}`, and only when something is missing, so an
    unchanged refresh writes nothing. Never remove a connection.
D2. Where: in setup and on refresh, at the point where the primary device is ensured (for example right
    after `async_ensure_primary_device` in `async_reconcile_ap_devices`, or in a small
    `async_reconcile_primary_device_macs` called from the same places). Ports that show up later are
    added on the next refresh.
D3. Collisions on the single-entry model: only devices of this entry count. HA raises
    `DeviceConnectionCollisionError` only for a same-entry clash, for example an AP/switch device of
    this entry holding the MAC. In that case skip that MAC and log a debug line once per MAC (not every
    poll). Apply the same same-entry-only rule to AP/switch MACs: change
    `find_other_device_with_connection` (or add a sibling helper) so on the single-entry model it
    ignores other entries' devices. That also closes #17's "debug line every poll" item for these
    paths.
D4. Multi-entry model (HA < 2026.10, minimum 2025.10): no change in behavior. Keep today's skip rule,
    add only MACs no other device claims, and never merge.
D5. Don't touch the device name, `name_by_user`, area or identifiers. Only connections change.
D6. Docs: in USER_GUIDE (Devices), say the Firewalla device carries its port MACs on HA 2026.10+ so
    network-map integrations can link APs to it. Version 2.11.0.

## Allowed visible changes

- On the live box, the Firewalla Local gateway device gains 4 MAC connections (eth0–eth3). Nothing
  else changes:
  - the UPnP device is unchanged;
  - no device is created or removed;
  - no unique ID or entity ID changes.

## Verification

V1. ruff check and format; mypy (`/tmp/claude-1000/fw-venv-314`); pytest on both venvs
    (`/tmp/claude-1000/fw-venv` HA 2026.2, `/tmp/claude-1000/fw-venv-314` HA 2026.10.4).
V2. Tests:
    - single-entry: the MACs are added; a MAC held by another entry's device is still added and that
      device is untouched; a same-entry clash is skipped and logged once; a second refresh makes no
      registry write; a port that shows up later is added;
    - multi-entry: today's behavior, a MAC held by another device is skipped;
    - name and area are never changed.
V3. Live after install: the Firewalla Local gateway device has the 4 port MACs; the UPnP device's
    connections are unchanged; firewalla_local entity count and IDs are unchanged; no repairs; no
    Firewalla Local errors in the log.

## Tasks in order

T1. D1–D5 code and tests. One commit.
T2. D6 docs and version 2.11.0. One commit.
— CP1 after T2. Stop and report.
T3 (coordinator): merge, tag, zip, release; update #16.

## Checkpoints

- CP1: commits, V1 for both venvs, V2 test names, confirmation that only connections change.

## Gotchas

- Use `new_connections`, not `merge_connections`, because the latter is deprecated.
- Don't use `async_get_device`; use the helpers in `helpers/device_registry.py`.
- The 2.10.2 "taken MAC" rule (`find_other_device_with_connection`) searched every entry. D3 narrows
  it on the single-entry model only.
- Vocabulary rule. Synthetic fixtures only. Never read /srv/secure_share/userdata/.

## Review log

CP1 round 1 (2026-12-23): commits 899f193 and 1e5d278.
- Pre-review (Sonnet): PASS. ruff and mypy clean. pytest: 835 passed on HA 2026.2; 995 passed and 1 skipped on HA 2026.10.4.
- Review (Opus, high): APPROVED. Read the HA 2026.10.4 source.
  - A MAC also held by another integration's device triggers no collision handling, merge, via-device change or repair.
  - The other integrations' `async_get_or_create` only looks up devices within their own entry.
- Implementer deviations accepted:
  - the AP MAC-skip test now branches on the device model;
  - a coordinator `elif` runs the primary-MAC reconcile when there is no wireless manager.
- D4 wording: on multi-entry HA, nothing is added to the primary device. No skip rule applies there.
- Follow-ups, added to #17:
  - Guard against a tracker MAC that equals a port MAC. It cannot happen with live data: none of the 57 trackers has one.
  - Remove the dead fallback branches in `find_other_device_with_connection`.
  - The skip-log set is never cleared.
- V3 additions:
  - The Firewalla gateway device name is unchanged.
  - The SNMP Switch Manager gateway device is unchanged.

## Done

2026-12-22: 2.11.0 released, installed and verified live (V3).
- The Firewalla Local gateway device holds the 4 port MACs.
- The UPnP gateway device is unchanged.
- No other device changed.
- All earlier entities are kept, and none are unavailable.

2026-12-22: SNMP Network Manager 0.1.12 (asucrews/snmp-network-manager#5) installed and draws the gateway→AP edge; #16 closed.
