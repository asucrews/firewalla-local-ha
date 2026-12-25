# Firewalla Local 2.13.1: review clean-ups (#24 and 2.13.0 follow-ups)

## Goal and scope

Clear every open non-blocking note so nothing is left behind:

- #24 (from the 2.12.1 review): a debug line for repeated reconcile failures; `issue_tracker` points upstream.
- The three 2.13.0 follow-ups recorded in the 2.13.0 plan, not filed as issues:
  1. switch CPU % turns `None` (unknown) when two polls carry identical `cpuUtil` counters;
  2. `get_switches_live()` has no caller;
  3. USER_GUIDE topology retention wording (~line 1040) has the same off-by-one that T4a fixed for live data.
- House-keeping: the 2.13.0 plan is still under `plans/in-process/`; move it to `plans/completed/`.

Out of scope: #10 (waits on Firewalla), any new entity, any behaviour change beyond the CPU hold.

## Decisions

- D1 Reconcile logging: keep the one warning per failure streak. Every later failure in the same streak logs one
  `LOGGER.debug` line with `exc_info=True`, so a lasting fault is traceable with debug logging on. The streak
  still resets on the first success.
- D2 Manifest: `issue_tracker` and `documentation` both point at the fork (`asucrews/firewalla-local-ha`), since
  releases ship from the fork and its USER_GUIDE is the one that matches the fork's entities. `codeowners`
  unchanged.
- D3 Switch CPU %: when the counter delta total is 0 (identical counters, the switch has not refreshed them), return
  the last value computed for that switch instead of `None`. Keep a per-asset last-percent dict next to
  `_prev_switch_cpu_counters`. If there is no last value yet, return the since-boot ratio (same as the first
  poll). Reboot (counter went down) and malformed input keep today's behaviour. When a switch's live data is
  dropped (3rd missing poll), its held percent and its `_prev_switch_cpu_counters` baseline go with it, so a
  returning switch starts from the since-boot ratio like a brand-new switch.
- D4 Remove `get_switches_live()` and its two test assertions; `get_switch_live(asset_id)` stays (used by the
  entities). If a test only exercised `get_switches_live`, rewrite it against `get_switch_live` so coverage of
  the empty/one-switch states remains.
- D5 USER_GUIDE: topology retention at ~1040 reads "kept through up to 2 consecutive missing or malformed polls
  and omitted on the 3rd", matching the live-data wording (~1068) and the wired-tracker wording (~1247).
  Check the whole guide for any other "after 2 consecutive" phrasing and fix it the same way.
- D6 Version 2.13.1 (patch: no new entities, one sensor stops flickering to unknown).
- D7 Process: one checkpoint (CP1) for all tasks; small and low risk. Pre-review Sonnet, review Opus (Codex out).
  Any non-blocking finding from review is fixed in this branch before merge, not deferred (user, Dec 25).

## Allowed visible changes

- Switch CPU sensors hold their last value instead of going unknown between counter refreshes.
- Debug-level log lines (only with debug logging on).
- Integration page links (documentation, issues) go to the fork.
- Version 2.13.1. No entity IDs, unique IDs, names or attributes change.

## Verification

- V1 `pytest` full suite on both HA versions used for 2.13.0 (2026.2 and 2026.10.4) and `ruff check` clean.
- V2 New tests fail on 99be2ef and pass on the branch: identical counters hold the last %; identical counters
  with no last value give since-boot; dropped switch clears the last %; a second reconcile failure logs one debug
  record and no second warning; success then failure warns again.
- V3 `git grep get_switches_live` is empty; `git grep -n "after 2 consecutive" docs/` is empty.
- V4 After install (user): 252 Firewalla entities unchanged; switch CPU sensors not `unknown` over an hour.

## Tasks in order

Branch `fix/2-13-1-cleanups` from main 99be2ef (worktree /tmp/fw-2131). One commit per task.

- T1 D1 reconcile debug line + tests.
- T2 D3 CPU hold + tests.
- T3 D4 remove `get_switches_live` + test adjust.
- T4 D2 manifest links, D5 USER_GUIDE wording.
- T5 D6 version 2.13.1 (`manifest.json`, `pyproject.toml`); move the 2.13.0 plan to `plans/completed/` with the
  `_COMPLETED` suffix; review log line here. Push the branch, open the PR (`Closes #24`).
  — **CP1** —
- After approval, with the user's OK: merge, release 2.13.1 (zip as for 2.13.0), user installs and restarts → V4,
  close #24, move this plan to completed.

## Checkpoints

- CP1 (after T5): commits, V1 counts for both HA versions, V2 fail/pass list, V3 output, `git diff --stat
  99be2ef`. Pre-review, then review.

## Gotchas

- The fork is public: no IPs, hostnames, MACs or names in code, tests, commits or the PR.
- `_compute_switch_cpu_percent` updates `_prev_switch_cpu_counters` before the delta check; keep that order so
  the next delta is still measured from the latest counters.
- The coordinator test for the warning must use `caplog` at DEBUG level to see the new line.

## Review log

- 2026-12-25: planned (Opus). User: work through #24 and leave no follow-ups behind.
- 2026-12-25: implemented T1-T5 (Spark).
- 2026-12-25: T2a (Spark, d6f175d): planner ruling that "starts fresh" means pruning the counter
  baseline too; added advanced-counters-after-drop test (fails on T2 with 50.0 vs 26.7).
- 2026-12-25: T2b (Spark): pre-review notes — D3 now names the baseline prune; the
  `.get(asset_id, since_boot)` default is commented as a defensive fallback.
- CP1 review (Opus): APPROVED; doc fix T2c.
