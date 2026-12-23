# Firewalla Local 2.10.2: 2.10.1 follow-ups (#15)

Branch `fix/2-10-2-followups-15`, cut from `main` (2.10.1). This integration is read-only. No unique ID
or entity ID may change.

## Goal and scope

Close issue #15 (user request 2026-12-22, "okay let do 15").

| #15 item | Outcome |
|---|---|
| Empty host list at setup deletes every auto-tracker device | D1 |
| USER_GUIDE: a helper's device link is lost | D2 |
| Test environment on HA 2026.10+ | D3 |
| Deprecated `async_get_device` / `DeviceEntry.config_entries` | D4 |
| An AP that appears after setup needs a reload for status/health/uptime | D5 |
| Mount slug collision `/a_/b` vs `/a/_b` | Won't fix (D6) |
| Offline Wi-Fi client turns `not_home` (moved from #13) | Live check V3; no code |

## Decisions

D1. In `async_reconcile_device_tracker_entities`, removing a tracker because its host is gone
    requires a non-empty `known_host_macs`. If the inventory is empty (a setup refresh with no hosts
    and no Wi-Fi clients), keep every auto tracker and its device and log one debug line. Removal
    when the Wi-Fi client tracker option is turned off still happens with an empty inventory. The
    only caller today is `__init__.py:145`. Guard inside the function so any future caller gets it too.
D2. USER_GUIDE, next to the 2.10.1 note on tracker devices: a helper or other entity the user
    attached to an auto tracker's device loses its device link when that device is removed.
D3. Tests must pass on two HA versions:
    - the current env (`/tmp/claude-1000/fw-venv`, HA 2026.2);
    - an env on HA 2026.10 or newer.
    `/tmp/claude-1000/fw-venv-314` has HA 2026.10.4 with pytest-homeassistant-custom-component
    0.13.375, but tests error at setup: `habluetooth.util` has no `recover_adapter`. That is a
    package-version mismatch in the venv. Fix it with the pins that pytest-homeassistant-custom-component
    expects (uv is available), or build a new venv at `/tmp/claude-1000/fw-venv-2026-10` (uv; HA 2026.12
    if a matching pytest-homeassistant-custom-component exists, else 2026.10). This touches no repo files.
    Then fix every test that fails only because of the single-entry device model. Code behavior must
    stay right on both models: the minimum HA is 2025.10 (`hacs.json`). Tests that only make sense in
    one model use `pytest.mark.skipif` on the detected model. Each skip carries a reason.
    In `docs/RELEASE_CHECKLIST.md`, write down that the suite runs on both HA versions. Give the venv
    recipe and no local paths. In the plan's Review log, record which venv and versions were used.
D4. Remove direct uses of the deprecated APIs, using feature detection the way
    `helpers/device_registry.py::async_get_entry_device` already does:
    - `device_tracker.py:198` and `managers/integration_manager.py:3156`: `async_get_device`.
    - `managers/integration_manager.py:3295` and anywhere else: `DeviceEntry.config_entries`.
      Add a helper such as `device_belongs_to_entry(device, entry_id)` that uses `config_entry_id`
      when the attribute exists, else `config_entries`.
    - Grep the code for `primary_config_entry`, `config_entries_subentries`, `suggested_area` and
      `via_device=` too.
    Under the 2026.10+ venv, no deprecation warning from these may be logged. Add a test that turns
    `homeassistant.helpers.frame` reports into failures, or check caplog. The implementer may choose.
D5. Copy the 2.10.1 D7 pattern (coordinator listener plus an added-keys set, released by
    `entry.async_on_unload`) for every per-AP entity: status, health, uptime and the rest
    `async_setup_entry` creates per AP, on sensor and binary_sensor. Remove the per-port-only sets if a
    per-AP set covers them. Do not duplicate anything. Use the same unique IDs that setup creates.
    Switches use the same AP code path, so they get this too. The device for a new AP must also be
    created; check whether `async_reconcile_ap_devices` already does that on refresh.
D6. Won't fix the mount slug collision. It needs two mounts whose directory names start or end with
    `_` at the same path depth. Firewalla mounts are set by the firmware and none does that. Changing
    the escape again would risk the live slugs.
D7. Version 2.10.2.

## Allowed visible changes

- After an empty setup refresh, auto trackers and their devices stay.
- A new AP or switch gets all its entities without a reload.
- Nothing else visible. No unique ID or entity ID changes.

## Verification

V1. ruff check and format; mypy (`/tmp/claude-1000/fw-venv-314`); pytest on both HA venvs (D3);
    release packaging tests.
V2. Tests:
    - D1: an empty inventory keeps trackers and their devices; option off still removes them.
    - D4: no deprecation report on 2026.10+; the 2026.2 path still works.
    - D5: an AP added after setup gets all its entities; no duplicates across refreshes or reloads;
      listeners are released on unload.
V3. Live, after install:
    - no entity changes;
    - an offline Wi-Fi client turns `not_home` within a few minutes (user turns off a phone's Wi-Fi
      or the coordinator watches a client leave);
    - the HA log has no Firewalla Local deprecation warnings.

## Tasks in order

T1. D3: test env on HA 2026.10+, test fixes for the single-entry model, RELEASE_CHECKLIST.
    One commit for repo changes.
T2. D4: deprecated APIs, with tests. One commit.
T3. D1 + D2: empty-inventory guard, USER_GUIDE note, tests. One commit.
T4. D5: dynamic AP add, with tests. One commit.
T5. D7: version 2.10.2. One commit.
— CP1 after T5: stop and report.
T6 (coordinator): merge, tag, zip, release; update #15.

## Checkpoints

- CP1 report: commits; V1 on both venvs with pass counts and skips listed; V2 test names; any
  version-dependent code paths; confirmation that no unique ID or entity ID changed.

## Gotchas

- The minimum HA is 2025.10, so every registry call needs a fallback for the multi-entry model.
- Never delete devices other than this entry's MAC-only tracker devices. The rule from the 2.10.1 D2r
  stands.
- Vocabulary rule (docs/ARCHITECTURE.md): published keys and labels say `host`.
- Fixtures are synthetic only; the fork is public. Never read /srv/secure_share/userdata/.
- Venvs go under /tmp/claude-1000/, never in the repo.

## Review log

- **T1 (D3) test env**: Fixed `/tmp/claude-1000/fw-venv-314` (Python 3.14.5, `homeassistant==2026.10.4`, `pytest-homeassistant-custom-component==0.13.375`) by constraining `habluetooth==7.1.2`, `bluetooth-auto-recovery==1.6.4`, `bleak==3.0.2`, `dbus-fast==5.0.22`, and `home-assistant-intents==2026.10.6` from Home Assistant's `package_constraints.txt`. Baseline env: `/tmp/claude-1000/fw-venv` (Python 3.13.5, `homeassistant==2026.2.3`, `pytest-homeassistant-custom-component==0.13.316`).

CP1 round 1 (2026-12-22): commits eacdf94, 294bd6a, 9417811, ac6d49f, 0d9ba6a.
- Pre-review (Sonnet): PASS. ruff and mypy clean; pytest 832 passed on HA 2026.2, 992 passed + 1 skip on HA 2026.10.4.
- Review (Opus): APPROVED.
- Implementer deviations accepted:
  - refresh-time `async_reconcile_ap_devices(prune=False)`;
  - per-port and per-band sets kept;
  - a 2.10.1 test now passes a non-empty inventory;
  - `async_remove_device` on 2026.10+, which behaves like `remove_config_entry_id` on a device that only this entry owns.
- Follow-ups go to #17:
  - contain registry errors in the refresh-time reconcile;
  - the debug log line for a taken MAC now repeats every poll.
- Notes only:
  - the 2026.8–2026.9 lookup path is untested;
  - D1 also keeps a deselected picked tracker until the next setup;
  - band sensors can appear without a reload.

## Done

2026-12-23: 2.10.2 installed and verified. 195 entities, 0 unavailable. An offline Wi-Fi client went home → not_home. #15 closed.
