# Firewalla Local 2.8.0: review follow-ups (#7, #8, #9)

Branch `feat/followups-2-8-0` from `main` (2.7.0). Issues: #7 (2.6.0 follow-ups), #8 (2.6.1),
#9 (2.7.0).

## Goal and scope

Do the follow-up items that can happen on a live box, and close the rest as won't-fix until seen
(user choice, 2026-12-22: "live-relevant set").

In scope:
- #7 F1: per-SSID traffic over-counts when one radio restarts (sum across bands drops partly and
  `total_increasing` reads it as a reset). Fix: per-band SSID traffic sensors (user choice).
- #7 F2: neutral icons for SSID traffic; user-guide note on traffic direction.
- #7 F3: per-band and per-SSID client counts are 0 instead of None when no host has `staInfo`.
- #9: cache the network-name lookup per refresh; dedupe port keys that map to the same port; README.

Out of scope (closed as won't-fix until seen): #7 F4, F5; all of #8; #9 en.json item.

## Decisions

D1 (user). Replace each SSID's `Transmitted` / `Received` sensor with one per band. For every
    SSID profile (same option gate as today, `get_enabled_ssid_entities`) and every band in
    `("2g", "5g", "6g")`, create `FirewallaSsidBandTransmittedSensor` and
    `FirewallaSsidBandReceivedSensor`.
    - Unique ID object_id `ssid_<profile_uuid>_<band>_tx_bytes` / `ssid_<profile_uuid>_<band>_rx_bytes`
      (same `build_entity_unique_id` as the other SSID sensors, so the D12 `ssid_<uuid>` prefix
      reconcile keeps them).
    - Value: sum of `txBytes` / `rxBytes` over every live interface (`assets.<id>.aps.*`) whose
      `ssid` equals the profile SSID and whose `band` equals the sensor band, across all APs.
      None when no such interface exists in this refresh. Negative or non-int values skipped (as now).
    - Device class data size, unit bytes, `state_class` `total_increasing` (unchanged).
    - Name through the existing band placeholder pattern (`TRANS_PLACEHOLDER_BAND`,
      `_format_band_label`), e.g. "Transmitted 2.4 GHz" / "Received 6 GHz". New translation keys
      `ssid_band_tx_bytes`, `ssid_band_rx_bytes`; purpose stays `purpose_ssid_traffic`.
    - Enabled by default per instance: `True` when, at setup, the SSID has at least one live
      interface on that band; otherwise `False` (only matters on first registration; avoids
      permanently-None entities for bands an SSID doesn't use). Set
      `_attr_entity_registry_enabled_default` in `__init__`.
    - Remove the old classes `FirewallaSsidTransmittedSensor` / `FirewallaSsidReceivedSensor`, their
      translation and icon keys, and `get_ssid_tx_bytes` / `get_ssid_rx_bytes` (replace with a
      per-band getter).
    - The reconciler must delete the old registry entries whose unique ID is exactly
      `build_entity_unique_id(object_id=f"ssid_{uuid}_tx_bytes")` or `..._rx_bytes` (sensor
      platform). Their history is lost (user accepted).
    - Residual limit, documented: with 2+ APs one AP rebooting still drops a band sum partly.
      Live box has one AP.
D2. Icons for the new per-band traffic sensors: `mdi:swap-vertical` for both (neutral). Add to
    `docs/USER_GUIDE.md`: transmitted = AP to clients (what clients download), received = clients
    to AP (what they upload), seen on live data.
D3. `get_ssid_client_count` and `get_ap_band_client_count` return None when `_has_sta_data` is
    false (no host has `staInfo`), even if live AP data exists. All other paths unchanged (the AP
    total Clients sensor and its D14 rules are not touched).
D4. Network-name lookup for Switch Status `port_<n>_network`: at most one
    `integration_manager.get_networks()` call per coordinator refresh for all switch entities
    (cache keyed to the current coordinator data / refresh; never stale across a refresh).
D5. Port keys: parse with `int(key)`; when two keys give the same port number keep the one whose
    key equals `str(port)`, else the first in sorted key order. `ports` has no duplicates.
D6. README: mention Switch Status beside the AP status sensor, and the per-band SSID traffic sensors.
D7. Version 2.8.0 (entity set changes) in `manifest.json` and `pyproject.toml`.
D8. Close as won't-fix until seen, each with a one-line reason: F4 (same SSID name in two profiles),
    F5 (host dedupe, stale staInfo ts, tuple alignment), #8 all three, #9 en.json for dynamic
    port attributes. Coordinator does this at wrap-up.

## Allowed visible changes

- Live box (4 SSID profiles, option on): 8 SSID traffic sensors removed
  (`sensor.<router>_<ssid>_transmitted` / `_received`); up to 24 new per-band traffic sensors on the
  router device, enabled where the SSID has an interface on that band.
- New sensors' icon `mdi:swap-vertical`.
- Per-band AP client and per-SSID client sensors show unknown instead of 0 only when no host has
  `staInfo` (not expected on the live box).
- Nothing else: AP, switch, System Status, client sensors' values, unique IDs, entity IDs unchanged.
  Nothing in ha-config, packages or dashboards references the removed sensors (checked 2026-12-22).

## Verification

V1. `ruff check .`, `ruff format --check .`, mypy (`/tmp/claude-1000/fw-venv-314`), pytest
    (`/tmp/claude-1000/fw-venv`), release packaging tests.
V2. Tests (synthetic fixtures only): per-band sums across interfaces and APs; None when no
    interface; enabled-default per band; old unique IDs removed by the reconciler and new ones kept;
    a single-band counter drop changes only that band's sensor; D3 None cases; D4 one
    `get_networks()` call per refresh with two switches; D5 duplicate keys.
V3 (live, after release): old 8 gone; new per-band sensors present; per SSID the enabled bands'
    sum ≈ old total at the time; no new repairs or log errors.

## Tasks in order

T1. D1 + D2 (per-band SSID traffic, reconcile, icons, translations, user-guide note), tests. One commit.
T2. D3, tests. One commit.
T3. D4 + D5, tests. One commit.
T4. D6 + D7 (README, user guide, version 2.8.0). One commit.
— CP1: T1–T4. Stop and report.
T5 (coordinator, after approval): merge, tag 2.8.0, zip, release; D8 issue closes after V3.

## Checkpoints

- CP1: commits, V1 output, V2 test names, list of SSID sensor unique IDs before/after for a
  synthetic 2-SSID fixture, confirmation old IDs are removed and nothing else changes.

## Gotchas

- The D12 reconciler keeps everything with prefix `ssid_<uuid>`; the old exact IDs must be removed
  explicitly or they linger as orphans.
- Band keys are `2g`, `5g`, `6g` from the interface `band` field; ignore interfaces with no `ssid`.
- Vocabulary/translation guard tests: every new translation key, purpose and icon key must line up.
- Diagnostics redact SSIDs to one token, so a dump can't show per-SSID splits; tests use synthetic data.
- Fixtures synthetic only; this fork is public.

## Review log

- 2026-12-22 CP1 (51d7b67..2e56cd0). Pre-review (Sonnet): PASS, 0 blocking. Review (Opus, Codex
  fallback): APPROVED, 0 blocking. ruff, mypy clean; pytest 787 passed. Non-blocking notes:
  - D4: after a refresh that replaces the payload and then fails, the cache keeps the previous
    names (entities are unavailable then anyway).
  - D1: a band that first appears after setup leaves its sensor disabled (accepted, documented).
  - Band strings other than 2g/5g/6g are summed but get no sensor (synthetic only).
  - `int()` on an absurdly long digit port key (pre-existing).

## Done

2.8.0 released and verified live 2026-12-22: old 8 SSID traffic sensors gone, 24 per-band sensors present; a 5 GHz counter reset already happened live and only that band dropped (the F1 fix working). #7, #9 closed; #8 closed won't-fix (D8).
