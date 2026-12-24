"""Tests for Firewalla Local diagnostics."""

from __future__ import annotations

import dataclasses
import json
import types
import typing
from types import SimpleNamespace
from typing import Any, Final, cast
from unittest.mock import AsyncMock

from homeassistant.core import HomeAssistant

from custom_components.firewalla_local.const import (
    CONF_AID,
    CONF_DEVICE_TRACKER_AWAY_WINDOW,
    CONF_DEVICE_TRACKERS,
    CONF_EID,
    CONF_GID,
    CONF_HOST,
    CONF_LICENSE,
    CONF_LLM_TOOL_MODE,
    CONF_SELECTED_RULE_IDS,
    CONF_SELECTED_RULE_TEMPLATES,
    CONF_SYMMETRIC_KEY,
    CONF_WATCHED_DEVICES,
    CONF_WATCHED_USERS,
    DOMAIN,
)
from custom_components.firewalla_local.coordinator import FirewallaConfigEntry
from custom_components.firewalla_local.diagnostics import (
    async_get_config_entry_diagnostics,
)
from custom_components.firewalla_local.helpers.snapshot_redaction import (
    redact_runtime_snapshot,
)
from custom_components.firewalla_local.models import (
    FirewallaAlarm,
    FirewallaApplianceIdentityInput,
    FirewallaApplianceRuntimeInput,
    FirewallaGroupRuntime,
    FirewallaHostRuntime,
    FirewallaPolicyRule,
    FirewallaRuntimeSnapshot,
    FirewallaSpeedTestRecord,
    FirewallaUserRuntime,
)


def _snapshot() -> FirewallaRuntimeSnapshot:
    """Return a representative runtime snapshot for diagnostics tests."""
    return FirewallaRuntimeSnapshot(
        appliance_identity=FirewallaApplianceIdentityInput(
            host="192.168.200.1",
            group_name="Firewalla",
            device_name=None,
            model="gold",
            serial_number="serial-123",
            software_version="1.0.0",
        ),
        appliance_runtime=FirewallaApplianceRuntimeInput(),
        policy_rules=(
            FirewallaPolicyRule(
                rule_id="744",
                action="block",
                target="social",
                target_type="category",
                direction="bidirection",
                enabled=True,
                purpose=None,
                scope=(),
                tag_refs=("tag:17",),
                target_name="social",
            ),
        ),
        exception_rule_count=1,
    )


async def test_get_config_entry_diagnostics_redacts_entry_data(
    hass: HomeAssistant,
) -> None:
    """Test diagnostics redact sensitive config entry values."""
    entry = cast(
        FirewallaConfigEntry,
        SimpleNamespace(
            domain=DOMAIN,
            title="Firewalla",
            data={
                CONF_LICENSE: "license-123",
                CONF_HOST: "192.168.200.1",
                CONF_GID: "gid-123",
                CONF_EID: "eid-123",
                CONF_AID: "aid-123",
                CONF_SYMMETRIC_KEY: "symmetric-key",
            },
            options={
                CONF_SELECTED_RULE_IDS: ["744"],
                CONF_SELECTED_RULE_TEMPLATES: [
                    {
                        "source_rule_id": "744",
                        "name": "block social",
                        "action": "block",
                        "target": "social",
                        "target_type": "category",
                        "scope": [],
                        "tag_refs": ["tag:17"],
                        "dnsmasq_only": None,
                        "use_bf": False,
                    }
                ],
            },
            runtime_data=SimpleNamespace(
                coordinator=SimpleNamespace(
                    data=_snapshot(),
                    last_init_payload={
                        "networkProfiles": {
                            "net-1": {"name": "Universe", "intf": "eth0"}
                        },
                        "hosts": [],
                    },
                )
            ),
        ),
    )

    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    entry_data = cast(dict[str, str], diagnostics["entry_data"])

    assert entry_data == {
        CONF_LICENSE: "**REDACTED**",
        CONF_HOST: "**REDACTED**",
        CONF_GID: "**REDACTED**",
        CONF_EID: "**REDACTED**",
        CONF_AID: "**REDACTED**",
        CONF_SYMMETRIC_KEY: "**REDACTED**",
    }
    assert diagnostics["entry_options"] == {
        CONF_SELECTED_RULE_IDS: ["744"],
        CONF_SELECTED_RULE_TEMPLATES: [
            {
                "source_rule_id": "744",
                "name": "block social",
                "action": "block",
                "target": "social",
                "target_type": "category",
                "scope": [],
                "tag_refs": ["tag:17"],
                "dnsmasq_only": None,
                "use_bf": False,
            }
        ],
    }
    assert diagnostics["runtime_snapshot"] is not None
    assert diagnostics["runtime_init_payload"] == {
        "networkProfiles": {"net-1": {"name": "Universe", "intf": "eth0"}},
        "hosts": [],
    }


async def test_get_config_entry_diagnostics_redacts_selected_hosts(
    hass: HomeAssistant,
) -> None:
    """Test the option lists that name devices and people are redacted.

    The options are not credentials, but `device_trackers`, `watched_devices` and
    `watched_users` are lists of MAC addresses and user ids — the household's
    devices and people by another name. The non-identifying options are kept, so a
    report still shows how it was configured.
    """
    entry = cast(
        FirewallaConfigEntry,
        SimpleNamespace(
            domain=DOMAIN,
            title="Firewalla",
            data={CONF_LICENSE: "license-123"},
            options={
                CONF_DEVICE_TRACKERS: ["AA:BB:CC:DD:EE:FF"],
                CONF_WATCHED_DEVICES: ["Kaden Phone"],
                CONF_WATCHED_USERS: ["u-1"],
                CONF_DEVICE_TRACKER_AWAY_WINDOW: 15,
                CONF_LLM_TOOL_MODE: "off",
            },
            runtime_data=SimpleNamespace(
                coordinator=SimpleNamespace(data=None, last_init_payload=None)
            ),
        ),
    )

    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    options = cast(dict[str, Any], diagnostics["entry_options"])

    assert options[CONF_DEVICE_TRACKERS] == "**REDACTED**"
    assert options[CONF_WATCHED_DEVICES] == "**REDACTED**"
    assert options[CONF_WATCHED_USERS] == "**REDACTED**"
    # Configuration that names nothing is still readable.
    assert options[CONF_DEVICE_TRACKER_AWAY_WINDOW] == 15
    assert options[CONF_LLM_TOOL_MODE] == "off"

    serialized = json.dumps(diagnostics, default=str)
    assert "AA:BB:CC:DD:EE:FF" not in serialized
    assert "Kaden Phone" not in serialized


async def test_get_config_entry_diagnostics_handles_missing_snapshot(
    hass: HomeAssistant,
) -> None:
    """Test diagnostics return a null runtime snapshot when unavailable."""
    entry = cast(
        FirewallaConfigEntry,
        SimpleNamespace(
            domain=DOMAIN,
            title="Firewalla",
            data={CONF_LICENSE: "license-123"},
            options={},
            runtime_data=SimpleNamespace(
                coordinator=SimpleNamespace(data=None, last_init_payload=None)
            ),
        ),
    )

    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    entry_data = cast(dict[str, str], diagnostics["entry_data"])

    assert entry_data[CONF_LICENSE] == "**REDACTED**"
    assert diagnostics["entry_options"] == {}
    assert diagnostics["runtime_snapshot"] is None
    assert diagnostics["runtime_init_payload"] is None


# Every value below is something a user must not publish by pasting a report.
_SENSITIVE_VALUES = (
    "Kaden Phone",
    "KADEN",
    "kid.example.com",
    "kaden-phone",
    "kaden.example.com",
    "AA:BB:CC:DD:EE:FF",
    "192.168.200.25",
    "serial-abc123",
    "abc.ddns.net",
    "203.0.113.7",
    "Example ISP",
    "speed.example.net",
    "vimeo.com",
    # An alarm's message is prose, so only the key-name pass can catch it.
    "Kaden-PhoneMarker watched",
    # A public address reported as a mapping is redacted by key, not by pattern;
    # an IPv6 one only the pattern can reach.
    "2001:db8::1",
)


def _sensitive_snapshot() -> FirewallaRuntimeSnapshot:
    """Return a snapshot carrying every identifying field the model exposes."""
    return FirewallaRuntimeSnapshot(
        appliance_identity=FirewallaApplianceIdentityInput(
            host="192.168.200.1",
            group_name="Home",
            device_name="Living Room Gold",
            model="gold",
            serial_number="serial-abc123",
            software_version="1.0.0",
        ),
        appliance_runtime=FirewallaApplianceRuntimeInput(
            ddns="abc.ddns.net",
            timezone_name="America/New_York",
            public_ip="203.0.113.7",
            public_ips={"wan": "203.0.113.7", "wan6": "2001:db8::1"},
        ),
        policy_rules=(
            FirewallaPolicyRule(
                rule_id="744",
                action="block",
                target="vimeo.com",
                target_type="dns",
                direction="bidirection",
                enabled=True,
                purpose=None,
                scope=("AA:BB:CC:DD:EE:FF",),
                tag_refs=("tag:17",),
                target_name="Vimeo",
                raw_update_payload={
                    "target": "vimeo.com",
                    "p.device.mac": "AA:BB:CC:DD:EE:FF",
                    "disturbLevel": 2,
                },
            ),
        ),
        exception_rule_count=1,
        hosts=(
            FirewallaHostRuntime(
                mac="AA:BB:CC:DD:EE:FF",
                host_name="Kaden Phone",
                ip_address="192.168.200.25",
                group_name="KADEN",
                network_name="VLAN10 CORE",
                connection_type="phone",
                last_active=1774285600.0,
                download_bytes=1,
                upload_bytes=2,
                stale=False,
                dns_hostname="kaden-phone",
                dns_fqdn="kaden.example.com",
                dhcp_name="kid.example.com",
            ),
        ),
        groups=(
            FirewallaGroupRuntime(
                group_id="17",
                name="KADEN",
                kind=cast(Any, "group"),
            ),
        ),
        users=(
            FirewallaUserRuntime(
                user_id="u-1",
                name="Kaden",
                affiliated_group_id="17",
                affiliated_group_name="KADEN",
                total_minutes_today=60,
                unique_minutes_today=30,
            ),
        ),
        speed_tests=(
            FirewallaSpeedTestRecord(
                tested_at_timestamp=1774285600.0,
                download_mbps=900.0,
                upload_mbps=800.0,
                latency_ms=5.0,
                jitter_ms=1.0,
                packet_loss_percent=0.0,
                download_megabytes=100.0,
                upload_megabytes=50.0,
                isp="Example ISP",
                public_ip="203.0.113.7",
                server_country="US",
                server_host="speed.example.net",
                server_id="srv-1",
                server_location="New York",
                server_sponsor="Example Sponsor",
                manual=False,
                success=True,
                vendor="ookla",
            ),
        ),
        # An alarm names its host in `message` as well as in `device_name`, and the
        # message is prose, so a key-name pass is the only thing that catches it.
        alarms=(
            FirewallaAlarm(
                alarm_id="1728",
                alarm_type="ALARM_INTEL",
                device_name="Kaden Phone",
                message="Kaden-PhoneMarker watched vimeo.com",
                state="active",
                is_archived=False,
                fired_at=1774285600.0,
                remote_category=None,
                remote_host="vimeo.com",
                remote_ip="203.0.113.7",
                remote_app=None,
                remote_region=None,
                remote_latitude=None,
                remote_longitude=None,
                interface_name="bond0.60",
                protocol="tcp",
                severity="minor",
            ),
        ),
    )


async def test_get_config_entry_diagnostics_leaks_no_identifying_value(
    hass: HomeAssistant,
) -> None:
    """Test no personal value survives anywhere in the diagnostics payload.

    Diagnostics get pasted into public issues, so this asserts over the whole
    serialized payload rather than field by field: a new model field that carries
    a name or an address fails here instead of in an issue thread.
    """
    entry = cast(
        FirewallaConfigEntry,
        SimpleNamespace(
            domain=DOMAIN,
            title="Firewalla",
            data={CONF_LICENSE: "license-123"},
            options={},
            runtime_data=SimpleNamespace(
                coordinator=SimpleNamespace(
                    data=_sensitive_snapshot(),
                    last_init_payload={"hosts": []},
                )
            ),
        ),
    )

    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    serialized = json.dumps(diagnostics, default=str)

    leaked = [value for value in _SENSITIVE_VALUES if value in serialized]
    assert leaked == [], f"identifying values published in diagnostics: {leaked}"

    # The payload is redacted, not gutted: the counts and the box's own object
    # ids are what make a report diagnosable.
    snapshot = cast(dict[str, Any], diagnostics["runtime_snapshot"])
    assert snapshot["exception_rule_count"] == 1
    assert snapshot["policy_rules"][0]["rule_id"] == "744"
    assert snapshot["appliance_runtime"]["timezone_name"] == "America/New_York"
    assert snapshot["hosts"][0]["last_active"] == 1774285600.0
    assert snapshot["speed_tests"][0]["download_mbps"] == 900.0
    assert snapshot["users"][0]["total_minutes_today"] == 60

    # Raw protocol records are omitted rather than redacted: they duplicate the
    # normalized fields beside them and are large. The marker keeps the fact that
    # something was withheld, so a reader is not misled into thinking it is empty.
    assert snapshot["policy_rules"][0]["raw_update_payload"] == (
        "**OMITTED** (3 raw protocol keys)"
    )


# Fields that are published verbatim on purpose: they classify a device or the
# appliance rather than name one, so they carry no household data. Anything not
# listed here must be redacted, which is what makes a newly added field fail this
# test until someone decides which it is.
#
# Two families live here. **Classification and configuration** values — `action`,
# `ltype`, `target_type`, `purpose`, `block_type`, `app`, `region`,
# `server_country`, `mount` — say what kind of thing a record is or how the box is
# set up. **Opaque box ids** — `rule_id`, `alarm_id`, `exception_id`, `group_id`,
# `user_id`, `affiliated_group_id`, `network_id`, `remote_network_id`,
# `network_uuid`, `wan_uuid`, `profile_id`, `app_id` — are assigned by the box and
# name nothing a reader could resolve to a household. They stay for the same
# reason `rule_id` does: they are what joins a report to the rule, alarm or
# network it is about, and a report without them cannot be triaged.
_SNAPSHOT_FIELDS_PUBLISHED_VERBATIM: Final = frozenset(
    {
        "action",
        "affiliated_group_id",
        "alarm_id",
        "alarm_type",
        "app",
        "app_id",
        "block_type",
        "blocked_by_rule_id",
        "category",
        "cloud_connected",
        "connection_type",
        "destination_kind",
        "direction",
        "dist_codename",
        "enabled",
        "exception_id",
        "firmware_release_type",
        "group_id",
        "host_device_type",
        "interface_name",
        "is_archived",
        "kind",
        "ltype",
        "membership_kind",
        "model",
        "mount",
        "network_id",
        "network_uuid",
        "profile_id",
        "protocol",
        "purpose",
        "region",
        "remote_app",
        "remote_category",
        "remote_network_id",
        "remote_region",
        "rule_id",
        "server_country",
        "severity",
        "software_version",
        "state",
        "target_type",
        "timezone_name",
        "user_id",
        "vendor",
        "wan_uuid",
    }
)

# Fields safe because a scalar pattern catches what they actually hold: an
# address or a MAC. Listed separately from the published-verbatim set because the
# two claims are different — these are redacted, just not by key name — and
# merging them would let a value that is genuinely published hide among fields
# that only *look* like they should be.
_SNAPSHOT_FIELDS_REDACTED_BY_PATTERN: Final = frozenset(
    {
        "destination_ip",
        "destination_mac",
    }
)


def _is_string_annotation(annotation: object) -> bool:
    """Return whether a resolved annotation is `str` or `str | None`.

    Both union spellings are accepted because they are not the same object across
    the Python versions the declared Home Assistant floor runs on: `str | None` is
    a `types.UnionType`, which `typing.get_origin` reports as `typing.Union` on
    Python 3.14 but not on 3.13. Checking only `typing.Union` made the walk find
    no optional string fields there, so this guard silently covered less on the
    oldest supported version than on the newest.
    """
    if annotation is str:
        return True
    if typing.get_origin(annotation) not in (typing.Union, types.UnionType):
        return False
    return str in (typing.get_args(annotation) or ())


def test_a_rule_hit_publishes_no_destination_or_device_identity() -> None:
    """A rule hit's destination and device are redacted, its context is not.

    `last_hit` carries the flow the rule last matched, so `destination` repeats
    the domain the rule names and `device_id` can be a `wg_peer:`/`awg_peer:` id
    that no scalar pattern matches. Both are household data: together they say
    which device went where. The fields that make the hit diagnosable — rule id,
    kind, protocol, byte counts, the match time — stay.
    """
    snapshot = {
        "policy_rules": [
            {
                "rule_id": "744",
                "target": "tracker.example.com",
                "last_hit": {
                    "timestamp": 1774287984.0,
                    "device_id": "wg_peer:6HTEM5aG2+LyG0NSPB1UzQ==",
                    "device_ip": "192.168.1.50",
                    "destination": "tracker.example.com",
                    "destination_kind": "domain",
                    "destination_ip": "203.0.113.9",
                    "destination_mac": "AA:BB:CC:DD:EE:FF",
                    "download_bytes": 1024,
                    "protocol": "tcp",
                },
            }
        ]
    }

    hit = redact_runtime_snapshot(snapshot)["policy_rules"][0]["last_hit"]

    assert hit["device_id"] == "**REDACTED**"
    assert hit["destination"] == "**REDACTED**"
    assert hit["device_ip"] == "**REDACTED**"
    assert hit["destination_ip"] == "**REDACTED**"
    assert hit["destination_mac"] == "**REDACTED**"
    # The context that makes the hit diagnosable survives.
    assert hit["timestamp"] == 1774287984.0
    assert hit["destination_kind"] == "domain"
    assert hit["download_bytes"] == 1024
    assert hit["protocol"] == "tcp"


def test_every_string_field_is_redacted_by_a_key_or_a_pattern() -> None:
    """Every reachable string field must be caught by one of the two mechanisms.

    The redaction has two: a key name in the identifying sets, and the scalar
    patterns that catch addresses, MACs, emails and internal domains. A field
    covered by neither is published verbatim without anyone deciding that, which
    is how a rule hit's `destination` and `device_id` reached a report.

    Behavioural rather than name-based on purpose: it feeds canaries through the
    real redactor, so it fails for a field that looks safe and is not, and it
    keeps working when a field is renamed.

    Both canaries are values the scalar patterns demonstrably ignore — a public
    domain (only the internal-suffix pattern exists) and a peer id. If they both
    survive, neither mechanism covers the field, and it has to be declared either
    published-on-purpose or pattern-redacted.
    """
    canaries = ("canary.example.com", "wg_peer:AAAAAAAAAAAAAAAAAAAAAA==")

    unguarded: list[str] = []
    for field_name, owner in _reachable_string_fields(FirewallaRuntimeSnapshot).items():
        if field_name in _SNAPSHOT_FIELDS_PUBLISHED_VERBATIM:
            continue
        if field_name in _SNAPSHOT_FIELDS_REDACTED_BY_PATTERN:
            continue
        if all(
            redact_runtime_snapshot({field_name: canary})[field_name] == canary
            for canary in canaries
        ):
            unguarded.append(f"{field_name} ({owner.__name__})")

    assert unguarded == [], (
        "these string fields reach a diagnostics report with neither a key set "
        f"nor a scalar pattern catching them: {sorted(unguarded)}"
    )


def test_the_pattern_redacted_field_list_is_not_stale() -> None:
    """Every declared pattern-redacted field still exists in the snapshot."""
    known = _reachable_string_fields(FirewallaRuntimeSnapshot)

    stale = sorted(set(_SNAPSHOT_FIELDS_REDACTED_BY_PATTERN) - set(known))
    assert stale == [], f"declared pattern-redacted but no longer reachable: {stale}"


def _reachable_string_fields(root: type) -> dict[str, type]:
    """Return every reachable string-typed field, keyed by field name."""
    found: dict[str, type] = {}
    pending, seen = [root], set()
    while pending:
        cls = pending.pop()
        if cls in seen or not dataclasses.is_dataclass(cls):
            continue
        seen.add(cls)
        try:
            hints = typing.get_type_hints(cls)
        except Exception:
            hints = {}
        for field_info in dataclasses.fields(cls):
            annotation = hints.get(field_info.name, field_info.type)
            if _is_string_annotation(annotation):
                found[field_info.name] = cls
            # Follow containers and nested dataclasses either way, since a string
            # field can live inside a tuple of records.
            for argument in typing.get_args(annotation) or (annotation,):
                for inner in typing.get_args(argument) or (argument,):
                    if dataclasses.is_dataclass(inner):
                        pending.append(inner)
    return found


def test_the_verbatim_field_list_is_not_stale() -> None:
    """Every declared-verbatim field still exists, so the list cannot rot silently.

    Checked against every reachable field rather than only the string ones: the
    list also exempts non-string fields, which are skipped by the redaction guard
    but must not linger after a rename.
    """
    known: set[str] = set()
    pending, seen = [FirewallaRuntimeSnapshot], set()
    while pending:
        cls = pending.pop()
        if cls in seen or not dataclasses.is_dataclass(cls):
            continue
        seen.add(cls)
        for field_info in dataclasses.fields(cls):
            known.add(field_info.name)
            try:
                annotation = typing.get_type_hints(cls).get(
                    field_info.name, field_info.type
                )
            except Exception:
                continue
            for argument in typing.get_args(annotation) or (annotation,):
                for inner in typing.get_args(argument) or (argument,):
                    if dataclasses.is_dataclass(inner):
                        pending.append(inner)

    renamed = sorted(_SNAPSHOT_FIELDS_PUBLISHED_VERBATIM - known)
    assert renamed == [], f"declared verbatim but no longer in the snapshot: {renamed}"


def _wifi_coordinator(
    *,
    capture_result: Any = None,
    capture_error: BaseException | None = None,
    ap_asset_ids: tuple[str, ...] = ("ap-uid-1",),
    switch_asset_ids: tuple[str, ...] = ("sw-uid-1",),
    group_ids: tuple[str, ...] = (),
) -> SimpleNamespace:
    """Return a coordinator namespace with a faked client and manager."""
    if capture_error is not None:
        client = SimpleNamespace(
            async_get_wifi_capture_payload=AsyncMock(side_effect=capture_error)
        )
    else:
        client = SimpleNamespace(
            async_get_wifi_capture_payload=AsyncMock(
                return_value=(capture_result, "fwapcOps-only", None)
            )
        )
    access_points = tuple(
        SimpleNamespace(asset_id=asset_id)
        for asset_id in (*ap_asset_ids, *switch_asset_ids)
    )
    real_aps = frozenset(ap_asset_ids)
    wireless_manager = SimpleNamespace(
        get_access_points=lambda: access_points,
        is_access_point=lambda asset_id: asset_id in real_aps,
    )
    groups = {group_id: {"name": "Group"} for group_id in group_ids}
    assets = {asset_id: {"model": "fwap-D"} for asset_id in ap_asset_ids}
    return SimpleNamespace(
        data=None,
        last_init_payload={
            "networkConfig": {"apc": {"assets": assets, "groups": groups}}
        },
        client=client,
        wireless_manager=wireless_manager,
    )


def _wifi_entry(coordinator: SimpleNamespace) -> SimpleNamespace:
    """Return a config-entry namespace around a faked coordinator."""
    return cast(
        FirewallaConfigEntry,
        SimpleNamespace(
            domain=DOMAIN,
            title="Firewalla",
            data={CONF_LICENSE: "license-123"},
            options={},
            runtime_data=SimpleNamespace(coordinator=coordinator),
        ),
    )


async def test_diagnostics_wifi_capture_success_probes_only_real_aps(
    hass: HomeAssistant,
) -> None:
    """Test the capture fetches per-AP live_stats and skips the group op."""
    coordinator = _wifi_coordinator(
        capture_result={
            "apLiveStats": {"ap-uid-1": {"sta": ["02:00:00:00:00:01"]}},
            "ssidStatus": {"ssids": []},
            "stationStatus": {"stations": []},
            "apGroupStatus": {},
        }
    )
    diagnostics = await async_get_config_entry_diagnostics(
        hass, _wifi_entry(coordinator)
    )

    client = coordinator.client
    assert client.async_get_wifi_capture_payload.await_count == 1
    call_kwargs = client.async_get_wifi_capture_payload.await_args.kwargs
    # The switch asset never gets a live_stats op (2.6.1 lesson).
    assert call_kwargs == {"ap_uids": ("ap-uid-1",), "group_ids": ()}

    section = cast(dict[str, Any], diagnostics["wifi_capture"])
    assert section["request"] == "fwapcOps-only"
    assert "first_error" not in section
    assert section["fetched_at"] is not None
    assert section["fetched_at_timestamp"] is not None
    # No group ids on this box, so no group op went out (D2).
    assert section["apGroupStatus"] == {"skipped": "no group ids"}
    # The known AP uid survives the D8 key rule; its station MAC is a token.
    assert section["apLiveStats"] == {"ap-uid-1": {"sta": ["**REDACTED_MAC_1**"]}}
    assert section["ssidStatus"] == {"ssids": []}
    # The rest of the dump is untouched by the capture.
    assert diagnostics["runtime_init_payload"] is not None


async def test_diagnostics_wifi_capture_timeout_leaves_error(
    hass: HomeAssistant,
) -> None:
    """Test a hanging FWAPC service cannot break the diagnostics download."""
    coordinator = _wifi_coordinator(capture_error=TimeoutError("timed out"))
    diagnostics = await async_get_config_entry_diagnostics(
        hass, _wifi_entry(coordinator)
    )

    assert diagnostics["wifi_capture"] == {"error": "TimeoutError"}
    assert diagnostics["runtime_init_payload"] is not None
    assert diagnostics["entry_data"][CONF_LICENSE] == "**REDACTED**"


async def test_diagnostics_wifi_capture_missing_keys_are_null(
    hass: HomeAssistant,
) -> None:
    """Test a thin box answer renders as per-key nulls, not a failure."""
    coordinator = _wifi_coordinator(
        capture_result={
            "apLiveStats": {},
            "ssidStatus": None,
            "stationStatus": None,
            "apGroupStatus": {},
        }
    )
    diagnostics = await async_get_config_entry_diagnostics(
        hass, _wifi_entry(coordinator)
    )

    section = cast(dict[str, Any], diagnostics["wifi_capture"])
    assert section["request"] == "fwapcOps-only"
    assert section["apLiveStats"] == {}
    assert section["ssidStatus"] is None
    assert section["stationStatus"] is None
    assert section["apGroupStatus"] == {"skipped": "no group ids"}


async def test_diagnostics_wifi_capture_with_group_ids_keeps_group_map(
    hass: HomeAssistant,
) -> None:
    """Test group ids from apc.groups each get a group status op (D2)."""
    coordinator = _wifi_coordinator(
        capture_result={
            "apLiveStats": {},
            "ssidStatus": None,
            "stationStatus": None,
            "apGroupStatus": {"g1": {"band": "5g", "aps": ["ap-uid-1"]}},
        },
        group_ids=("g1",),
    )
    diagnostics = await async_get_config_entry_diagnostics(
        hass, _wifi_entry(coordinator)
    )

    call_kwargs = coordinator.client.async_get_wifi_capture_payload.await_args.kwargs
    assert call_kwargs["group_ids"] == ("g1",)
    section = cast(dict[str, Any], diagnostics["wifi_capture"])
    # Keys survive the D8 rule (field-like, plus asset uids); the enum value
    # survives, but the opaque uid value is still redacted.
    assert section["apGroupStatus"] == {"g1": {"band": "5g", "aps": ["**REDACTED**"]}}


async def test_diagnostics_wifi_capture_lists_apc_key_paths_and_form(
    hass: HomeAssistant,
) -> None:
    """Test the section carries key paths and the client's request form."""
    coordinator = _wifi_coordinator(
        capture_result={
            "apLiveStats": {},
            "ssidStatus": None,
            "stationStatus": None,
            "apGroupStatus": {},
        }
    )
    coordinator.last_init_payload["networkConfig"]["apc"] = {
        "assets": {
            "02:00:00:00:00:01": {"sysConfig": {"name": "Lab AP"}},
        },
        "groups": {},
    }
    coordinator.client.async_get_wifi_capture_payload = AsyncMock(
        return_value=(
            {
                "apLiveStats": {},
                "ssidStatus": None,
                "stationStatus": None,
                "apGroupStatus": {},
            },
            "init-fallback",
            "TimeoutError",
        )
    )
    diagnostics = await async_get_config_entry_diagnostics(
        hass, _wifi_entry(coordinator)
    )

    section = cast(dict[str, Any], diagnostics["wifi_capture"])
    # The client's form flows through untouched, so V3 can tell them apart.
    assert section["request"] == "init-fallback"
    # The first error rides along as a plain class name, never redacted.
    assert section["first_error"] == "TimeoutError"
    key_paths = cast(list[str], section["apc_key_paths"])
    assert key_paths == sorted(key_paths)
    serialized = json.dumps(section["apc_key_paths"])
    # Names only, MAC segments tokenized: no household value survives.
    assert "Lab AP" not in serialized
    assert "02:00:00:00:00:01" not in serialized
    assert "assets.**REDACTED_MAC_1**.sysConfig" in key_paths


async def test_diagnostics_wifi_capture_shares_tokens_with_init_payload(
    hass: HomeAssistant,
) -> None:
    """Test the capture and the init payload are redacted with one registry.

    The capture holds MAC A while the init hosts list MAC B then MAC A. With
    one shared registry the capture token equals the init's second token and
    differs from its first; with two registries both firsts would be MAC_1 and
    this fails. A test that breaks if diagnostics stops passing its context to
    redact_runtime_init_payload.
    """
    coordinator = _wifi_coordinator(
        capture_result={
            "apLiveStats": {},
            "ssidStatus": None,
            "stationStatus": {"stations": [{"mac": "02:00:00:00:00:0a"}]},
            "apGroupStatus": {},
        }
    )
    coordinator.last_init_payload["hosts"] = [
        {"mac": "02:00:00:00:00:0b"},
        {"mac": "02:00:00:00:00:0a"},
    ]
    diagnostics = await async_get_config_entry_diagnostics(
        hass, _wifi_entry(coordinator)
    )

    section = cast(dict[str, Any], diagnostics["wifi_capture"])
    capture_token = section["stationStatus"]["stations"][0]["mac"]
    init_payload = cast(dict[str, Any], diagnostics["runtime_init_payload"])
    assert capture_token == init_payload["hosts"][1]["mac"]
    assert capture_token != init_payload["hosts"][0]["mac"]


async def test_diagnostics_wifi_capture_tokenizes_ap_and_group_names(
    hass: HomeAssistant,
) -> None:
    """Test one-word AP and group names from the payload become KEY tokens."""
    coordinator = _wifi_coordinator(
        capture_result={
            "apLiveStats": {},
            "ssidStatus": None,
            "stationStatus": {
                "Upstairs": {"band": "5g"},
                "upstairs": {"band": "6g"},
                "Family": {"state": "active"},
            },
            "apGroupStatus": {},
        }
    )
    coordinator.last_init_payload["networkConfig"]["apc"] = {
        "assets": {"ap-uid-1": {"sysConfig": {"name": "Upstairs"}}},
        "groups": {"g1": {"name": "Family"}},
        "profile": {},
    }
    diagnostics = await async_get_config_entry_diagnostics(
        hass, _wifi_entry(coordinator)
    )

    section = cast(dict[str, Any], diagnostics["wifi_capture"])
    serialized = json.dumps(section["stationStatus"])
    assert "Upstairs" not in serialized
    assert "Family" not in serialized
    stations = cast(dict[str, Any], section["stationStatus"])
    key_tokens = sorted(key for key in stations if key.startswith("**REDACTED_KEY_"))
    # AP name in two casings plus the group name: three distinct tokens.
    assert len(key_tokens) == 3
