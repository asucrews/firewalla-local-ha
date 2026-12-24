# Firewalla Local 2.12.1: 2.10.2 and 2.12.0 follow-ups (#17, #23)

Branch `fix/2-12-1-followups-17-23`, cut from `main` `ce273f5` (2.12.0). This integration is read-only.
No unique ID or entity ID may change. Public repo: generic text only, no hostnames, IPs, MACs or names.

## Goal and scope

Close issues #17 and #23. The user asked for this first on 2026-12-24 ("follow-ups, Wi-Fi, switch" order);
the Wi-Fi captures (#18–#21) and switch telemetry (#22) are later releases.

| Item | Outcome |
|---|---|
| #17.1 One registry error in the per-poll AP device reconcile fails every poll | D1 |
| #17.2 "Skipping MAC connection" debug line repeats every poll | Already fixed in 2.11.0 (`899f193`, `_logged_skipped_macs`); close with a note |
| #17.3 Entry-filtered lookup path for HA 2026.8–2026.9 has no test | D2 |
| #23.1 After a restart a wired auto tracker whose host left the topology shows `not_home` | D3 |
| #23.2 Free text in diagnostics `errors` only gets MAC/IPv4 redaction | D4 |
| #23.3 USER_GUIDE "no extra tracked-client devices" wording | D5 |
| #23.4 Tracker `switch_name: null` vs Switch Status leaving `upstream_*` out | D6 |

## Decisions

All are planner calls (small, no user-visible trade-off beyond the allowed list).

D1. Contain errors in the per-poll device reconcile. In `coordinator.py` (the refresh path that calls
    `integration_manager.async_reconcile_ap_devices(..., prune=False)` or
    `async_reconcile_primary_device_macs()`), wrap that call in `try/except Exception`. On error, log one
    warning with the exception (`_LOGGER.warning(..., exc_info=True)` the first time), then stay quiet
    until a reconcile succeeds again (a bool flag on the coordinator, reset on success, so a lasting fault
    logs once, not every poll). The refresh still returns its snapshot, so entities keep updating.
    Setup-time reconcile calls in `__init__.py` are not wrapped (a setup failure should still fail setup).
D2. Test the 2026.8–2026.9 entry-filtered lookup path without a new venv. In `tests/`, add a unit test for
    the helper in `helpers/device_registry.py` that takes the entry-filtered branch, using a fake registry
    object that has the 2026.8+ method signature (`async_get_device_by_connection` /
    `async_get_device_by_identifier` with `config_entry_id`) and the pre-2026.10 device model. Assert it
    returns the device for the right entry and `None` for another entry's device. If the helper decides the
    branch from the HA version rather than by feature detection, patch the version constant in the test.
D3. Restart presence for wired auto trackers. `FirewallaDeviceTracker` gains `RestoreEntity`. In
    `async_added_to_hass`, when the tracker is not picked, wired client trackers are enabled, no STA match
    exists, and `_is_wired_auto` is false, set `_is_wired_auto = True` if the last state's `is_wired`
    attribute is `True`. That gives the host-list presence the 2.12.0 plan (D15) intends until the host
    reappears in the tree or turns up on Wi-Fi (the existing `_handle_coordinator_update` rules then take
    over unchanged). Nothing else is restored. Check that `ScannerEntity` plus `RestoreEntity` works on both
    test venvs.
    D3 amendment (pre-review round 1, B1): the `is_wired` attribute is only published while a topology
    attachment exists, so a restored or still-running wired-auto tracker whose host is out of the tree
    writes no `is_wired`, and a second restart (or a restart after the host left the tree while HA was
    running) loses the flag. Save `_is_wired_auto` in `extra_restore_state_data` (a small `ExtraStoredData`
    with one bool) and read it with `async_get_last_extra_data()`; keep the last state's `is_wired`
    attribute only as a defensive fallback when no extra data exists (it never helps an upgrade from
    2.12.0, whose tracker was not a RestoreEntity and saved nothing, and 2.12.1 always saves extra
    data — so the first start after installing 2.12.1 behaves like 2.12.0 with no restored presence,
    and later restarts restore it). Same restore conditions as above.
    Visible attributes do not change. Add a test that goes through the real restore cache across two
    entry reloads (in tree → out of tree across restart → second restart stays home; and left tree while
    running → restart stays home).
D4. Diagnostics `errors`: in `helpers/init_payload_redaction.py` (the `key_lower == "errors"` branch),
    replace every string entry with `**REDACTED**`, keeping the list length so the count of errors is still
    visible. Non-string scalars (numbers, bools, None) keep the current `_redact_scalar` handling.
    `systemDateTime` (a timestamp) and `activeBranch` (a firmware branch name) stay as they are; they
    identify nothing. Update the redaction tests.
D5. USER_GUIDE (`docs/USER_GUIDE.md`, "Hidden, enabled, no extra tracked-client devices" bullet): retitle
    and reword so it says each automatic wired tracker gets its own MAC-only device, the same as automatic
    Wi-Fi trackers, and no other devices are added.
D6. `switch_name` when None: the tracker leaves `switch_name` out when it is None (as it already does for
    `switch_port`), matching the Switch Status `upstream_*` keys. Update the USER_GUIDE line that lists the
    attributes ("omitted if empty/null" applies to `switch_name` too) and the tests.
D7. Version 2.12.1 (patch): `manifest.json` and `pyproject.toml`. The repo has no CHANGELOG; release notes
    go on the GitHub release (draft them in the PR body).

## Allowed visible changes

- Tracker attributes: `switch_name` no longer appears with a `null` value (it is left out instead).
- After a restart, a wired auto tracker whose last state was `is_wired: true` uses host-list presence
  instead of showing `not_home` while its host is out of the topology tree.
- Diagnostics: `errors` strings show `**REDACTED**`.
- One warning (not one per poll) when the per-poll device reconcile fails.
- Nothing else: no unique ID, entity ID, device, entity count, option or default changes.

## Verification

V1. `ruff check`, `ruff format --check`, mypy (as in the 2.12.0 plan), pytest on both venvs
    (`/tmp/claude-1000/fw-venv` HA 2026.2, `/tmp/claude-1000/fw-venv-314` HA 2026.10.4). Record the
    baseline on `ce273f5` first; no test that passed there may fail.
V2. New tests: D1 (reconcile raises → refresh still succeeds, one warning across two polls, flag resets on
    success); D2; D3 (restored `is_wired: true` → home via host list; restored false/absent → old
    behaviour; picked tracker unaffected); D4; D6 (attribute absent when None).
V3. Live, after the user installs 2.12.1: trackers and Switch Status unchanged apart from the allowed list;
    entity count the same as before; no new warnings in the log.

## Tasks in order

- T1 D1 + D2 (#17) with tests.
- T2 D3 + D6 (tracker) with tests.
- T3 D4 (diagnostics) with tests.
- T4 D5 + D6 docs, D7 version and release notes.

## Checkpoints

- CP1 after T4: pre-review Sonnet (medium), then review Claude Opus (Codex is out of credits). The
  reviewer gets the diff, V1 output (baseline and head) and this plan.

## Gotchas

- Read-only integration: no service may write to the Firewalla.
- `RestoreEntity` must not change the unique ID or the default visibility of hidden auto trackers.
- The restore in D3 must not mark a picked tracker or a Wi-Fi-matched tracker as wired.
- Vocabulary rule (`docs/ARCHITECTURE.md`, `tests/test_vocabulary.py`): published keys and labels say
  "host", never "device".
- Release: tag must equal the manifest version; the zip (`firewalla_local.zip`, files at the archive root)
  is built and attached by hand because Actions are off on this fork. The user installs from Marketplace.
- Work in your own worktree; don't edit the shared checkout.

## Review log

- 2026-12-24: plan written.
- 2026-12-24: T1-T4 implemented, CP1 reached (T1 7f6f5ad, T2 09a629b,
  T3 9a2b997, T4 this commit). V1 on head: `ruff check` pass,
  `ruff format --check` 174 files formatted, mypy clean (49 files),
  pytest `/tmp/claude-1000/fw-venv` (HA 2026.2) 854 passed and
  `/tmp/claude-1000/fw-venv-314` (HA 2026.10.4) 1014 passed + 1 skipped
  (the pre-existing multi-entry skip; baseline before the change was
  848 / 1008+1, so +6 new tests, zero regressions). New tests: D1 two
  refresh-containment tests (AP path warns once across two polls, flag
  resets on success, primary-MACs path contained); D2 entry-filtered
  lookup test with a fake 2026.8-style registry; D3 restore test
  (restored `is_wired: true` -> home, false/absent -> not_home, STA match
  wins, picked unaffected); D6 null-`switch_name` omission; D4 errors
  redaction (strings -> `**REDACTED**`, count kept, scalars kept,
  `systemDateTime`/`activeBranch` stay). Deviations: none from the
  allowed visible changes. Notes: (a) D2 covers both
  `async_get_entry_device` and `async_get_entry_device_by_connection`
  (the identifier helper had no coverage); (b) `RestoreEntity` imports
  from `homeassistant.helpers.restore_state` (`restore_entity` exists on
  neither test venv); verified working on both venvs. Release-notes
  draft for the 2.12.1 GitHub release is in the CP1 handoff report
  (no PR opened; implementer stops at CP1).
- 2026-12-24: pre-review round 1 B1 fix (D3 amendment): `_is_wired_auto` is
  now saved via `extra_restore_state_data` and read with
  `async_get_last_extra_data()`; the last state's `is_wired` attribute is
  kept only as a defensive fallback (never helps a 2.12.0 upgrade, which
  saved nothing). New real-restore-cache test across two reloads plus
  leave-while-running then restart (verified it fails without the fix).
  V1 on head: ruff check pass, format clean, mypy clean, pytest HA 2026.2
  855 passed, HA 2026.10.4 1015 passed + 1 skipped (pre-existing skip).
  No visible attribute change. First start after installing 2.12.1 behaves
  like 2.12.0 (no restored presence); later restarts restore it.
- 2026-12-24: CP1 pre-review round 2 PASS (Sonnet); review APPROVED
  (Claude Opus). Follow-up: debug log for later reconcile failures in a
  streak (new issue).
- 2026-12-24: CP1 pre-review round 1 (Sonnet): FIXES NEEDED, B1 blocking (restored wired flag lost on a second restart). Planner amended D3 to use extra restore data.

## Done

- 2026-12-24: merged (PR #25), released as 2.12.1 with the hand-built zip, installed through Marketplace.
- V3 live: 205 Firewalla Local entities, all enabled, same set as before. The only unknown/unavailable entities are 11 that were already unknown before this release (SSID bands an SSID doesn't use, one AP port speed). No tracker publishes `switch_name: null`; wired trackers keep `is_wired: true`. The log check was not possible through the read-only API; no warning was reported by the user.
- Restored wired presence takes effect from the second restart after install (by design, see D3 amendment).
- Follow-ups: #24.
