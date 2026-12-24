# Firewalla Local 2.12.3: remove the 2.12.2 Wi-Fi capture

Branch `chore/2-12-3-remove-wifi-capture`, cut from `main` `11aef03` (2.12.2). Read-only integration. No unique
ID, entity ID, entity, option or default may change. Public repo: generic text only.

## Goal and scope

The 2.12.2 capture showed that none of the four FWAPC Wi-Fi sources adds data on a live install (see Payload
facts in `plans/completed/FIREWALLA_LOCAL_2_12_2_WIFI_CAPTURE_18_21_COMPLETED.md`). #18–#21 are closed as not
planned. User decision 2026-12-24: remove the capture so diagnostics downloads are fast again. #26 (its review
follow-ups) closes with this release.

## Decisions

D1. Remove everything 2.12.2 added for the capture (commits `1b384a7`, `7d567e1`, `b764880`, `b20b6df`,
    `29fb18b`; the docs part of `b786acc`): the client capture method and its constants, the `wifi_capture`
    diagnostics section and its helpers (`_wifi_capture_key_knowledge`, `apc_key_paths`), the wifi-only redaction
    helpers (`_redact_wifi_value`, `_redact_wifi_key`, their regexes and allowlists), their tests, and the
    USER_GUIDE line. Do it as a hand-made removal, not a `git revert` of the merge, so the plan commits and the
    version history stay.
D2. Keep anything 2.12.2 changed that other code now relies on. In particular: if the diagnostics change that
    passes a shared redaction context to `redact_runtime_init_payload` is used only by the capture, remove it;
    if it is general (e.g. the `context=` parameter is harmless and tested on its own), keep it and say why in
    the Review log. The `fetched_at_timestamp` twin goes with the section.
D3. After removal, the diagnostics output must equal 2.12.1's output shape: same top-level keys
    (`entry_data`, `entry_options`, `runtime_snapshot`, `runtime_init_payload`). `_RUNTIME_FWAPC_OPS` and
    `_PAIRING_FWAPC_OPS` stay unchanged (they never changed).
D4. Version 2.12.3 in `manifest.json` and `pyproject.toml`. Release notes in the GitHub release body.

## Allowed visible changes

- Diagnostics downloads lose the `wifi_capture` section and are fast again.
- Nothing else.

## Verification

V1. Baseline on `11aef03` first, then head: ruff check, ruff format --check, mypy (`/tmp/claude-1000/fw-venv-314`),
    pytest on `/tmp/claude-1000/fw-venv` (HA 2026.2) and `/tmp/claude-1000/fw-venv-314` (HA 2026.10.4). Expected
    counts return to about the 2.12.1 numbers (855 and 1015 + 1 skipped), give or take tests D2 keeps.
V2. `git diff 5b38dc6..HEAD -- custom_components tests docs` shows only the version bump and anything D2 keeps.
    Grep the code for `wifi_capture`, `apLiveStats`, `stationStatus`, `ssidStatus`, `apGroupStatus`,
    `live_stats`: no hits outside `plans/`.
V3. Live after install: a diagnostics download has no `wifi_capture` key; entity count unchanged.

## Tasks in order

- T1 removal (D1–D3) with test updates.
- T2 version (D4), Review log.

## Checkpoints

- CP1 after T2: pre-review Sonnet (medium), review Claude Opus (Codex out of credits).

## Gotchas

- Don't remove anything the 2.12.1 code path needs; compare with `5b38dc6`.
- Work only in `/tmp/fw-2123`; never edit the shared checkout.

## Review log

- 2026-12-24: plan written.
- 2026-12-24: implementer T1 done (commit `4535c4f`): restored the 2.12.1
  revisions of `api/client.py`, `diagnostics.py`,
  `helpers/init_payload_redaction.py`, the three test files and
  `docs/USER_GUIDE.md` via `git checkout 5b38dc6 -- <files>` (test files were
  pure additions, 0 deletions). The shared redaction `context=` parameter was
  used only by the capture, so it went with it (D2); `_RUNTIME_FWAPC_OPS` and
  `_PAIRING_FWAPC_OPS` untouched. V1 on T1: ruff, format, mypy clean; pytest
  855 passed (HA 2026.2) and 1015 passed + 1 skipped (HA 2026.10.4), exactly
  the 2.12.1 numbers.
- 2026-12-24: implementer T2 (version 2.12.3) done, STOP at CP1.

## Done (2026-12-24)

- CP1 approved (pre-review clean, review approved). PR #28 merged; release 2.12.3 tagged on the merge commit, zip same size as 2.12.1.
- V3: 2.12.3 installed on the live instance. The installed component contains no capture code, so diagnostics have no `wifi_capture` key. Entity count 205, unchanged; no unavailable entities, and the unknown entities are the same as before install.
- #26 closed. Next: switch telemetry #22.
