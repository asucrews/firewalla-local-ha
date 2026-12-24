"""Diagnostics support for Firewalla Local."""

from __future__ import annotations

from dataclasses import asdict
from datetime import UTC, datetime
from typing import Any, Final

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from .const import (
    CONF_AID,
    CONF_DEVICE_TRACKERS,
    CONF_EID,
    CONF_GID,
    CONF_HOST,
    CONF_LICENSE,
    CONF_SYMMETRIC_KEY,
    CONF_WATCHED_DEVICES,
    CONF_WATCHED_USERS,
)
from .coordinator import FirewallaConfigEntry
from .helpers.init_payload_redaction import (
    _RedactionContext,
    apc_key_paths,
    redact_runtime_init_payload,
    redact_wifi_capture,
)
from .helpers.snapshot_redaction import redact_runtime_snapshot

TO_REDACT: Final = {
    CONF_AID,
    CONF_EID,
    CONF_GID,
    CONF_HOST,
    CONF_LICENSE,
    CONF_SYMMETRIC_KEY,
}

# Options hold selections rather than credentials, but two of them are lists of
# MAC addresses and user ids, which name the household's devices and people.
TO_REDACT_OPTIONS: Final = TO_REDACT | {
    CONF_DEVICE_TRACKERS,
    CONF_WATCHED_DEVICES,
    CONF_WATCHED_USERS,
}


# The diagnostics download carries only these four FWAPC Wi-Fi status sources,
# fetched with one init that holds just their ops (D1, D7). The request label
# records which form produced the capture, so V3 can tell them apart.


def _wifi_capture_ap_uids(coordinator: object) -> tuple[str, ...]:
    """Return the asset ids to probe with per-AP live_stats ops.

    Only real APs, never switches (2.6.1 lesson): the wireless manager already
    knows which is which.
    """
    manager = getattr(coordinator, "wireless_manager", None)
    if manager is None:
        return ()
    return tuple(
        ap.asset_id
        for ap in manager.get_access_points()
        if manager.is_access_point(ap.asset_id)
    )


def _wifi_capture_group_ids(last_init_payload: object) -> tuple[str, ...]:
    """Return the AP group ids to probe with per-group status ops.

    No group field is documented anywhere in the repo yet; the presumed home is
    the ``groups`` mapping in the AP controller config. No ids means no group
    op (D2); V3 confirms the location against a live dump.
    """
    if not isinstance(last_init_payload, dict):
        return ()
    network_config = last_init_payload.get("networkConfig")
    if not isinstance(network_config, dict):
        return ()
    apc = network_config.get("apc")
    if not isinstance(apc, dict):
        return ()
    groups = apc.get("groups")
    if not isinstance(groups, dict):
        return ()
    return tuple(
        group_id for group_id in groups if isinstance(group_id, str) and group_id
    )


async def _async_wifi_capture_section(
    coordinator: object,
    client: Any,
    context: _RedactionContext,
) -> dict[str, object]:
    """Fetch and redact the four FWAPC Wi-Fi status endpoints.

    Never raises: any failure leaves ``{"error": "<exception class name>"}``
    (D1), so a slow or refusing FWAPC service cannot break the download.
    """
    try:
        last_init_payload = getattr(coordinator, "last_init_payload", None)
        group_ids = _wifi_capture_group_ids(last_init_payload)
        raw, request_form = await client.async_get_wifi_capture_payload(
            ap_uids=_wifi_capture_ap_uids(coordinator),
            group_ids=group_ids,
        )
        # Default deny (D4), sharing the dump's token registry (D4).
        redacted = redact_wifi_capture(raw, context=context)
        fetched = datetime.now(UTC)
        section: dict[str, object] = {
            # The time contract needs both forms: ISO to read, epoch to compute.
            "fetched_at": fetched.isoformat(),
            "fetched_at_timestamp": fetched.timestamp(),
            "request": request_form,
            **redacted,
        }
        if not group_ids:
            section["apGroupStatus"] = {"skipped": "no group ids"}
        # Group id discovery aid (D7): key names only, so the real group field
        # can be found from this same download if the apc.groups guess is wrong.
        network_config = (
            last_init_payload.get("networkConfig")
            if isinstance(last_init_payload, dict)
            else None
        )
        apc = network_config.get("apc") if isinstance(network_config, dict) else None
        section["apc_key_paths"] = apc_key_paths(apc, context=context)
        return section
    except Exception as err:  # diagnostics must never fail because of the capture
        return {"error": type(err).__name__}


async def async_get_config_entry_diagnostics(
    _hass: HomeAssistant, entry: FirewallaConfigEntry
) -> dict[str, object]:
    """Return diagnostics for a config entry."""
    coordinator = entry.runtime_data.coordinator
    # One token registry for the whole dump, so a station's token in the wifi
    # capture equals its staInfo token in the init payload (D4).
    context = _RedactionContext()
    client = getattr(coordinator, "client", None)
    wifi_capture: dict[str, object] | None = None
    if client is not None:
        wifi_capture = await _async_wifi_capture_section(coordinator, client, context)
    return {
        "entry_data": async_redact_data(dict(entry.data), TO_REDACT),
        "entry_options": async_redact_data(dict(entry.options), TO_REDACT_OPTIONS),
        # The normalized snapshot names the household's people and devices, so it
        # is redacted by shape rather than dropped: the counts and the box's own
        # object ids are what make a report diagnosable.
        "runtime_snapshot": (
            redact_runtime_snapshot(asdict(coordinator.data))
            if coordinator.data is not None
            else None
        ),
        "runtime_init_payload": (
            redact_runtime_init_payload(coordinator.last_init_payload, context=context)
            if coordinator.last_init_payload is not None
            else None
        ),
        "wifi_capture": wifi_capture,
    }
