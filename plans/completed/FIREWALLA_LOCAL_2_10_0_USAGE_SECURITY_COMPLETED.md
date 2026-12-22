# Firewalla Local 2.10.0: usage, data plan, security, new devices, settings (#14)

Branch `feat/usage-security-2-10-0` from `main` (2.9.0). All read-only.

## Goal and scope

Turn payload data the integration already receives but doesn't expose into entities (user choice
2026-12-22: all four groups). No new API calls, no writes.

Out of scope: switches (no live data, #3), Gold update entity (`versionUpdate` meaning is
unconfirmed: it equals the installed version today), VPN client profile lists, license/keys.

## Payload facts (2.7.0 dump + live 2.9.0)

- `monthlyDataUsageOnWans.<wan_uuid>`: `totalDownload`, `totalUpload` (bytes). Already parsed by
  `integration_manager.get_current_wan_usage_summaries()` (wan_name via `get_available_wans`);
  today only the System Status `current_wan_usage` attribute uses it. Live: ISP 1 ~2.75 TB down.
- `dataUsagePlan`: `{total: <bytes>, date: 1, wanConfs: {<wan_uuid>: {enable: bool, total: <bytes>,
  date: <day of month>}}}`. Live: two WANs, caps 1 TB and 2 TB, reset day 1.
- `weakPasswordScanResult`: `{tasks: {<id>: {state: "complete", ts, ets, pendingHosts, results:
  [{host, result: [...], ts}]}}, lastCompletedScanTs}`. Live: 90 results, all `result: []`.
- `recentBlockStatsAggr`: list of `{ts, du: 86400, blockStats: [{key, since, identityCnt,
  deviceCnt, destCnt, identities, records}]}` (7 days). `key` is a block category (redacted in the
  dump; take it as an opaque string).
- `dailyInboundBlockStats`: list of `{ts, records: [{country, cnt}], deviceCnt, intfCnt,
  countryCnt}` (7 days).
- `scan.upnp`: list of `{public: {...}, private: {...}, protocol, enabled, description, ttl, local,
  expire, lastSeen, ts}`. Live: 1 mapping.
- `hosts[].firstFound` (epoch seconds). Live: 1 in the last 24 h, 6 in 7 days.
- `dohConfig {killSwitch, selectedServers, allServers, customizedServers}`, `safeSearchConfig
  {bing, duckduckgo, google, youtube: "on"/"off"}`, `remoteSupport` bool, `releaseType` str,
  `no_auto_upgrade` bool.
- AP live: `imageLastUpdateTs`, `lastConfigApplyTs` (epoch seconds).

## Decisions

D1. WAN usage sensors per WAN in `get_current_wan_usage_summaries()`, on the router device:
    "{wan} downloaded this month", "{wan} uploaded this month", "{wan} data used this month"
    (download + upload). Bytes, device class data size, `total_increasing` (the monthly reset reads
    as a meter reset, which is correct). None when the WAN has no usage entry. Unique IDs
    `wan_<uuid>_usage_download` / `_usage_upload` / `_usage_total`. Created for WANs present at setup.
D2. Data plan per WAN with `dataUsagePlan.wanConfs.<uuid>.enable == true` and a positive `total`:
    "{wan} data plan" (bytes, diagnostic, attribute `reset_day`) and "{wan} data plan used" (%,
    measurement, 1 decimal = (download + upload) / total x 100; can exceed 100). Unique IDs
    `wan_<uuid>_data_plan` / `_data_plan_used`. Assumption to confirm in V3: Firewalla counts
    download + upload against the cap (compare with the app's plan screen). The top-level
    `total`/`date` is ignored (per-WAN entries exist; record if a box has none).
D3. Security sensors on the router device:
    a. "Weak passwords": number of hosts whose `result` list is non-empty in the newest task with
       `state == "complete"` (max `ets`). Attributes `hosts_scanned` (len results), `weak_hosts`
       (host display names resolved through the host manager when the `host` value matches a host
       IP or MAC, else the raw value; max 20). None when no completed task.
    b. "Last weak-password scan" (timestamp from `lastCompletedScanTs`, diagnostic).
    c. "Blocked destinations (24 h)": newest `recentBlockStatsAggr` entry (max `ts`); state = sum of
       `destCnt` over `blockStats`; attributes `host_count` (max of `deviceCnt`), `by_category`
       ({key: {destinations, host_count}}), `window_start` (iso from `ts`). Measurement.
    d. "Blocked inbound (24 h)": newest `dailyInboundBlockStats` entry; state = sum of `records[].cnt`;
       attributes `countries` (`countryCnt`), `top_countries` (top 5 by cnt), `window_start`.
    e. "UPnP mappings": count of `scan.upnp` entries with `enabled` true; attribute `mappings` list of
       {protocol, public_port, private_ip, private_port, description} (max 20).
    Assumption to confirm in V3 for c/d: compare totals with the app's blocked counts for the day.
D4. New hosts on the router device: "New hosts (24 h)" and "New hosts (7 days)" = hosts with
    numeric `firstFound` within 86400 / 604800 s of the runtime data's reference time (same
    reference the online counts use, `activity_basis().reference_at`). A host counts when
    `reference_at - firstFound <= window` (no lower bound: a `firstFound` after the reference is
    still new). None when `reference_at` is None. Attribute `hosts`: names (host display name, else
    MAC), newest first, max 20. Measurement.
    Vocabulary (decided at CP1, repo rule in docs/ARCHITECTURE.md): published keys and labels say
    `host`, never `device`, so D3c/D4 use `host_count` / `hosts` and "New hosts".
D5. Settings as System Status attributes (no new entities): `doh_servers` (selectedServers list),
    `doh_kill_switch`, `safe_search` ({engine: bool from "on"}), `remote_support`, `release_type`,
    `auto_upgrade` (= not `no_auto_upgrade`). None when absent.
D6. AP diagnostic timestamps (APs only, unique IDs `ap_<asset_id>_...` so the AP reconcile keeps
    them): "Last firmware update" (`imageLastUpdateTs`), "Last config applied" (`lastConfigApplyTs`).
    Epoch seconds; accept milliseconds if > 1e12.
D7. Version 2.10.0; USER_GUIDE and README sections for all of the above, including the two V3
    assumptions (D2 plan math, D3 c/d counts).

## Allowed visible changes

- Router device: per WAN 3 usage sensors (live: 6), per planned WAN 2 plan sensors (live: 4), 5
  security sensors, 2 new-host sensors.
- AP device: 2 diagnostic timestamps.
- System Status: 6 new attributes.
- Nothing else; existing entities, attributes, unique IDs and entity IDs unchanged.

## Verification

V1. ruff check/format, mypy (`/tmp/claude-1000/fw-venv-314`), pytest (`/tmp/claude-1000/fw-venv`),
    release packaging tests.
V2. Synthetic tests for every decision, including missing/garbage shapes (no tasks, running task
    only, non-list results, strings for counts, bool-as-int, firstFound missing or ms), plan
    disabled/zero total, > 100 % plan use, reconcilers keeping every new entity.
V3 (live): values sane; ISP plan % vs the Firewalla app; blocked counts vs the app; weak passwords 0;
    UPnP 1; new devices 24 h / 7 d plausible.

## Tasks in order

T1. D1 + D2 WAN usage and data plan, tests. One commit.
T2. D4 new devices, tests. One commit.
— CP1: T1–T2. Stop and report.
T3. D3 security sensors, tests. One commit.
T4. D5 settings attributes + D6 AP timestamps, tests. One commit.
T5. D7 docs + version 2.10.0. One commit.
— CP2: T3–T5. Stop and report.
T6 (coordinator): merge, tag, zip, release.

## Checkpoints

- CP1 / CP2: commits, V1, V2 test names, list of new entities (name, unique ID, unit, class,
  category) and new attributes for a synthetic fixture.

## Gotchas

- Unique IDs must not collide with existing schemes (grep `build_entity_unique_id` object_ids; WAN
  entities already use a `wan_<uuid>` scheme for status/speed test: check reconcilers that match on
  `_wan_` or `_speed_test_` don't delete the new ones, and don't match old ones).
- `bool` is an `int`; counts may arrive as strings; lists may be missing.
- Lists in attributes are capped (20) to stay under the recorder's attribute size limit.
- Host names in attributes are fine in HA, but fixtures must be synthetic; this fork is public.
- Don't log payload contents above debug.

## Review log

- 2026-12-22 CP1 stop (T1 done at 975cffb): plan used `devices` for D3c/D4 keys, which the
  vocabulary tests reject. Planner: renamed to `host_count` / `hosts` / "New hosts"; D4 edge cases
  settled (None without reference; no lower bound on the window).
- 2026-12-22 CP1 (7de8e7c..bffdada). Pre-review (Sonnet): PASS, 0 blocking. Review (Opus, Codex
  fallback): APPROVED, 0 blocking; pytest 817 passed. Payload refreshes each update; reference_at
  moves; unique IDs clear of all reconcilers; total_increasing kept (recorder treats <10 % dips as
  noise, the monthly drop as a reset). Follow-ups: missing download/upload counts as 0; no
  usage/plan reconciler (setup-time only); negative bytes pass; optional suggested GB/TB unit.
  V3: confirm plan % basis (ISP 1 likely >100 %).
- 2026-12-22 CP2 (813fa00..3b0fccf). Pre-review (Sonnet): PASS, 0 blocking. Review (Opus, Codex
  fallback): APPROVED, 0 blocking; pytest 821 passed. Coordinator checked the dump: the newest
  `recentBlockStatsAggr` / `dailyInboundBlockStats` bucket starts at local midnight (13.6 h old
  at payload time), so the value is "today so far", not a rolling 24 h. Planner decision D3f
  (before release, to avoid an entity-ID rename later): rename to "Blocked destinations today" /
  "Blocked inbound today", unique IDs `blocked_destinations_today` / `blocked_inbound_today`,
  translation keys likewise, docs say the count resets at midnight (box time). Other follow-ups:
  single-host weak-password task lowers hosts_scanned; release_type may repeat
  firmware_release_type; blocked destinations 0 vs None on garbage destCnt; weak_hosts may list
  fewer names than the count; by_category double-counts a destination blocked in two categories.
- 2026-12-22 CP2 fix round (9b29697..f36ea5f, D3f). Pre-review (Sonnet): PASS (pure rename +
  docs, pytest 821). Review (Opus, Codex fallback): APPROVED; branch ready for 2.10.0. Follow-up:
  the "today" sensors could be total_increasing instead of measurement for long-term statistics.

## Done

## Done

2026-12-22: V3 done. The user confirmed ISP 1 plan % matches the app (145.9 %). Weak passwords 0, UPnP 0, new hosts 2 / 7; blocked-today counts were not compared. #14 closed.
