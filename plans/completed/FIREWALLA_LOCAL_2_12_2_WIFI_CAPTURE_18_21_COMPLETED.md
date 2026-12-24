# Firewalla Local 2.12.2: capture the FWAPC Wi-Fi status endpoints (#18–#21)

Branch `feat/2-12-2-wifi-capture`, cut from `main` `5b38dc6` (2.12.1). This integration is read-only.
No unique ID, entity ID, entity, option or default may change. Public repo: generic text only.

## Goal and scope

User order (2026-12-24): follow-ups (2.12.1, done) → Wi-Fi → switch telemetry (#22).

This release only **captures** four FWAPC read endpoints so the next release (2.13.0) can decide entities
from real data, the same two-step approach as 2.11.1 → 2.12.0 for the wired topology:

| Issue | Endpoint | Result key |
|---|---|---|
| #18 | `GET /status/ap/<uid>/live_stats`, one per AP uid | `apLiveStats` (map uid → payload) |
| #19 | `GET /status/ssid` | `ssidStatus` |
| #20 | `GET /status/station` | `stationStatus` |
| #21 | `GET /status/group/<id>`, one per AP group id | `apGroupStatus` (map id → payload) |

Out of scope: any new entity or attribute, `/status/station/<mac>`, #10 (but the capture should show
whether live stats carry a per-radio utilization to compare with `channelUtilization`), #22.

## Decisions

D1. **Fetch at diagnostics download only. User decision 2026-12-24.** Normal polls do not change and send
    nothing new. `async_get_config_entry_diagnostics` calls a new client method that sends one request
    with only these `fwapcOps` (same GET-op shape as `_build_fwapc_ops`) and returns the result keys.
    Prefer a request that carries only the ops; if the box only answers `fwapcOps` inside a full
    `init`, use `init` and keep only the four result keys. Record which one worked in Payload facts.
    Timeout: the existing pairing timeout (15 s). Any failure (timeout, error, missing key) never breaks
    diagnostics: the section then holds `{"error": "<exception class name>"}` or per-key `null`.
D2. **Ids.** AP uids: the AP asset ids the wireless manager already knows (`get_access_points()`, only
    real APs, not switches). Group ids: from the last init payload's AP controller config
    (`networkConfig.apc`); the implementer finds the field. If no group id exists, send no group op and
    record `apGroupStatus: {"skipped": "no group ids"}`.
D3. **Output.** A new top-level diagnostics key `wifi_capture` with `fetched_at` (UTC ISO), `request`
    (`"fwapcOps-only"` or `"init"`), and the four redacted results. Nothing is stored on the coordinator.
D4. **Redaction: default deny, shape kept.** A new function in `helpers/init_payload_redaction.py`, sharing
    the dump's `_RedactionContext` so MAC tokens match the rest of the file (so a station's token equals
    its `staInfo` token and an AP's uid token equals its asset token):
    - dict keys: `_redact_key` (MAC keys become tokens; other keys kept);
    - numbers, bools, null: kept;
    - MAC-shaped strings: consistent MAC token; IPv4-shaped strings: redacted;
    - other strings: kept only when the key is in a small enum allowlist (`band`, `type`, `mode`,
      `state`, `status`, `role`, `phyMode`, `standard`, `security`, `encryption`, `width`, `bandwidth`,
      `channel`, `radio`, `intf` and similar non-identifying fields the implementer finds) **and** the
      value is at most 32 characters of `[A-Za-z0-9 ._:/+-]`; everything else becomes `**REDACTED**`.
      Never keep `ssid`, `name`, `hostname`, `ip`, `sn`, `serial`, keys or hashes.
    - Lists keep their length.
    Add tests with synthetic payloads (fixture MACs `02:00:00:…`, IPs `192.0.2.x`) proving names, SSIDs,
    IPs and free text do not survive and that tokens match the main dump.
D5. **No #10 change.** Utilization meaning stays open; the capture is evidence only.
D6. **Version 2.12.2** (patch: diagnostics only) in `manifest.json` and `pyproject.toml`. Release notes in
    the GitHub release body. USER_GUIDE: one line in the diagnostics section saying the download also
    fetches these four Wi-Fi status sources, redacted, and takes up to 15 s longer.
D7. **One download must be enough (planner amendment after CP1 report).** Two parts are guesses that can
    only be confirmed live: the ops-only request form and the group id location (`networkConfig.apc.groups`).
    - Request fallback: if the ops-only request succeeds but none of the four result keys is present, send
      one full `init` with the same `fwapcOps` (the runtime request's fields plus these ops) and keep only the
      four keys; `request` then reads `"init-fallback"`. Still one diagnostics call, total time bounded by
      2 x 15 s.
    - Group id discovery aid: add `apc_key_paths` to `wifi_capture`: the sorted list of key paths (names only,
      no values, depth <= 3, MAC-shaped keys tokenized) under the last init payload's `networkConfig.apc`, so the
      real group field can be found from the same download if the guess is wrong.
    - Tests for both.
D8. **Pre-review round 1 amendments (planner).**
    - Keys (B1): in `wifi_capture` (results and `apc_key_paths`), a dict key is kept only if it looks like a
      field name (`^[A-Za-z][A-Za-z0-9_]{0,40}$`, no spaces or dashes), a uuid, an opaque uid already present as
      an asset key in the last init payload, or becomes a MAC token (MAC-shaped in any common form, including
      12 hex digits without separators). Every other key becomes a stable per-dump token (`KEY_1`, `KEY_2`, …).
      Also tokenize any key equal (case-insensitive) to a known SSID or host name from the last init payload,
      since a one-word SSID looks like a field name.
    - Timeout (B2): wrap each capture send in `asyncio.timeout(_PAIRING_TIMEOUT_SECONDS)`; the message-level
      `COMMAND_TIMEOUT` alone does not bound the HTTP call. Total stays at most about 2 x 15 s.
    - Fallback on failure: if the ops-only request raises (other than cancellation) or times out, also try the
      full init once (still bounded by the second timeout); `request` reads `"init-fallback"` and the first error
      class goes in `first_error`.
    - Enum values: drop the space from the allowed characters.
    - Tests: keys (SSID-like, host-like, spaced, 12-hex MAC, serial-like) are tokenized; a never-returning send
      ends within the bound; diagnostics passes the shared context (a test fails if it stops doing so). Use
      generic fixtures (`Example Host`, `example-ssid`), no personal names.

## Allowed visible changes

- Diagnostics downloads gain a `wifi_capture` section and may take up to about 15 s longer.
- Nothing else: entities, attributes, polls and options are unchanged.

## Verification

V1. `ruff check`, `ruff format --check`, mypy (`/tmp/claude-1000/fw-venv-314`), pytest on both venvs
    (`/tmp/claude-1000/fw-venv` HA 2026.2, `/tmp/claude-1000/fw-venv-314` HA 2026.10.4). Baseline first on
    `5b38dc6` (expect 855 and 1015 + 1 skipped).
V2. New tests: the ops sent (paths, one per AP uid, group skip), diagnostics with success, with a timeout,
    and with missing keys; the redaction tests in D4; normal runtime poll ops unchanged (`_RUNTIME_FWAPC_OPS`
    untouched).
V3. Live, after install: the user downloads diagnostics twice, 1–2 minutes apart, and gives the files to
    the coordinator (kept outside the repo). The coordinator records the shapes in Payload facts below and
    scans both files for any name, SSID, IP or real MAC.

## Tasks in order

- T1 client method + diagnostics section (D1–D3) with tests.
- T2 redaction (D4) with tests.
- T3 docs line, version (D6), Review log.

## Checkpoints

- CP1 after T3: pre-review Sonnet (medium), review Claude Opus (Codex out of credits).
- After release + V3: the coordinator writes Payload facts and plans 2.13.0 (entities), with the user.

## Gotchas

- Read-only: GET ops only. Never send a `set`/`cmd`.
- Don't add these ops to `_RUNTIME_FWAPC_OPS` or `_PAIRING_FWAPC_OPS`.
- Switches are in the AP asset list on this box (2.6.1 lesson): use only real APs for live_stats.
- Vocabulary rule: published keys say "host", never "device" (diagnostics keys included if the vocabulary
  test covers them).
- Work only in this worktree (`/tmp/fw-2122`); never edit the shared checkout.

## Payload facts

Captured 2026-12-24 from two live 2.12.2 diagnostics downloads about 48 minutes apart (one box, one AP7, two
Firewalla switches). Both used `request: "fwapcOps-only"`, so the ops-only init form works; no fallback ran.
Privacy scan of both files: only token strings plus `band`, `intf`, `phymode` enum values; no odd map keys;
the only large numbers are epoch timestamps and byte rates.

- `apLiveStats` (#18): one entry per AP uid, `{"info": {"ports": {}}, "errors": []}` in both samples. No per-radio
  data, no utilization, nothing to compare with `channelUtilization` (#10 stays open).
- `ssidStatus` (#19): `info` keyed by SSID profile uuid: `ssid`, `paused` (bool), `phy` (list of station MACs).
  `paused` matches the existing SSID status binary sensors and the `phy` lengths match the existing per-SSID
  Clients sensors exactly. Nothing new.
- `stationStatus` (#20): `info` keyed by station MAC; each record has the same field set as `hosts[].staInfo`
  (rates, rssi, snr, channel, band, intf, bssid, phymode, nss, idle, state, caps, assoc/disassoc times,
  `connStats`, `assetUID`, `ts`). Station count equals the SSID `phy` total. Nothing beyond `staInfo`.
- `apGroupStatus` (#21): no group ids. `networkConfig.apc` has only `assets`, `assets_template`,
  `globalSysConfig` and `profile`; this box has no AP groups.

Outcome (user decision 2026-12-24): no 2.13.0 entities. #18–#21 closed as not planned with these facts; the
capture is removed in 2.12.3 so diagnostics downloads are fast again (#26 closes with it).

## Review log

- 2026-12-24: plan written; user chose D1 (fetch at diagnostics download).
- 2026-12-24: implementer T1–T3 done, STOP at CP1 (commits `1b384a7`,
  `7d567e1`, plus the T3 commit below). What was done: new client method
  `async_get_wifi_capture_payload` (ops-only init, 15 s COMMAND_TIMEOUT,
  per-AP/per-group keys assembled into the four result maps); diagnostics
  `wifi_capture` section (`fetched_at`, `fetched_at_timestamp`, `request`,
  four redacted results, `{"skipped": "no group ids"}` when no group ids,
  `{"error": "<class>"}` on any failure); D4 `redact_wifi_capture`
  default-deny sharing the dump token registry; USER_GUIDE diagnostics line;
  version 2.12.2 in `manifest.json` + `pyproject.toml`. Venvs: pytest
  866 passed (`/tmp/claude-1000/fw-venv`, HA 2026.2) and 1026 passed
  + 1 skipped (`/tmp/claude-1000/fw-venv-314`, HA 2026.10.4); ruff check,
  ruff format --check and mypy clean. Request form implemented:
  **fwapcOps-only** (an `init` message whose data holds only COMMAND_TIMEOUT
  + `fwapcOps`, no `get`/`includeInactiveHosts`). Reasoning: the box runs
  `fwapcOps` inside init, and the plan's first preference is a request that
  carries only the ops; a bare `get` message has no documented `fwapcOps`
  support, while an ops-only init is the smallest change from the proven
  runtime/pairing inits. Whether the box answers it can only be confirmed
  live (V3): if the download's `wifi_capture.request` reads
  `"fwapcOps-only"` with populated results, the form worked; if results are
  null with no error, the fallback is a full init keeping only the four
  keys. Deviations: (1) `fetched_at_timestamp` (epoch twin) added beside
  `fetched_at` — required by `test_time_contract.py`, which fails any bare
  `_at` key; (2) group ids read from the presumed `networkConfig.apc.groups`
  mapping — no group field exists anywhere in the repo or docs, so V3 must
  confirm the location (a wrong guess degrades to the `skipped` marker, not
  an error); (3) AP uids filtered through the manager's `is_access_point`
  (model `fwap*` or live data), so a real AP with neither is silently
  skipped — conservative, matches the entity-creation rule.
- 2026-12-24: planner added D7 (init fallback + apc key paths) after the CP1 report, before pre-review.
- 2026-12-24: implementer did D7 in one commit (see below), re-ran V1 on both
  venvs (ruff, format, mypy clean). The client returns `(result, request_form)`;
  an ops-only answer with none of the capture keys triggers one full init
  (runtime fields + same ops, only the four keys kept, `request` reads
  `"init-fallback"`); a partial ops-only answer never falls back. Diagnostics
  adds `apc_key_paths` (sorted, names only, depth <= 3, MAC segments tokenized
  with the dump registry). USER_GUIDE now says up to 30 s. Time bound holds:
  still one diagnostics call, at most two 15 s inits.
- 2026-12-24: implementer did D8 in one commit (see below), re-ran V1 on both
  venvs (ruff, format, mypy clean). Dict keys in the capture and key paths
  follow the keep rule (field-like, uuid, known asset uid, MAC incl. 12-hex,
  else stable KEY token; known SSID/host names from the last init payload
  always tokenize). Each capture send is wrapped in
  `asyncio.timeout(_PAIRING_TIMEOUT_SECONDS)`; an ops-only raise or timeout
  (other than cancellation) falls back to one full init with `first_error`
  set. Enum values lost the space. New tests pin the key rule, the timeout
  bound, the shared registry, and generic fixtures; USER_GUIDE needed no
  change (bound still 30 s).
- 2026-12-24: pre-review round 2 PASS (Sonnet); review APPROVED (Claude
  Opus). Pre-PR: one-word known-name test (fails with the check removed) plus
  AP names (`apc.assets[*].sysConfig.name`) and AP group names
  (`apc.groups[*].name`) in `known_names`, with a diagnostics test. Follow-ups:
  `first_error` is lost when the fallback also fails; SSIDs that appear only in
  `staInfo`/interface records and the no-init-payload case stay uncovered; V3
  scans numbers and keys in a live download for anything the rules missed.
- 2026-12-24: pre-review round 1 (Sonnet): FIXES NEEDED (B1 non-MAC keys kept verbatim, B2 timeout not enforced). Planner added D8.
- 2026-12-24: merged (PR #27), released 2.12.2, installed; V3 done (Payload facts). Plan completed.
