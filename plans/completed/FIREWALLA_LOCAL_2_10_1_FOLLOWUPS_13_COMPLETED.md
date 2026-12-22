# Firewalla Local 2.10.1: 2.9.0 follow-ups (#13)

Branch `fix/2-10-1-followups-13` from `main` (2.10.0). Read-only integration; no new entities.

## Goal and scope

Work through issue #13 (user request 2026-12-22, "need work on 13"). Every item is either fixed
here, kept as a live check, or closed with a reason.

| #13 item | Outcome |
|---|---|
| 1. AP Uplink MAC vs Gold MAC on the map | Not fixable here (see D1). Close with reason; optional upstream request. |
| 2. Offline Wi-Fi client turns `not_home` | Live check only (V3); no code change unless it fails. |
| 3. Unlink entry from a foreign device when its auto tracker is removed | D2 |
| 4. Unpicking a MAC still on Wi-Fi re-creates its tracker | D3 |
| 5. Gold Uptime can flip by one minute | D4 |
| 6. Mount slug collisions | D5 |
| 7. Port errors total with a missing counter | D6 |
| 8. Mounts/ports appearing after setup need a reload | D7 |
| 9. USER_GUIDE AP bullets mis-indented | D8 |
| 10. Nits (stale prune comment, defensive getattr) | D8 |

## Decisions

D1. Item 1 is outside this integration. SNMP Network Manager 0.1.7 matches an `*_uplink_mac`
    value against `attrs.mac` of its topology nodes, and the nodes it builds for SNMP-polled
    devices (the Gold via SNMP, the switches) never carry `attrs.mac`. It keeps their interface
    MACs in a separate `known_mac_to_switch_id` map instead. So no MAC we publish can match the
    Gold node. The fix belongs upstream: also look the uplink MAC up in `known_mac_to_switch_id`.
    No code change here; the coordinator closes the item with this reason.
D2. When the tracker reconcile removes an auto tracker (host gone, or option off) whose registry
    entry is attached to a device this integration doesn't own (not the primary, AP/switch or
    tracked-client device), and that device has no other entity from this config entry left,
    remove this config entry from that device (`async_update_device(...,
    remove_config_entry_id=entry_id)`). Never delete the device and never touch other entries.
D3. Picked → auto: before the tracked-client device prune deletes a tracked-client device, move
    any tracker entity of this entry that is still wanted as an auto tracker (its MAC is on Wi-Fi
    and the option is on) off that device (`device_id=None`), so the registry entry, and with it
    the entity ID, survives. Then prune as today.
D4. Gold Uptime keeps its previous value unless the newly computed boot time differs by more than
    60 s (a real reboot moves it by far more). Same rule is fine for the AP Uptime only if it
    already jitters; don't change the AP sensor otherwise.
D5. Mount slugs: keep every slug that is unique today, so the live unique IDs (`root`, `boot`,
    `boot_efi`, `var_lib_docker`, `log`, `data`) don't change. New rule for non-`/` mounts: escape
    `_` as `__` before turning `/` into `_` (so `/a_b` → `a__b`, `/a/b` → `a_b`), and if the
    result is `root`, use `root__mount`. `/` stays `root`. Test that the six live mounts keep
    their slugs.
D6. Port errors (Gold `nicStates`) is None unless `rxError`, `txError` and `crcError` all parse as
    non-negative ints.
D7. Add entities that appear after setup without a reload, the way the Wi-Fi trackers do (a
    coordinator listener that tracks added keys): Gold disk mounts, Gold ports, AP ports. Never
    re-add or duplicate; removal stays as today.
D8. USER_GUIDE: un-indent the AP "Free storage" and "Uplink MAC" bullets. Update the stale
    comment above the AP prune loop; replace the defensive `getattr(self.coordinator,
    "wireless_manager", None)` with the direct attribute only if the attribute always exists
    (otherwise leave it and say why).
D9. Version 2.10.1.

## Allowed visible changes

- None on the live box beyond: Gold Uptime changes less often; new mounts/ports appear without a
  reload; when an auto tracker is removed, its MAC-only Firewalla Local device is deleted too (D2r,
  user decision 2026-12-22).
- No unique ID or entity ID changes (D5 test guards the live slugs).

## Verification

V1. ruff check/format, mypy (`/tmp/claude-1000/fw-venv-314`), pytest (`/tmp/claude-1000/fw-venv`),
    release packaging tests.
V2. Tests: D2 unlink only when no entity of this entry remains, never the primary/own devices;
    D3 entity ID kept on unpick; D4 jitter held, real reboot passes; D5 live slugs unchanged plus
    the collision cases; D6 missing counter → None; D7 dynamic add with no duplicates across
    refreshes and reloads.
V3. Live after install: no entity changes; Gold Uptime steady; item 2 (an offline Wi-Fi client goes
    `not_home` within a few minutes).

## Tasks in order

T1. D2 + D3 (tracker reconcile and prune), tests. One commit.
T2. D4 + D5 + D6, tests. One commit.
T3. D7 dynamic add, tests. One commit.
T4. D8 + D9 docs, nits, version 2.10.1. One commit.
— CP1: T1–T4. Stop and report.
T5 (coordinator): merge, tag, zip, release; update #13.

## Checkpoints

- CP1: commits, V1, V2 test names, confirmation that no unique ID / entity ID changes.

## Gotchas

- D2r: only this entry's link is removed. That deletes a device only when this entry is its sole
  owner and none of our entities is left on it. Never touch the primary, AP/switch or tracked-client
  devices, or another integration's config entry.
- D5 must not change any slug that exists today.
- D7 listeners must be removed on unload (`entry.async_on_unload`).
- Vocabulary rule (docs/ARCHITECTURE.md): published keys and labels say `host`.
- Fixtures synthetic only; this fork is public.

## Review log

CP1 round 1 (2026-12-22). Pre-review (Sonnet): PASS. Review (Opus): CHANGES REQUESTED.
- The live box runs HA 2026.12.3. Since 2026.10, each device belongs to exactly one config entry. Each auto
  tracker sits on its own connection-only device that only this entry owns (live check: all 57 are
  like that). So D2's "foreign device" case can't happen there, and `remove_config_entry_id` deletes
  the device.
  User decision: delete it. D2 is revised below (D2r).
- D3's detach never runs on a picked→auto unpick: the reload starts with no Wi-Fi data. HA restores
  the entity ID from `deleted_entities` anyway, and the D3 test passes on `main` too. Planner call:
  drop the detach (D3r).
- D8 deviation accepted: the AP bullets are correctly nested under "Diagnostic sensors". No doc change.
- Follow-up notes, not fixed here:
  - The tests run on HA 2026.2 while live runs 2026.12. Move the test env to 2026.10+.
  - `async_get_device` and `DeviceEntry.config_entries` are deprecated, with removal set for 2027.10.
  - The `/a_/b` vs `/a/_b` slug collision needs contrived mount names.
  - An AP that appears after setup still needs a reload for its status, health and uptime entities.

D2r. When reconcile removes an auto tracker, look at the device its registry entry was on. If that
     device has no other entity from this entry, and it is not the primary, an AP/switch, or a
     tracked-client device, then remove this entry from it. Under HA 2026.10+ this deletes the
     device, since it has a single owner; HA keeps its name and area in `deleted_devices`. If the
     device has another config entry (the older multi-entry model), only this entry's link goes,
     as before. Tests must show:
     - the device is deleted when this entry is its only owner;
     - nothing happens while an entity of ours remains;
     - own devices are never touched.
D3r. Remove the D3 detach code. Keep the entity-ID test, but name and comment it as relying on HA's
     restore of `deleted_entities` (a regression guard), not on our code.

CP1 round 2 (2026-12-22): fix commits bc2128e (D2r) and 9b5de19 (D3r).
- Pre-review (Sonnet): PASS. ruff and mypy clean, pytest 828 passed.
- Review (Opus): APPROVED.
Follow-up notes, none of which block, tracked in a new issue:
- If the setup refresh returns an empty host list, every auto tracker device is deleted. Name and
  area come back from `deleted_devices`. Add a guard that skips cleanup when the inventory is empty.
- A helper the user attached to an auto tracker device loses that device link. Document this in
  USER_GUIDE.

## Done

2026-12-22: released 2.10.1, #13 closed. Item 2 live check and review notes are in #15.
