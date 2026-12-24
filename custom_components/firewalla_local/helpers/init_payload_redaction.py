"""Best-effort redaction for the raw Firewalla runtime init payload.

The raw init payload is a large, unnormalized blob that contains far more
sensitive data than the normalized runtime snapshot. The generic
``async_redact_data`` helper only redacts exact config-entry keys, which do not
match the raw payload's field names. This module walks the raw payload and
redacts known sensitive keys plus common sensitive value patterns (JWTs, MAC
addresses, IPv4 addresses, and the embedded license/JWT material).

This is a best-effort pass: the payload shape is not a published contract, so
new fields may appear that are not covered here. Treat the output as
"reduced sensitivity", not a guarantee of full sanitization.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from functools import partial
from typing import Any, Final

_REDACTED: Final = "**REDACTED**"

# Keys whose values are always sensitive regardless of location.
_SENSITIVE_KEYS: Final = frozenset(
    {
        "jwt",
        "ddnstoken",
        "btmac",
        "cpuid",
        "publicip",
        "publicips",
        "ddns",
        "firstbinding",
        "sshts",
        "localdomainsuffix",
        "license",
        "serial",
        "serialnumber",
        "mac",
        "mac_address",
        "apmac",
        "stamac",
        "bssid",
        "gatewaymac",
        "publickey",
        "privatekey",
        "psk",
        "key",
        "secret",
        "password",
        "token",
        "stamp",
        "email",
        "uuid",
        "eid",
        "gid",
        "aid",
        "devid",
        "ssid",
        "url",
    }
)

# Keys that are sensitive only when they appear under a host record.
_HOST_SENSITIVE_KEYS: Final = frozenset(
    {
        "ip",
        "ipv6",
        "name",
        "bname",
        "dhcpname",
        "bonjourname",
        "localdomain",
        "userlocaldomain",
        "macvendor",
        "recentactivity",
        "openports",
        "names",
        "detect",
    }
)

# Keys that are sensitive only when they appear under a WireGuard peer record.
_WG_PEER_SENSITIVE_KEYS: Final = frozenset(
    {
        "name",
        "allowedips",
        "publickey",
        "uid",
        "devid",
    }
)

# Keys that are sensitive only when they appear under a speed-test record.
_SPEEDTEST_SENSITIVE_KEYS: Final = frozenset(
    {
        "publicip",
        "host",
        "ip",
        "name",
    }
)

_ALARM_SENSITIVE_KEYS: Final = frozenset(
    {
        "device",
        "message",
        "p.device.name",
        "p.device.mac",
        "p.device.ip",
        "p.device.real.ip",
        "p.device.guid",
        "p.device.macvendor",
        "p.dest.domain",
        "p.dest.name",
        "p.dest.app",
        "p.dest.ip",
        "p.dest.latitude",
        "p.dest.longitude",
    }
)


@dataclass(frozen=True, slots=True)
class _AllowlistSpec:
    """Declarative allowlist schema for redacting switchTopology and switchInfo."""

    scalar_keys: frozenset[str] = frozenset()
    mac_keys: frozenset[str] = frozenset()
    nested_specs: dict[str, _AllowlistSpec] = field(default_factory=dict)
    list_specs: dict[str, _AllowlistSpec] = field(default_factory=dict)
    scalar_list_keys: frozenset[str] = frozenset()
    custom_handlers: dict[str, Callable[[Any, _RedactionContext], Any]] = field(
        default_factory=dict
    )


_TOPOLOGY_NODE_SPEC: Final = _AllowlistSpec(
    scalar_keys=frozenset(
        {
            "type",
            "connectiontype",
            "parent_port",
            "child_port",
            "band",
            "rssi",
        }
    ),
    mac_keys=frozenset({"mac"}),
)
_TOPOLOGY_NODE_SPEC.list_specs["children"] = _TOPOLOGY_NODE_SPEC

_SWITCH_TOPOLOGY_INFO_SPEC: Final = _AllowlistSpec(
    list_specs={"tree": _TOPOLOGY_NODE_SPEC},
)
_SWITCH_TOPOLOGY_SPEC: Final = _AllowlistSpec(
    nested_specs={"info": _SWITCH_TOPOLOGY_INFO_SPEC},
    scalar_list_keys=frozenset({"errors"}),
)

_SWITCH_FIRMWARE_PARTITION_SPEC: Final = _AllowlistSpec(
    scalar_keys=frozenset(
        {
            "version",
            "firmwareversion",
            "fwversion",
            "size",
            "imagesize",
            "created",
            "createdat",
            "createdtime",
            "createtime",
            "buildtime",
            "timestamp",
            "ts",
            "active",
            "partition",
            "slot",
        }
    ),
)


# Keys whose short, charset-bound values name no household data (D4). Anything
# else -- ssid, name, hostname, ip, sn, serial, keys, hashes -- is redacted.
_WIFI_CAPTURE_ENUM_KEYS: Final = frozenset(
    {
        "band",
        "type",
        "mode",
        "state",
        "status",
        "role",
        "phymode",
        "standard",
        "security",
        "encryption",
        "width",
        "bandwidth",
        "channel",
        "radio",
        "intf",
        "connectiontype",
    }
)

# An enum value is at most 32 characters of letters, digits and radio-ish
# punctuation, without spaces. Anything longer or stranger is free text until
# proven otherwise.
_WIFI_CAPTURE_ALLOWED_VALUE_RE: Final = re.compile(r"[A-Za-z0-9._:/+-]{1,32}\Z")

# A dict key is kept only when it looks like a field name: no spaces or dashes.
_WIFI_CAPTURE_FIELD_NAME_RE: Final = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,40}\Z")
_UUID_RE: Final = re.compile(
    r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}"
    r"-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\Z"
)
# A MAC without separators, as some maps key by it.
_HEX12_MAC_RE: Final = re.compile(r"[0-9a-fA-F]{12}\Z")


def _mac_token_source(stripped: str) -> str | None:
    """Return the token source for a MAC-shaped string, else None.

    Colon and dash forms pass through (`token_for` normalizes them); a bare
    12-hex key is expanded to colon form so its token matches every other
    spelling of the same MAC in the dump.
    """
    if _MAC_RE.fullmatch(stripped) is not None:
        return stripped
    if _HEX12_MAC_RE.fullmatch(stripped) is not None:
        lower = stripped.lower()
        return ":".join(lower[index : index + 2] for index in range(0, 12, 2))
    return None


def _redact_wifi_key(
    key: Any,
    context: _RedactionContext,
    *,
    asset_uids: frozenset[str] = frozenset(),
    known_names: frozenset[str] = frozenset(),
) -> Any:
    """Redact one wifi-capture or key-path dict key (D8).

    Kept: field-name-like keys, uuids, and opaque uids already present as
    asset keys in the last init payload. MAC-shaped keys (any common form)
    become MAC tokens. A key equal to a known SSID or host name -- even a
    one-word SSID that looks like a field name -- becomes a stable per-dump
    KEY token, as does anything else.
    """
    if not isinstance(key, str) or not key.strip():
        return key
    stripped = key.strip()
    if (mac_source := _mac_token_source(stripped)) is not None:
        return context.token_for("MAC", mac_source)
    lowered = stripped.lower()
    if lowered in known_names:
        return context.token_for("KEY", stripped)
    if _UUID_RE.fullmatch(stripped) is not None:
        return key
    if lowered in asset_uids:
        return key
    if _WIFI_CAPTURE_FIELD_NAME_RE.fullmatch(stripped) is not None:
        return key
    return context.token_for("KEY", stripped)


def _redact_wifi_value(
    value: Any,
    key_lower: str,
    context: _RedactionContext,
    *,
    asset_uids: frozenset[str] = frozenset(),
    known_names: frozenset[str] = frozenset(),
) -> Any:
    """Redact one wifi-capture value with default deny (D4)."""
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        stripped = value.strip()
        if (mac_source := _mac_token_source(stripped)) is not None:
            return context.token_for("MAC", mac_source)
        if (
            _IPV4_RE.fullmatch(stripped) is not None
            or _IPV6_RE.fullmatch(stripped) is not None
        ):
            return _REDACTED
        if key_lower in _WIFI_CAPTURE_ENUM_KEYS and (
            _WIFI_CAPTURE_ALLOWED_VALUE_RE.fullmatch(value) is not None
        ):
            # Scrubbed, not kept blind: an allowed shape carrying a pattern
            # (for example a dotted local domain) still loses the pattern.
            return _redact_scalar(value, context)
        return _REDACTED
    if isinstance(value, Mapping):
        return {
            _redact_wifi_key(
                item_key, context, asset_uids=asset_uids, known_names=known_names
            ): _redact_wifi_value(
                item_value,
                item_key.lower() if isinstance(item_key, str) else "",
                context,
                asset_uids=asset_uids,
                known_names=known_names,
            )
            for item_key, item_value in value.items()
        }
    if isinstance(value, list):
        # Lists keep their length; each item is judged on its own shape.
        return [
            _redact_wifi_value(
                item, key_lower, context, asset_uids=asset_uids, known_names=known_names
            )
            for item in value
        ]
    return _REDACTED


def redact_wifi_capture(
    capture: Mapping[str, Any],
    *,
    context: _RedactionContext | None = None,
    asset_uids: frozenset[str] = frozenset(),
    known_names: frozenset[str] = frozenset(),
) -> dict[str, Any]:
    """Redact a diagnostics wifi capture with default deny (D4, D8).

    Shares the dump's context, so a station's token here equals its ``staInfo``
    token in the init payload and an AP's uid token equals its asset token.
    Asset uids and known SSID/host names come from the last init payload;
    anything identifying that is not listed there still lands on a KEY token.
    Unknown top-level keys keep their name but lose their value, so a future
    client key still shows up in a dump without leaking.
    """
    if context is None:
        context = _RedactionContext()
    return {
        _redact_wifi_key(
            key, context, asset_uids=asset_uids, known_names=known_names
        ): (
            _redact_wifi_value(
                value,
                key.lower() if isinstance(key, str) else "",
                context,
                asset_uids=asset_uids,
                known_names=known_names,
            )
            if isinstance(key, str)
            and key.lower()
            in ("aplivestats", "ssidstatus", "stationstatus", "apgroupstatus")
            else _REDACTED
        )
        for key, value in capture.items()
    }


def apc_key_paths(
    apc: object,
    *,
    context: _RedactionContext | None = None,
    asset_uids: frozenset[str] = frozenset(),
    known_names: frozenset[str] = frozenset(),
) -> list[str]:
    """List key paths (names only, depth <= 3) under ``networkConfig.apc``.

    A discovery aid for the diagnostics wifi capture: no value is ever
    included. Segments follow the same key rule as the capture itself, so an
    SSID-keyed map shows a KEY token rather than the household name. Anything
    that is not a mapping holds no paths.
    """
    if context is None:
        context = _RedactionContext()
    paths: set[str] = set()

    def _walk(node: object, prefix: tuple[str, ...]) -> None:
        if not isinstance(node, dict):
            return
        for key, value in node.items():
            if not isinstance(key, str) or not key:
                continue
            segment = _redact_wifi_key(
                key, context, asset_uids=asset_uids, known_names=known_names
            )
            path = (*prefix, str(segment))
            paths.add(".".join(path))
            if len(path) < 3 and isinstance(value, dict):
                _walk(value, path)

    _walk(apc, ())
    return sorted(paths)


def _redact_firmware_info(value: Any, context: _RedactionContext) -> Any:
    """Redact switchInfo.firmwareInfo partitions while keeping version/size/times."""
    if value is None:
        return None
    if isinstance(value, list):
        return [
            _redact_allowlisted_mapping(item, _SWITCH_FIRMWARE_PARTITION_SPEC, context)
            if isinstance(item, Mapping)
            else _REDACTED
            for item in value
        ]
    if not isinstance(value, Mapping):
        return _REDACTED

    redacted: dict[str, Any] = {}
    for key, item in value.items():
        redacted_key = _redact_key(key, context)
        key_lower = key.lower() if isinstance(key, str) else ""
        if isinstance(item, (Mapping, list)):
            redacted[redacted_key] = _redact_firmware_info(item, context)
        elif key_lower in _SWITCH_FIRMWARE_PARTITION_SPEC.scalar_keys:
            redacted[redacted_key] = _redact_scalar(item, context)
        else:
            redacted[redacted_key] = _REDACTED
    return redacted


_SWITCH_INFO_RECORD_SPEC: Final = _AllowlistSpec(
    scalar_keys=frozenset(
        {
            "ts",
            "sysuptime",
            "procuptime",
            "version",
            "model",
            "fwswitchlastupdated",
            "epoch",
            "lastconfigts",
            "lastconfigapplyts",
            "activebranch",
            "buildtime",
            "aclcount",
            "maxaclcount",
            "aclnecessarycount",
            "aclaccountingcount",
            "dhcpsnp",
            "systemled",
            "faultled",
            "snosbspversion",
            "healthy",
        }
    ),
    mac_keys=frozenset({"mac"}),
    nested_specs={
        "systemstatus": _AllowlistSpec(
            scalar_keys=frozenset(
                {
                    "firmwareversion",
                    "modelname",
                    "uptime",
                    "systemdatetime",
                    "budgetutil",
                    "powerdraw",
                    "hardwareversion",
                    "fanstatus",
                    "temperature",
                    "protocolversion",
                }
            ),
            mac_keys=frozenset({"macaddress"}),
            nested_specs={
                "cpuutil": _AllowlistSpec(
                    scalar_keys=frozenset(
                        {
                            "usr",
                            "nice",
                            "sys",
                            "iowait",
                            "irq",
                            "soft",
                            "steal",
                            "guest",
                            "idle",
                        }
                    )
                ),
                "memutil": _AllowlistSpec(
                    scalar_keys=frozenset(
                        {"total", "used", "free", "shared", "buffers"}
                    )
                ),
            },
        ),
    },
    list_specs={
        "mac_addresses": _AllowlistSpec(
            scalar_keys=frozenset({"vlanid", "portid"}),
            mac_keys=frozenset({"mac"}),
        ),
        "lldps": _AllowlistSpec(
            scalar_keys=frozenset({"port", "chassis_type", "remote_type"}),
            mac_keys=frozenset({"chassis_id"}),
            nested_specs={
                "capability_enabled": _AllowlistSpec(
                    scalar_keys=frozenset({"bridge", "wlan_access_point", "router"})
                )
            },
        ),
        "ports": _AllowlistSpec(
            scalar_keys=frozenset(
                {
                    "port",
                    "linkup",
                    "linkspeed",
                    "poestatus",
                    "txbytes",
                    "rxbytes",
                    "txdiscardframes",
                    "rxdiscardframes",
                    "txerrorframes",
                    "rxerrorframes",
                    "txunicastframes",
                    "rxunicastframes",
                    "txmulticastframes",
                    "rxmulticastframes",
                    "txbroadcastframes",
                    "rxbroadcastframes",
                    "statssincets",
                    "mtu",
                    "connectortype",
                    "nominalbitrate",
                    "vendoroui",
                }
            ),
            nested_specs={
                "stp": _AllowlistSpec(scalar_keys=frozenset({"portrole", "portstate"}))
            },
        ),
    },
    custom_handlers={"firmwareinfo": _redact_firmware_info},
)

# Top-level sections that are not relevant to the wireless/AP7 investigation
# and carry a large amount of sensitive data (personal names, traffic flows,
# usage history, metrics). These are dropped entirely from the export rather
# than redacted, which preserves traceability in the retained sections while
# removing the bulk of the sensitive data.
_EXCLUDED_TOP_LEVEL_KEYS: Final = frozenset(
    {
        "usertags",
        "internetspeedtestresults",
        "systemflows",
        "last60",
        "last30",
        "newlast24",
        "last12months",
        "latestallstateevents",
        "lateststateeventserror",
        "networkmonitorevents",
        "customizedcategories",
        "devicetags",
        "tags",
        "sysmetrics",
        "monthlydatausage",
        "monthlydatausageonwans",
        "networkmetrics",
    }
)

# Alphanumeric guards instead of \b so `ap_<MAC>` matches after `_`, while
# keeping prefixes like `mac:<MAC>` from matching mid-prefix (`ac:...`).
_MAC_RE: Final = re.compile(
    r"(?i)(?<![0-9a-z])"
    r"(?:(?:[0-9a-f]{2}:){5}|(?:[0-9a-f]{2}-){5})[0-9a-f]{2}"
    r"(?![0-9a-z])"
)
_IPV4_RE: Final = re.compile(r"\b(?:[0-9]{1,3}\.){3}[0-9]{1,3}\b")
# A compressed or full IPv6 address: at least three colon-separated groups, so it
# cannot be confused with a MAC (six byte groups) or with a `host:port` pair.
# An embedded IPv4 tail is allowed because a mapped address carries one.
_IPV6_RE: Final = re.compile(
    r"(?i)(?<![0-9a-f:])"
    r"(?:"
    # An IPv6-mapped IPv4 address ends in a dotted quad. Ordered first because the
    # hex-group alternatives below would otherwise stop before the dots and match
    # only a prefix of the address.
    r"(?:[0-9a-f]{1,4}:)+(?:[0-9]{1,3}\.){3}[0-9]{1,3}"
    r"|::(?:[0-9a-f]{1,4}:)*(?:[0-9]{1,3}\.){3}[0-9]{1,3}"
    r"|(?:[0-9a-f]{1,4}:){7}[0-9a-f]{1,4}"
    r"|(?:[0-9a-f]{1,4}:){1,7}:"
    r"|(?:[0-9a-f]{1,4}:){1,6}:[0-9a-f]{1,4}"
    r"|(?:[0-9a-f]{1,4}:){1,5}(?::[0-9a-f]{1,4}){1,2}"
    r"|(?:[0-9a-f]{1,4}:){1,4}(?::[0-9a-f]{1,4}){1,3}"
    r"|(?:[0-9a-f]{1,4}:){1,3}(?::[0-9a-f]{1,4}){1,4}"
    r"|(?:[0-9a-f]{1,4}:){1,2}(?::[0-9a-f]{1,4}){1,5}"
    r"|[0-9a-f]{1,4}:(?::[0-9a-f]{1,4}){1,6}"
    r"|::(?:[0-9a-f]{1,4}:){0,6}[0-9a-f]{1,4}"
    r"|::"
    r")"
    # A trailing `.` would mean the match stopped inside a mapped address, and a
    # trailing hex digit or colon would mean it stopped inside a group.
    r"(?![0-9a-f:.])"
)
_JWT_RE: Final = re.compile(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b")
_EMAIL_RE: Final = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
# Matches a private/internal domain suffix (e.g. "int.ccpk.us", "ha.ccpk.us")
# and any subdomains of it (e.g. "www.googleapis.com.int.ccpk.us").
_DOMAIN_SUFFIX_RE: Final = re.compile(
    r"(?i)(?:[a-z0-9-]+\.)*[a-z0-9-]+\.(?:ccpk\.us|local|lan|internal|home)"
)

_REDACTION_PATTERNS: Final[tuple[tuple[str, re.Pattern[str]], ...]] = (
    ("JWT", _JWT_RE),
    ("MAC", _MAC_RE),
    # IPv6 before IPv4: an IPv6-mapped IPv4 address (`::ffff:203.0.113.7`) is one
    # address, and matching the IPv4 tail first would leave the prefix standing.
    ("IP", _IPV6_RE),
    ("IP", _IPV4_RE),
    ("EMAIL", _EMAIL_RE),
    ("DOMAIN", _DOMAIN_SUFFIX_RE),
)


class _RedactionContext:
    """Per-call token registry keeping distinct sensitive identities consistent."""

    def __init__(self) -> None:
        self._tokens: dict[tuple[str, str], str] = {}
        self._counters: dict[str, int] = {}

    def token_for(self, kind: str, raw_value: str) -> str:
        """Return a deterministic numbered placeholder for one matched value."""
        normalized = raw_value.replace("-", ":").lower() if kind == "MAC" else raw_value
        cache_key = (kind, normalized)
        if (existing := self._tokens.get(cache_key)) is not None:
            return existing
        next_index = self._counters.get(kind, 0) + 1
        self._counters[kind] = next_index
        token = f"**REDACTED_{kind}_{next_index}**"
        self._tokens[cache_key] = token
        return token

    def _replace_match(self, kind: str, match: re.Match[str]) -> str:
        return self.token_for(kind, match.group(0))

    def redact_text(self, text: str) -> str:
        """Replace pattern matches in text with deterministic numbered tokens."""
        redacted = text
        for kind, pattern in _REDACTION_PATTERNS:
            redacted = pattern.sub(partial(self._replace_match, kind), redacted)
        return redacted

    def redact_sensitive_value(self, value: Any) -> Any:
        """Redact a sensitive-key value, keeping MAC identity across references."""
        if isinstance(value, str):
            stripped = value.strip()
            if _MAC_RE.fullmatch(stripped) is not None:
                return self.token_for("MAC", stripped)
        return _REDACTED


def _redact_scalar(value: Any, context: _RedactionContext | None = None) -> Any:
    """Redact sensitive value patterns from a scalar string."""
    if not isinstance(value, str):
        return value
    if context is not None:
        return context.redact_text(value)
    redacted = value
    for _, pattern in _REDACTION_PATTERNS:
        redacted = pattern.sub(_REDACTED, redacted)
    return redacted


def redact_scalar(value: Any) -> Any:
    """Redact sensitive value patterns from one scalar.

    Public so the normalized-snapshot redaction can reuse the same patterns
    instead of keeping a second, drifting copy.
    """
    return _redact_scalar(value)


def _redact_host(host: Mapping[str, Any], context: _RedactionContext) -> dict[str, Any]:
    """Redact one host record."""
    return {
        _redact_key(key, context): (
            context.redact_sensitive_value(value)
            if key.lower() in _SENSITIVE_KEYS or key.lower() in _HOST_SENSITIVE_KEYS
            else _redact_payload(value, context, _is_host=key.lower() == "policy")
        )
        for key, value in host.items()
    }


def _redact_wg_peer(
    peer: Mapping[str, Any], context: _RedactionContext
) -> dict[str, Any]:
    """Redact one WireGuard peer record."""
    return {
        _redact_key(key, context): (
            context.redact_sensitive_value(value)
            if key.lower() in _WG_PEER_SENSITIVE_KEYS
            else _redact_payload(value, context, _is_wg_peer=True)
        )
        for key, value in peer.items()
    }


def _redact_speedtest(
    record: Mapping[str, Any], context: _RedactionContext
) -> dict[str, Any]:
    """Redact one speed-test record."""
    return {
        _redact_key(key, context): (
            context.redact_sensitive_value(value)
            if key.lower() in _SPEEDTEST_SENSITIVE_KEYS
            else _redact_payload(value, context, _is_speedtest=True)
        )
        for key, value in record.items()
    }


def _redact_alarm(
    record: Mapping[str, Any], context: _RedactionContext
) -> dict[str, Any]:
    """Redact sensitive alarm values while retaining useful identifiers."""
    return {
        _redact_key(key, context): (
            value
            if key.lower() in {"aid", "type", "state"}
            else context.redact_sensitive_value(value)
            if key.lower() in _ALARM_SENSITIVE_KEYS
            else _redact_payload(value, context)
        )
        for key, value in record.items()
    }


def _redact_payload(
    value: Any,
    context: _RedactionContext,
    *,
    _is_host: bool = False,
    _is_wg_peer: bool = False,
    _is_speedtest: bool = False,
) -> Any:
    """Recursively redact a portion of the init payload."""
    if isinstance(value, Mapping):
        return {
            _redact_key(key, context): _redact_value(
                key,
                value,
                context,
                _is_host=_is_host,
                _is_wg_peer=_is_wg_peer,
                _is_speedtest=_is_speedtest,
            )
            for key, value in value.items()
        }
    if isinstance(value, list):
        return [
            _redact_payload(
                item,
                context,
                _is_host=_is_host,
                _is_wg_peer=_is_wg_peer,
                _is_speedtest=_is_speedtest,
            )
            for item in value
        ]
    return _redact_scalar(value, context)


def _redact_key(key: Any, context: _RedactionContext) -> Any:
    """Redact sensitive value patterns from a dict key."""
    if not isinstance(key, str):
        return key
    return context.redact_text(key)


def _redact_value(
    key: str,
    value: Any,
    context: _RedactionContext,
    *,
    _is_host: bool,
    _is_wg_peer: bool,
    _is_speedtest: bool,
) -> Any:
    """Redact one key/value pair based on its context."""
    key_lower = key.lower()

    if key_lower in _SENSITIVE_KEYS:
        return context.redact_sensitive_value(value)

    if _is_host and key_lower in _HOST_SENSITIVE_KEYS:
        return context.redact_sensitive_value(value)
    if _is_wg_peer and key_lower in _WG_PEER_SENSITIVE_KEYS:
        return context.redact_sensitive_value(value)
    if _is_speedtest and key_lower in _SPEEDTEST_SENSITIVE_KEYS:
        return context.redact_sensitive_value(value)

    # Recurse into nested structures, propagating context.
    if isinstance(value, Mapping):
        return {
            _redact_key(nested_key, context): _redact_value(
                nested_key,
                nested_value,
                context,
                _is_host=_is_host,
                _is_wg_peer=_is_wg_peer,
                _is_speedtest=_is_speedtest,
            )
            for nested_key, nested_value in value.items()
        }
    if isinstance(value, list):
        return [
            _redact_payload(
                item,
                context,
                _is_host=_is_host,
                _is_wg_peer=_is_wg_peer,
                _is_speedtest=_is_speedtest,
            )
            for item in value
        ]
    return _redact_scalar(value, context)


def _redact_error_item(item: Any, context: _RedactionContext) -> Any:
    """Redact one diagnostics ``errors`` entry while keeping the error count.

    Free-text strings may carry names or addresses, so every string becomes
    ``**REDACTED**``. Non-string scalars (numbers, bools, None) keep the
    standard scalar handling.
    """
    if isinstance(item, str):
        return _REDACTED
    if isinstance(item, (Mapping, list)):
        return _REDACTED
    return _redact_scalar(item, context)


def _redact_allowlisted_mapping(
    mapping: Mapping[str, Any],
    spec: _AllowlistSpec,
    context: _RedactionContext,
) -> dict[str, Any]:
    """Redact one mapping using a strict key allowlist.

    Keys outside the allowlist retain their key name (with pattern redaction)
    while their values become ``**REDACTED**``.
    """
    redacted: dict[str, Any] = {}
    for key, value in mapping.items():
        redacted_key = _redact_key(key, context)
        key_lower = key.lower() if isinstance(key, str) else ""

        if key_lower in spec.mac_keys:
            redacted[redacted_key] = context.redact_sensitive_value(value)
        elif key_lower in spec.custom_handlers:
            redacted[redacted_key] = spec.custom_handlers[key_lower](value, context)
        elif key_lower in spec.nested_specs:
            if value is None:
                redacted[redacted_key] = None
            elif isinstance(value, Mapping):
                redacted[redacted_key] = _redact_allowlisted_mapping(
                    value, spec.nested_specs[key_lower], context
                )
            else:
                redacted[redacted_key] = _REDACTED
        elif key_lower in spec.list_specs:
            if value is None:
                redacted[redacted_key] = None
            elif isinstance(value, list):
                item_spec = spec.list_specs[key_lower]
                redacted[redacted_key] = [
                    _redact_allowlisted_mapping(item, item_spec, context)
                    if isinstance(item, Mapping)
                    else _REDACTED
                    for item in value
                ]
            else:
                redacted[redacted_key] = _REDACTED
        elif key_lower in spec.scalar_list_keys:
            if value is None:
                redacted[redacted_key] = None
            elif isinstance(value, list):
                redacted[redacted_key] = [
                    _redact_error_item(item, context) for item in value
                ]
            else:
                redacted[redacted_key] = _REDACTED
        elif key_lower in spec.scalar_keys:
            if isinstance(value, (Mapping, list)):
                redacted[redacted_key] = _REDACTED
            else:
                redacted[redacted_key] = _redact_scalar(value, context)
        else:
            redacted[redacted_key] = _REDACTED
    return redacted


def _redact_switch_topology(value: Any, context: _RedactionContext) -> Any:
    """Redact switchTopology using the U5 allowlist."""
    if value is None:
        return None
    if not isinstance(value, Mapping):
        return _REDACTED
    return _redact_allowlisted_mapping(value, _SWITCH_TOPOLOGY_SPEC, context)


def _redact_switch_info(value: Any, context: _RedactionContext) -> Any:
    """Redact switchInfo using the U5 allowlist."""
    if value is None:
        return None
    if not isinstance(value, Mapping):
        return _REDACTED

    redacted: dict[str, Any] = {}
    for key, item in value.items():
        redacted_key = _redact_key(key, context)
        key_lower = key.lower() if isinstance(key, str) else ""
        if key_lower == "info":
            if item is None:
                redacted[redacted_key] = None
            elif isinstance(item, Mapping):
                redacted[redacted_key] = {
                    _redact_key(switch_key, context): (
                        _redact_allowlisted_mapping(
                            switch_record, _SWITCH_INFO_RECORD_SPEC, context
                        )
                        if isinstance(switch_record, Mapping)
                        else _REDACTED
                    )
                    for switch_key, switch_record in item.items()
                }
            else:
                redacted[redacted_key] = _REDACTED
        elif key_lower == "errors":
            if item is None:
                redacted[redacted_key] = None
            elif isinstance(item, list):
                redacted[redacted_key] = [
                    _redact_error_item(err, context) for err in item
                ]
            else:
                redacted[redacted_key] = _REDACTED
        else:
            redacted[redacted_key] = _REDACTED
    return redacted


def redact_runtime_init_payload(
    payload: Mapping[str, Any],
    *,
    context: _RedactionContext | None = None,
) -> dict[str, Any]:
    """Return a best-effort redacted copy of the raw runtime init payload.

    An explicit context shares one token registry across several redacted
    sections (diagnostics uses one for the whole dump so MAC tokens match);
    without one a fresh registry is used, as before.
    """
    if context is None:
        context = _RedactionContext()
    redacted: dict[str, Any] = {}
    for key, value in payload.items():
        key_lower = key.lower()

        if key_lower in _EXCLUDED_TOP_LEVEL_KEYS:
            continue

        if key_lower == "hosts":
            redacted[key] = [
                _redact_host(host, context) if isinstance(host, Mapping) else host
                for host in value
            ]
            continue
        if key_lower == "wgpeers":
            redacted[key] = [
                _redact_wg_peer(peer, context) if isinstance(peer, Mapping) else peer
                for peer in value
            ]
            continue
        if key_lower == "awgpeers":
            redacted[key] = [
                _redact_wg_peer(peer, context) if isinstance(peer, Mapping) else peer
                for peer in value
            ]
            continue
        if key_lower == "internetspeedtestresults":
            redacted[key] = [
                _redact_speedtest(record, context)
                if isinstance(record, Mapping)
                else record
                for record in value
            ]
            continue
        if key_lower == "newalarms":
            redacted[key] = [
                _redact_alarm(alarm, context) if isinstance(alarm, Mapping) else alarm
                for alarm in value
            ]
            continue
        if key_lower == "switchtopology":
            redacted[_redact_key(key, context)] = _redact_switch_topology(
                value, context
            )
            continue
        if key_lower == "switchinfo":
            redacted[_redact_key(key, context)] = _redact_switch_info(value, context)
            continue

        redacted[_redact_key(key, context)] = _redact_value(
            key,
            value,
            context,
            _is_host=False,
            _is_wg_peer=False,
            _is_speedtest=False,
        )
    return redacted
