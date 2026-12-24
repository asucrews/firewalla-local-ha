"""Tests for the Firewalla Local device tracker platform."""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_HOME, STATE_NOT_HOME, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_registry import (
    RegistryEntryDisabler,
    RegistryEntryHider,
)
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.firewalla_local.const import (
    ATTR_DEVICE_TRACKER_ACCESS_POINT,
    ATTR_DEVICE_TRACKER_AP_MAC,
    ATTR_DEVICE_TRACKER_BAND,
    ATTR_DEVICE_TRACKER_BSSID,
    ATTR_DEVICE_TRACKER_IS_WIRED,
    ATTR_DEVICE_TRACKER_SSID,
    ATTR_DEVICE_TRACKER_SWITCH_MAC,
    ATTR_DEVICE_TRACKER_SWITCH_PORT,
    ATTR_INTEGRATION,
    ATTR_PURPOSE,
    ATTR_SWITCH_NAME,
    ATTR_WATCHED_DEVICE_CONNECTION_TYPE,
    ATTR_WATCHED_DEVICE_HOST_GROUP,
    ATTR_WATCHED_DEVICE_IP_ADDRESS,
    ATTR_WATCHED_DEVICE_LAST_ACTIVE,
    ATTR_WATCHED_DEVICE_LAST_ACTIVE_TIMESTAMP,
    ATTR_WATCHED_DEVICE_NETWORK_NAME,
    CONF_AID,
    CONF_DEVICE_TRACKER_AWAY_WINDOW,
    CONF_DEVICE_TRACKERS,
    CONF_EID,
    CONF_GID,
    CONF_HOST,
    CONF_LICENSE,
    CONF_SYMMETRIC_KEY,
    CONF_WIFI_CLIENT_TRACKERS,
    CONF_WIRED_CLIENT_TRACKERS,
    DOMAIN,
    TRANS_KEY_PURPOSE_DEVICE_TRACKER_PRESENCE,
)
from custom_components.firewalla_local.helpers.device_registry import (
    async_get_entry_device,
    async_get_entry_device_by_connection,
    async_remove_entry_device,
    device_belongs_to_entry,
    find_other_device_with_connection,
)
from custom_components.firewalla_local.models import (
    FirewallaApplianceIdentityInput,
    FirewallaApplianceRuntimeInput,
    FirewallaHostRuntime,
    FirewallaRuntimeSnapshot,
)

_PATCHED_NOW = datetime(2026, 3, 22, 17, 10, tzinfo=UTC)
_SINGLE_ENTRY_DEVICE_MODEL = hasattr(dr.DeviceEntry, "config_entry_id")


def _device_tracker_registry_entry(hass: HomeAssistant, entry_id: str):
    """Return the single device-tracker registry entry for one config entry."""
    return next(
        entity_entry
        for entity_entry in er.async_entries_for_config_entry(
            er.async_get(hass), entry_id
        )
        if entity_entry.domain == "device_tracker"
    )


def _tracked_client_device(
    hass: HomeAssistant, entry, mac: str
) -> dr.DeviceEntry | None:
    """Return the tracked-client device for one selected MAC."""
    return async_get_entry_device(
        dr.async_get(hass),
        entry.runtime_data.integration_manager.build_tracked_client_device_identifier(
            mac
        ),
        entry.entry_id,
    )


def _device_tracker_state_for_unique_suffix(hass: HomeAssistant, unique_suffix: str):
    """Return the device-tracker state matching one unique-ID suffix."""
    entity_entry = next(
        entry
        for entry in er.async_get(hass).entities.values()
        if entry.domain == "device_tracker" and entry.unique_id.endswith(unique_suffix)
    )
    state = hass.states.get(entity_entry.entity_id)
    assert state is not None
    return state


def _runtime_payload() -> dict[str, object]:
    """Return a minimal init payload for setup tests."""
    return {"policyRules": []}


def _snapshot_with_hosts(*hosts: FirewallaHostRuntime) -> FirewallaRuntimeSnapshot:
    """Return a runtime snapshot with the requested hosts."""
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
        policy_rules=(),
        exception_rule_count=0,
        hosts=hosts,
    )


def _box_host() -> FirewallaHostRuntime:
    """Return the Firewalla box's own host record, always present in snapshots."""
    return FirewallaHostRuntime(
        mac="AA:BB:CC:DD:EE:00",
        host_name="Firewalla",
        ip_address="192.168.200.1",
        group_name=None,
        network_name=None,
        connection_type=None,
        last_active=None,
        download_bytes=None,
        upload_bytes=None,
        stale=False,
    )


async def test_device_tracker_exposes_state_and_attributes(
    hass: HomeAssistant,
) -> None:
    """Test a selected host becomes a router-backed device tracker."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="license-123",
        title="Firewalla (192.168.200.1)",
        data={
            CONF_LICENSE: "license-123",
            CONF_HOST: "192.168.200.1",
            CONF_GID: "gid-123",
            CONF_EID: "eid-123",
            CONF_AID: "aid-123",
            CONF_SYMMETRIC_KEY: "symmetric-key",
        },
        options={
            CONF_DEVICE_TRACKERS: ["AA:BB:CC:DD:EE:FF"],
            CONF_DEVICE_TRACKER_AWAY_WINDOW: 15,
        },
    )
    entry.add_to_hass(hass)

    snapshot = _snapshot_with_hosts(
        FirewallaHostRuntime(
            mac="AA:BB:CC:DD:EE:FF",
            host_name="Kaden Phone",
            dns_hostname="kaden-phone",
            ip_address="192.168.200.25",
            group_name="KADEN",
            network_name="VLAN10 CORE",
            connection_type="phone",
            last_active=1774285600.0,
            download_bytes=1234,
            upload_bytes=5678,
            stale=False,
        )
    )

    with (
        patch(
            "custom_components.firewalla_local.managers.host_manager.dt_util.utcnow",
            return_value=_PATCHED_NOW,
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.async_get_runtime_init_payload",
            new=AsyncMock(return_value=_runtime_payload()),
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.build_runtime_snapshot",
            return_value=snapshot,
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    tracker_state = _device_tracker_state_for_unique_suffix(
        hass, "_AA:BB:CC:DD:EE:FF_device_tracker"
    )
    tracker_entry = _device_tracker_registry_entry(hass, entry.entry_id)
    client_device = _tracked_client_device(hass, entry, "AA:BB:CC:DD:EE:FF")
    router_device = async_get_entry_device(
        dr.async_get(hass), (DOMAIN, "license-123"), entry.entry_id
    )

    assert client_device is not None
    assert router_device is not None
    assert tracker_entry.device_id == client_device.id
    assert client_device.name == "Kaden Phone"
    assert client_device.via_device_id == router_device.id
    assert tracker_state.name is not None
    # Assert the entity's own name: newer Core composes the device name into the
    # state name and 2025.10 does not, so the composed value is not portable.
    assert tracker_entry.original_name == "Presence"
    assert tracker_entry.entity_id == "device_tracker.presence"
    assert tracker_state.state == STATE_HOME
    assert (
        tracker_state.attributes[ATTR_PURPOSE]
        == TRANS_KEY_PURPOSE_DEVICE_TRACKER_PRESENCE
    )
    assert tracker_state.attributes[ATTR_INTEGRATION] == DOMAIN
    assert tracker_state.attributes[ATTR_WATCHED_DEVICE_IP_ADDRESS] == "192.168.200.25"
    assert tracker_state.attributes[ATTR_WATCHED_DEVICE_HOST_GROUP] == "KADEN"
    assert tracker_state.attributes[ATTR_WATCHED_DEVICE_NETWORK_NAME] == "VLAN10 CORE"
    assert tracker_state.attributes[ATTR_WATCHED_DEVICE_CONNECTION_TYPE] == "phone"
    assert (
        tracker_state.attributes[ATTR_WATCHED_DEVICE_LAST_ACTIVE]
        == datetime.fromtimestamp(1774285600.0, UTC).isoformat()
    )
    assert (
        tracker_state.attributes[ATTR_WATCHED_DEVICE_LAST_ACTIVE_TIMESTAMP]
        == 1774285600.0
    )
    assert tracker_state.attributes["source_type"] == "router"


async def test_device_tracker_group_attribute_shows_the_user_for_a_legacy_tag(
    hass: HomeAssistant,
) -> None:
    """A device in a legacy human-named backing tag reports the user's name.

    The device tracker reads the same `host.group_name` as the watched-device
    sensor, so it carries the same guarantee: a user created before Firewalla's
    current user model has a backing tag named with a human-readable label, and
    that label must never render. The name comes from the tag's `affiliatedTag`
    linkage, not the tag's name.
    """
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="license-123",
        title="Firewalla (192.168.200.1)",
        data={
            CONF_LICENSE: "license-123",
            CONF_HOST: "192.168.200.1",
            CONF_GID: "gid-123",
            CONF_EID: "eid-123",
            CONF_AID: "aid-123",
            CONF_SYMMETRIC_KEY: "symmetric-key",
        },
        options={
            CONF_DEVICE_TRACKERS: ["0C:85:E1:B0:1D:1C"],
            CONF_DEVICE_TRACKER_AWAY_WINDOW: 15,
        },
    )
    entry.add_to_hass(hass)

    raw_payload: dict[str, object] = {
        "hosts": [
            {
                "mac": "0C:85:E1:B0:1D:1C",
                "name": "Kaden Phone",
                "ip": "192.168.200.25",
                "tags": ["31"],
            }
        ],
        "tags": {
            "31": {"name": "KADEN's Devices", "policy": {"userTags": ["32"]}},
        },
        "userTags": {"32": {"name": "KADENS_DEVICES", "affiliatedTag": "31"}},
        "policyRules": [],
    }

    with (
        patch(
            "custom_components.firewalla_local.managers.host_manager.dt_util.utcnow",
            return_value=_PATCHED_NOW,
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient."
            "async_get_runtime_init_payload",
            new=AsyncMock(return_value=raw_payload),
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    tracker_state = _device_tracker_state_for_unique_suffix(
        hass, "_0C:85:E1:B0:1D:1C_device_tracker"
    )

    assert tracker_state.attributes[ATTR_WATCHED_DEVICE_HOST_GROUP] == "KADENS_DEVICES"
    assert tracker_state.attributes[ATTR_WATCHED_DEVICE_HOST_GROUP] != (
        "KADEN's Devices"
    )


async def test_device_tracker_is_unavailable_when_host_missing(
    hass: HomeAssistant,
) -> None:
    """Test a configured device tracker remains unavailable when its host is absent."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="license-123",
        title="Firewalla (192.168.200.1)",
        data={
            CONF_LICENSE: "license-123",
            CONF_HOST: "192.168.200.1",
            CONF_GID: "gid-123",
            CONF_EID: "eid-123",
            CONF_AID: "aid-123",
            CONF_SYMMETRIC_KEY: "symmetric-key",
        },
        options={
            CONF_DEVICE_TRACKERS: ["AA:BB:CC:DD:EE:FF"],
            CONF_DEVICE_TRACKER_AWAY_WINDOW: 15,
        },
    )
    entry.add_to_hass(hass)

    with (
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.async_get_runtime_init_payload",
            new=AsyncMock(return_value=_runtime_payload()),
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.build_runtime_snapshot",
            return_value=_snapshot_with_hosts(_box_host()),
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    tracker_state = _device_tracker_state_for_unique_suffix(
        hass, "_AA:BB:CC:DD:EE:FF_device_tracker"
    )
    client_device = _tracked_client_device(hass, entry, "AA:BB:CC:DD:EE:FF")
    tracker_entry = _device_tracker_registry_entry(hass, entry.entry_id)

    assert client_device is not None
    assert client_device.name == "Client aa:bb:cc:dd:ee:ff"
    assert tracker_state.name is not None
    assert tracker_entry.original_name == "Presence"
    assert tracker_state.state == STATE_UNAVAILABLE


async def test_device_tracker_uses_recent_activity_window(
    hass: HomeAssistant,
) -> None:
    """Test device-tracker state uses its own away window from current time."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="license-123",
        title="Firewalla (192.168.200.1)",
        data={
            CONF_LICENSE: "license-123",
            CONF_HOST: "192.168.200.1",
            CONF_GID: "gid-123",
            CONF_EID: "eid-123",
            CONF_AID: "aid-123",
            CONF_SYMMETRIC_KEY: "symmetric-key",
        },
        options={
            CONF_DEVICE_TRACKERS: ["AA:BB:CC:DD:EE:FF"],
            CONF_DEVICE_TRACKER_AWAY_WINDOW: 15,
        },
    )
    entry.add_to_hass(hass)

    snapshot = _snapshot_with_hosts(
        FirewallaHostRuntime(
            mac="AA:BB:CC:DD:EE:FF",
            host_name="Older device",
            ip_address="192.168.200.25",
            group_name=None,
            network_name=None,
            connection_type=None,
            last_active=9_000.0,
            download_bytes=None,
            upload_bytes=None,
            stale=False,
        ),
        FirewallaHostRuntime(
            mac="AA:BB:CC:DD:EE:01",
            host_name="Recent device",
            ip_address="192.168.200.26",
            group_name=None,
            network_name=None,
            connection_type=None,
            last_active=10_000.0,
            download_bytes=None,
            upload_bytes=None,
            stale=False,
        ),
    )

    with (
        patch(
            "custom_components.firewalla_local.managers.host_manager.dt_util.utcnow",
            return_value=datetime.fromtimestamp(10_000.0, UTC),
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.async_get_runtime_init_payload",
            new=AsyncMock(return_value=_runtime_payload()),
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.build_runtime_snapshot",
            return_value=snapshot,
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    tracker_state = _device_tracker_state_for_unique_suffix(
        hass, "_AA:BB:CC:DD:EE:FF_device_tracker"
    )

    assert tracker_state.state == STATE_NOT_HOME


async def test_device_tracker_device_name_follows_host_rename(
    hass: HomeAssistant,
) -> None:
    """Test the device name follows Firewalla renames while the entity stays stable."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="license-123",
        title="Firewalla (192.168.200.1)",
        data={
            CONF_LICENSE: "license-123",
            CONF_HOST: "192.168.200.1",
            CONF_GID: "gid-123",
            CONF_EID: "eid-123",
            CONF_AID: "aid-123",
            CONF_SYMMETRIC_KEY: "symmetric-key",
        },
        options={
            CONF_DEVICE_TRACKERS: ["AA:BB:CC:DD:EE:FF"],
            CONF_DEVICE_TRACKER_AWAY_WINDOW: 15,
        },
    )
    entry.add_to_hass(hass)

    initial_snapshot = _snapshot_with_hosts(
        FirewallaHostRuntime(
            mac="AA:BB:CC:DD:EE:FF",
            host_name="Kaden Phone",
            ip_address="192.168.200.25",
            group_name=None,
            network_name=None,
            connection_type=None,
            last_active=None,
            download_bytes=None,
            upload_bytes=None,
            stale=False,
        )
    )
    renamed_snapshot = _snapshot_with_hosts(
        FirewallaHostRuntime(
            mac="AA:BB:CC:DD:EE:FF",
            host_name="Kaden Pixel",
            ip_address="192.168.200.25",
            group_name=None,
            network_name=None,
            connection_type=None,
            last_active=None,
            download_bytes=None,
            upload_bytes=None,
            stale=False,
        )
    )

    with (
        patch(
            "custom_components.firewalla_local.managers.host_manager.dt_util.utcnow",
            return_value=_PATCHED_NOW,
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.async_get_runtime_init_payload",
            new=AsyncMock(return_value=_runtime_payload()),
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.build_runtime_snapshot",
            side_effect=[initial_snapshot, renamed_snapshot],
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        tracker_entry = _device_tracker_registry_entry(hass, entry.entry_id)
        client_device = _tracked_client_device(hass, entry, "AA:BB:CC:DD:EE:FF")

        initial_state = hass.states.get(tracker_entry.entity_id)
        assert initial_state is not None
        assert initial_state.name is not None
        assert tracker_entry.original_name == "Presence"
        assert client_device is not None
        assert client_device.name == "Kaden Phone"

        await entry.runtime_data.coordinator.async_refresh()
        await hass.async_block_till_done()

    renamed_state = hass.states.get(tracker_entry.entity_id)
    renamed_device = _tracked_client_device(hass, entry, "AA:BB:CC:DD:EE:FF")
    assert renamed_state is not None
    assert renamed_state.name is not None
    # The device name follows Firewalla (source of record), but the entity
    # name and ID stay stable until the user manually regenerates them.
    assert tracker_entry.original_name == "Presence"
    assert renamed_device is not None
    assert renamed_device.name == "Kaden Pixel"


async def test_device_tracker_unique_ids_are_entry_scoped(
    hass: HomeAssistant,
) -> None:
    """Test two entries can track the same MAC without unique-ID collisions."""
    first_entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="license-123",
        title="First Firewalla",
        data={
            CONF_LICENSE: "license-123",
            CONF_HOST: "192.168.200.1",
            CONF_GID: "gid-123",
            CONF_EID: "eid-123",
            CONF_AID: "aid-123",
            CONF_SYMMETRIC_KEY: "symmetric-key",
        },
        options={
            CONF_DEVICE_TRACKERS: ["AA:BB:CC:DD:EE:FF"],
            CONF_DEVICE_TRACKER_AWAY_WINDOW: 15,
        },
    )
    second_entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="license-456",
        title="Second Firewalla",
        data={
            CONF_LICENSE: "license-456",
            CONF_HOST: "192.168.200.2",
            CONF_GID: "gid-456",
            CONF_EID: "eid-456",
            CONF_AID: "aid-456",
            CONF_SYMMETRIC_KEY: "symmetric-key-2",
        },
        options={CONF_DEVICE_TRACKERS: ["AA:BB:CC:DD:EE:FF"]},
    )
    first_entry.add_to_hass(hass)
    second_entry.add_to_hass(hass)

    host = FirewallaHostRuntime(
        mac="AA:BB:CC:DD:EE:FF",
        host_name="Kaden Phone",
        ip_address="192.168.200.25",
        group_name=None,
        network_name=None,
        connection_type=None,
        last_active=None,
        download_bytes=None,
        upload_bytes=None,
        stale=True,
    )

    with (
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.async_get_runtime_init_payload",
            new=AsyncMock(return_value=_runtime_payload()),
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.build_runtime_snapshot",
            side_effect=(_snapshot_with_hosts(host), _snapshot_with_hosts(host)),
        ),
    ):
        assert await hass.config_entries.async_setup(first_entry.entry_id)
        if second_entry.state is ConfigEntryState.NOT_LOADED:
            assert await hass.config_entries.async_setup(second_entry.entry_id)
        await hass.async_block_till_done()

    registry = er.async_get(hass)
    tracker_entries = [
        entity_entry
        for entity_entry in (
            er.async_entries_for_config_entry(registry, first_entry.entry_id)
            + er.async_entries_for_config_entry(registry, second_entry.entry_id)
        )
        if entity_entry.entity_id.startswith("device_tracker.")
    ]
    device_registry = dr.async_get(hass)
    first_client_device = _tracked_client_device(hass, first_entry, "AA:BB:CC:DD:EE:FF")
    second_client_device = _tracked_client_device(
        hass, second_entry, "AA:BB:CC:DD:EE:FF"
    )
    first_router_device = async_get_entry_device(
        device_registry, (DOMAIN, "license-123"), first_entry.entry_id
    )
    second_router_device = async_get_entry_device(
        device_registry, (DOMAIN, "license-456"), second_entry.entry_id
    )

    assert len(tracker_entries) == 2
    assert len({entity_entry.unique_id for entity_entry in tracker_entries}) == 2
    assert first_client_device is not None
    assert second_client_device is not None
    assert first_router_device is not None
    assert second_router_device is not None
    assert first_client_device.id != second_client_device.id
    assert first_client_device.via_device_id == first_router_device.id
    assert second_client_device.via_device_id == second_router_device.id
    assert {
        hass.states.get(entity_entry.entity_id).state
        for entity_entry in tracker_entries
    } == {STATE_NOT_HOME}


async def test_device_tracker_reenables_integration_disabled_entity(
    hass: HomeAssistant,
) -> None:
    """Test a previously integration-disabled tracker entity is re-enabled."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="license-123",
        title="Firewalla (192.168.200.1)",
        data={
            CONF_LICENSE: "license-123",
            CONF_HOST: "192.168.200.1",
            CONF_GID: "gid-123",
            CONF_EID: "eid-123",
            CONF_AID: "aid-123",
            CONF_SYMMETRIC_KEY: "symmetric-key",
        },
        options={
            CONF_DEVICE_TRACKERS: ["AA:BB:CC:DD:EE:FF"],
            CONF_DEVICE_TRACKER_AWAY_WINDOW: 15,
        },
    )
    entry.add_to_hass(hass)

    entity_registry = er.async_get(hass)
    entity_registry.async_get_or_create(
        "device_tracker",
        DOMAIN,
        f"{entry.entry_id}_AA:BB:CC:DD:EE:FF_device_tracker",
        config_entry=entry,
        disabled_by=RegistryEntryDisabler.INTEGRATION,
    )

    with (
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.async_get_runtime_init_payload",
            new=AsyncMock(return_value=_runtime_payload()),
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.build_runtime_snapshot",
            return_value=_snapshot_with_hosts(_box_host()),
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    tracker_entry = _device_tracker_registry_entry(hass, entry.entry_id)
    assert tracker_entry.disabled_by is None
    assert tracker_entry.entity_id.startswith("device_tracker.")


async def test_wifi_client_trackers_creation_dedupe_attributes_and_state(
    hass: HomeAssistant,
) -> None:
    """Test D3 auto Wi-Fi trackers: defaults, dedupe, attributes, on/off Wi-Fi."""
    # Pre-existing device in another integration owning MAC 02:00:00:00:AA:02.
    foreign_entry = MockConfigEntry(domain="esphome", unique_id="foreign-client")
    foreign_entry.add_to_hass(hass)
    device_registry = dr.async_get(hass)
    foreign_device = device_registry.async_get_or_create(
        config_entry_id=foreign_entry.entry_id,
        identifiers={("esphome", "phone-2")},
        connections={(dr.CONNECTION_NETWORK_MAC, "02:00:00:00:aa:02")},
        name="Foreign Phone",
    )

    # Old entry with wifi_client_trackers absent -> defaults ON.
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="license-123",
        title="Firewalla (192.0.2.1)",
        data={
            CONF_LICENSE: "license-123",
            CONF_HOST: "192.0.2.1",
            CONF_GID: "gid-123",
            CONF_EID: "eid-123",
            CONF_AID: "aid-123",
            CONF_SYMMETRIC_KEY: "symmetric-key",
        },
        options={
            CONF_DEVICE_TRACKERS: ["02:00:00:00:AA:01"],
            CONF_DEVICE_TRACKER_AWAY_WINDOW: 15,
        },
    )
    entry.add_to_hass(hass)

    host_picked = FirewallaHostRuntime(
        mac="02:00:00:00:AA:01",
        host_name="Picked Phone",
        dns_hostname="picked-phone",
        ip_address="192.0.2.11",
        group_name=None,
        network_name="LAN",
        connection_type="phone",
        last_active=1774285600.0,
        download_bytes=None,
        upload_bytes=None,
        stale=False,
    )
    host_auto_attached = FirewallaHostRuntime(
        mac="02:00:00:00:AA:02",
        host_name="Auto Phone",
        dns_hostname="auto-phone",
        ip_address="192.0.2.12",
        group_name=None,
        network_name="LAN",
        connection_type="phone",
        last_active=1774285600.0,
        download_bytes=None,
        upload_bytes=None,
        stale=False,
    )
    host_auto_standalone = FirewallaHostRuntime(
        mac="02:00:00:00:AA:03",
        host_name="Tablet",
        dns_hostname="tablet",
        ip_address="192.0.2.13",
        group_name=None,
        network_name="LAN",
        connection_type="tablet",
        last_active=1774285600.0,
        download_bytes=None,
        upload_bytes=None,
        stale=False,
    )
    host_unmatched = FirewallaHostRuntime(
        mac="02:00:00:00:AA:04",
        host_name="Guest Device",
        ip_address="192.0.2.14",
        group_name=None,
        network_name="LAN",
        connection_type=None,
        last_active=1774285600.0,
        download_bytes=None,
        upload_bytes=None,
        stale=False,
    )

    payload_wifi_on: dict[str, object] = {
        "policyRules": [],
        "networkConfig": {
            "apc": {
                "assets": {
                    "02:00:00:00:01:01": {
                        "model": "fwap-D",
                        "sysConfig": {"name": "Lab AP"},
                    }
                }
            }
        },
        "hosts": [
            {
                "mac": "02:00:00:00:AA:01",
                "staInfo": {
                    "assetUID": "02:00:00:00:01:01",
                    "bssid": "02:00:00:00:01:12",
                    "ssid": "StudioWifi",
                    "band": "6g",
                },
            },
            {
                "mac": "02:00:00:00:AA:02",
                "staInfo": {
                    "assetUID": "02:00:00:00:01:01",
                    "bssid": "02:00:00:00:01:11",
                    "ssid": "StudioWifi",
                    "band": "5g",
                },
            },
            {
                "mac": "02:00:00:00:AA:03",
                "staInfo": {
                    "assetUID": "02:00:00:00:01:01",
                    "bssid": "02-00-00-00-01-10",
                    "ssid": "IoTWifi",
                    "band": "2g",
                },
            },
            {
                "mac": "02:00:00:00:AA:04",
                "staInfo": {
                    "assetUID": "02:00:00:00:99:99",
                    "bssid": "02:00:00:00:99:01",
                    "ssid": "Other",
                    "band": "5g",
                },
            },
        ],
    }
    payload_wifi_off: dict[str, object] = {
        "policyRules": [],
        "networkConfig": payload_wifi_on["networkConfig"],
        "hosts": [
            {"mac": "02:00:00:00:AA:01"},
            {"mac": "02:00:00:00:AA:02"},
            {"mac": "02:00:00:00:AA:03"},
        ],
    }

    snapshot = _snapshot_with_hosts(
        host_picked, host_auto_attached, host_auto_standalone, host_unmatched
    )

    with (
        patch(
            "custom_components.firewalla_local.managers.host_manager.dt_util.utcnow",
            return_value=_PATCHED_NOW,
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.async_get_runtime_init_payload",
            new=AsyncMock(side_effect=[payload_wifi_on, payload_wifi_off]),
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.build_runtime_snapshot",
            return_value=snapshot,
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        entity_registry = er.async_get(hass)
        tracker_entries = [
            e
            for e in er.async_entries_for_config_entry(entity_registry, entry.entry_id)
            if e.domain == "device_tracker"
        ]
        # Exactly 3 trackers: 1 picked (AA:01) + 2 auto (AA:02, AA:03); AA:04 unmatched.
        assert len(tracker_entries) == 3

        picked_entry = entity_registry.async_get(
            entity_registry.async_get_entity_id(
                "device_tracker",
                DOMAIN,
                f"{entry.entry_id}_02:00:00:00:AA:01_device_tracker",
            )
        )
        auto_attached_entry = entity_registry.async_get(
            entity_registry.async_get_entity_id(
                "device_tracker",
                DOMAIN,
                f"{entry.entry_id}_02:00:00:00:AA:02_device_tracker",
            )
        )
        auto_standalone_entry = entity_registry.async_get(
            entity_registry.async_get_entity_id(
                "device_tracker",
                DOMAIN,
                f"{entry.entry_id}_02:00:00:00:AA:03_device_tracker",
            )
        )
        assert picked_entry is not None
        assert auto_attached_entry is not None
        assert auto_standalone_entry is not None

        # Picked: visible + enabled + tracked-client device.
        assert picked_entry.hidden_by is None
        assert picked_entry.disabled_by is None
        assert _tracked_client_device(hass, entry, "02:00:00:00:AA:01") is not None

        # Auto: hidden + enabled + NO tracked-client device;
        # AA:02 links to foreign device on multi-entry HA, or its own MAC-only
        # device on single-entry HA (2026.10+).
        assert auto_attached_entry.hidden_by == RegistryEntryHider.INTEGRATION
        assert auto_attached_entry.disabled_by is None
        if _SINGLE_ENTRY_DEVICE_MODEL:
            device_registry = dr.async_get(hass)
            assert auto_attached_entry.device_id is not None
            assert auto_attached_entry.device_id != foreign_device.id
            auto_device = device_registry.async_get(auto_attached_entry.device_id)
            assert auto_device is not None
            assert device_belongs_to_entry(auto_device, entry.entry_id)
            assert (
                dr.CONNECTION_NETWORK_MAC,
                "02:00:00:00:aa:02",
            ) in auto_device.connections
            assert not auto_device.identifiers
        else:
            assert auto_attached_entry.device_id == foreign_device.id
        assert _tracked_client_device(hass, entry, "02:00:00:00:AA:02") is None

        assert auto_standalone_entry.hidden_by == RegistryEntryHider.INTEGRATION
        assert auto_standalone_entry.disabled_by is None
        assert auto_standalone_entry.device_id is None
        assert _tracked_client_device(hass, entry, "02:00:00:00:AA:03") is None

        # States & Wi-Fi attributes while on Wi-Fi.
        picked_state = hass.states.get(picked_entry.entity_id)
        auto_state = hass.states.get(auto_standalone_entry.entity_id)
        assert picked_state is not None and picked_state.state == STATE_HOME
        assert (
            picked_state.attributes[ATTR_DEVICE_TRACKER_AP_MAC] == "02:00:00:00:01:01"
        )
        assert picked_state.attributes[ATTR_DEVICE_TRACKER_BSSID] == "02:00:00:00:01:12"
        assert picked_state.attributes[ATTR_DEVICE_TRACKER_ACCESS_POINT] == "Lab AP"
        assert picked_state.attributes[ATTR_DEVICE_TRACKER_SSID] == "StudioWifi"
        assert picked_state.attributes[ATTR_DEVICE_TRACKER_BAND] == "6g"
        assert picked_state.attributes[ATTR_DEVICE_TRACKER_IS_WIRED] is False

        assert auto_state is not None and auto_state.state == STATE_HOME
        assert auto_state.attributes["mac"] == "02:00:00:00:aa:03"
        assert auto_state.attributes["ip"] == "192.0.2.13"
        assert auto_state.attributes["host_name"] == "Tablet"
        assert auto_state.attributes[ATTR_DEVICE_TRACKER_AP_MAC] == "02:00:00:00:01:01"
        assert auto_state.attributes[ATTR_DEVICE_TRACKER_BSSID] == "02:00:00:00:01:10"
        assert auto_state.attributes[ATTR_DEVICE_TRACKER_ACCESS_POINT] == "Lab AP"
        assert auto_state.attributes[ATTR_DEVICE_TRACKER_SSID] == "IoTWifi"
        assert auto_state.attributes[ATTR_DEVICE_TRACKER_BAND] == "2g"
        assert auto_state.attributes[ATTR_DEVICE_TRACKER_IS_WIRED] is False

        # Refresh: hosts leave Wi-Fi. Picked stays home (away window); auto -> not_home;
        # Wi-Fi attributes are ABSENT (not None); foreign device link survives refresh.
        await entry.runtime_data.coordinator.async_refresh()
        await hass.async_block_till_done()

        picked_after = hass.states.get(picked_entry.entity_id)
        auto_after = hass.states.get(auto_standalone_entry.entity_id)
        assert picked_after is not None and picked_after.state == STATE_HOME
        assert auto_after is not None and auto_after.state == STATE_NOT_HOME
        for state_after in (picked_after, auto_after):
            for key in (
                ATTR_DEVICE_TRACKER_AP_MAC,
                ATTR_DEVICE_TRACKER_BSSID,
                ATTR_DEVICE_TRACKER_ACCESS_POINT,
                ATTR_DEVICE_TRACKER_SSID,
                ATTR_DEVICE_TRACKER_BAND,
                ATTR_DEVICE_TRACKER_IS_WIRED,
            ):
                assert key not in state_after.attributes

        reloaded_auto_attached = entity_registry.async_get(
            auto_attached_entry.entity_id
        )
        assert reloaded_auto_attached is not None
        expected_auto_device_id = (
            auto_attached_entry.device_id
            if _SINGLE_ENTRY_DEVICE_MODEL
            else foreign_device.id
        )
        assert reloaded_auto_attached.device_id == expected_auto_device_id


async def test_wifi_client_trackers_dynamic_add_and_reconcile_rules(
    hass: HomeAssistant,
) -> None:
    """Test D3 dynamic add on refresh, stale cleanup, and option-off removal."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="license-123",
        title="Firewalla (192.0.2.1)",
        data={
            CONF_LICENSE: "license-123",
            CONF_HOST: "192.0.2.1",
            CONF_GID: "gid-123",
            CONF_EID: "eid-123",
            CONF_AID: "aid-123",
            CONF_SYMMETRIC_KEY: "symmetric-key",
        },
        options={
            CONF_DEVICE_TRACKERS: ["02:00:00:00:AA:01"],
            CONF_DEVICE_TRACKER_AWAY_WINDOW: 15,
            CONF_WIFI_CLIENT_TRACKERS: True,
        },
    )
    entry.add_to_hass(hass)

    host_picked = FirewallaHostRuntime(
        mac="02:00:00:00:AA:01",
        host_name="Picked Phone",
        ip_address="192.0.2.11",
        group_name=None,
        network_name=None,
        connection_type=None,
        last_active=1774285600.0,
        download_bytes=None,
        upload_bytes=None,
        stale=False,
    )
    host_initial = FirewallaHostRuntime(
        mac="02:00:00:00:AA:02",
        host_name="Initial Wifi",
        ip_address="192.0.2.12",
        group_name=None,
        network_name=None,
        connection_type=None,
        last_active=1774285600.0,
        download_bytes=None,
        upload_bytes=None,
        stale=False,
    )
    host_dynamic = FirewallaHostRuntime(
        mac="02:00:00:00:AA:03",
        host_name="Dynamic Wifi",
        ip_address="192.0.2.13",
        group_name=None,
        network_name=None,
        connection_type=None,
        last_active=1774285600.0,
        download_bytes=None,
        upload_bytes=None,
        stale=False,
    )

    payload_1: dict[str, object] = {
        "policyRules": [],
        "networkConfig": {
            "apc": {
                "assets": {
                    "02:00:00:00:01:01": {
                        "model": "fwap-D",
                        "sysConfig": {"name": "Lab AP"},
                    }
                }
            }
        },
        "hosts": [
            {
                "mac": "02:00:00:00:AA:02",
                "staInfo": {"assetUID": "02:00:00:00:01:01", "ssid": "StudioWifi"},
            }
        ],
    }
    payload_2: dict[str, object] = {
        "policyRules": [],
        "networkConfig": payload_1["networkConfig"],
        "hosts": [
            {
                "mac": "02:00:00:00:AA:02",
                "staInfo": {"assetUID": "02:00:00:00:01:01", "ssid": "StudioWifi"},
            },
            {
                "mac": "02:00:00:00:AA:03",
                "staInfo": {"assetUID": "02:00:00:00:01:01", "ssid": "StudioWifi"},
            },
        ],
    }
    # Reload payload: AA:02 is still in hosts (off Wi-Fi), AA:03 is gone from hosts.
    payload_3: dict[str, object] = {
        "policyRules": [],
        "networkConfig": payload_1["networkConfig"],
        "hosts": [{"mac": "02:00:00:00:AA:02"}],
    }

    with (
        patch(
            "custom_components.firewalla_local.managers.host_manager.dt_util.utcnow",
            return_value=_PATCHED_NOW,
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.async_get_runtime_init_payload",
            new=AsyncMock(side_effect=[payload_1, payload_2, payload_3, payload_3]),
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.build_runtime_snapshot",
            side_effect=[
                _snapshot_with_hosts(host_picked, host_initial),
                _snapshot_with_hosts(host_picked, host_initial, host_dynamic),
                _snapshot_with_hosts(host_initial),
                _snapshot_with_hosts(host_initial),
            ],
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        registry = er.async_get(hass)
        assert (
            registry.async_get_entity_id(
                "device_tracker",
                DOMAIN,
                f"{entry.entry_id}_02:00:00:00:AA:03_device_tracker",
            )
            is None
        )

        # Refresh adds AA:03 dynamically without reload.
        await entry.runtime_data.coordinator.async_refresh()
        await hass.async_block_till_done()

        dynamic_entity_id = registry.async_get_entity_id(
            "device_tracker",
            DOMAIN,
            f"{entry.entry_id}_02:00:00:00:AA:03_device_tracker",
        )
        assert dynamic_entity_id is not None
        dynamic_state = hass.states.get(dynamic_entity_id)
        assert dynamic_state is not None and dynamic_state.state == STATE_HOME

        # Reload with AA:02 still in hosts (off Wi-Fi) and AA:03 gone from hosts,
        # and picked AA:01 missing from hosts.
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()

        # AA:01 (picked) kept; AA:02 (auto, in hosts) kept and not_home; AA:03 removed.
        picked_id = registry.async_get_entity_id(
            "device_tracker",
            DOMAIN,
            f"{entry.entry_id}_02:00:00:00:AA:01_device_tracker",
        )
        kept_auto_id = registry.async_get_entity_id(
            "device_tracker",
            DOMAIN,
            f"{entry.entry_id}_02:00:00:00:AA:02_device_tracker",
        )
        assert picked_id is not None
        assert kept_auto_id is not None
        kept_auto_state = hass.states.get(kept_auto_id)
        assert kept_auto_state is not None and kept_auto_state.state == STATE_NOT_HOME
        assert (
            registry.async_get_entity_id(
                "device_tracker",
                DOMAIN,
                f"{entry.entry_id}_02:00:00:00:AA:03_device_tracker",
            )
            is None
        )

        # Turning option OFF removes all auto trackers on reload, keeps picked ones.
        hass.config_entries.async_update_entry(
            entry,
            options={
                CONF_DEVICE_TRACKERS: ["02:00:00:00:AA:01"],
                CONF_DEVICE_TRACKER_AWAY_WINDOW: 15,
                CONF_WIFI_CLIENT_TRACKERS: False,
            },
        )
        await hass.async_block_till_done()

        assert (
            registry.async_get_entity_id(
                "device_tracker",
                DOMAIN,
                f"{entry.entry_id}_02:00:00:00:AA:01_device_tracker",
            )
            is not None
        )
        assert (
            registry.async_get_entity_id(
                "device_tracker",
                DOMAIN,
                f"{entry.entry_id}_02:00:00:00:AA:02_device_tracker",
            )
            is None
        )


@pytest.mark.skipif(
    _SINGLE_ENTRY_DEVICE_MODEL,
    reason=(
        "Multi-entry foreign device unlinking only applies when DeviceEntry "
        "supports multiple config entries (HA < 2026.10)"
    ),
)
async def test_auto_tracker_removal_unlinks_foreign_device_only_when_empty(
    hass: HomeAssistant,
) -> None:
    """Test D2: unlinking foreign devices when auto trackers are removed."""
    foreign_entry = MockConfigEntry(domain="esphome", unique_id="foreign-client")
    foreign_entry.add_to_hass(hass)
    device_registry = dr.async_get(hass)
    foreign_empty_device = device_registry.async_get_or_create(
        config_entry_id=foreign_entry.entry_id,
        identifiers={("esphome", "phone-2")},
        connections={(dr.CONNECTION_NETWORK_MAC, "02:00:00:00:aa:02")},
        name="Foreign Phone",
    )
    foreign_shared_device = device_registry.async_get_or_create(
        config_entry_id=foreign_entry.entry_id,
        identifiers={("esphome", "tablet-3")},
        connections={(dr.CONNECTION_NETWORK_MAC, "02:00:00:00:aa:03")},
        name="Foreign Tablet",
    )

    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="license-123",
        title="Firewalla (192.0.2.1)",
        data={
            CONF_LICENSE: "license-123",
            CONF_HOST: "192.0.2.1",
            CONF_GID: "gid-123",
            CONF_EID: "eid-123",
            CONF_AID: "aid-123",
            CONF_SYMMETRIC_KEY: "symmetric-key",
        },
        options={
            CONF_DEVICE_TRACKERS: ["02:00:00:00:AA:01"],
            CONF_DEVICE_TRACKER_AWAY_WINDOW: 15,
            CONF_WIFI_CLIENT_TRACKERS: True,
        },
    )
    entry.add_to_hass(hass)

    hosts = tuple(
        FirewallaHostRuntime(
            mac=mac,
            host_name=name,
            ip_address=ip,
            group_name=None,
            network_name="LAN",
            connection_type=None,
            last_active=1774285600.0,
            download_bytes=None,
            upload_bytes=None,
            stale=False,
        )
        for mac, name, ip in (
            ("02:00:00:00:AA:01", "Picked Phone", "192.0.2.11"),
            ("02:00:00:00:AA:02", "Auto Phone", "192.0.2.12"),
            ("02:00:00:00:AA:03", "Auto Tablet", "192.0.2.13"),
        )
    )
    payload: dict[str, object] = {
        "policyRules": [],
        "networkConfig": {
            "apc": {
                "assets": {
                    "02:00:00:00:01:01": {
                        "model": "fwap-D",
                        "sysConfig": {"name": "Lab AP"},
                    }
                }
            }
        },
        "hosts": [
            {
                "mac": "02:00:00:00:AA:02",
                "staInfo": {"assetUID": "02:00:00:00:01:01", "ssid": "StudioWifi"},
            },
            {
                "mac": "02:00:00:00:AA:03",
                "staInfo": {"assetUID": "02:00:00:00:01:01", "ssid": "StudioWifi"},
            },
        ],
    }

    with (
        patch(
            "custom_components.firewalla_local.managers.host_manager.dt_util.utcnow",
            return_value=_PATCHED_NOW,
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.async_get_runtime_init_payload",
            new=AsyncMock(return_value=payload),
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.build_runtime_snapshot",
            return_value=_snapshot_with_hosts(*hosts),
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        entity_registry = er.async_get(hass)
        # Attach an extra entity from this Firewalla entry onto foreign_shared_device
        # so removing the auto tracker leaves one entry entity remaining.
        entity_registry.async_get_or_create(
            "sensor",
            DOMAIN,
            f"{entry.entry_id}_extra_on_shared",
            config_entry=entry,
            device_id=foreign_shared_device.id,
        )

        # Confirm both foreign devices are linked to this entry before reconcile.
        assert entry.entry_id in (
            device_registry.async_get(foreign_empty_device.id).config_entries
        )
        assert entry.entry_id in (
            device_registry.async_get(foreign_shared_device.id).config_entries
        )

        # Disable Wi-Fi trackers so reload removes both auto trackers.
        hass.config_entries.async_update_entry(
            entry,
            options={
                CONF_DEVICE_TRACKERS: ["02:00:00:00:AA:01"],
                CONF_DEVICE_TRACKER_AWAY_WINDOW: 15,
                CONF_WIFI_CLIENT_TRACKERS: False,
            },
        )
        await hass.async_block_till_done()

        # foreign_empty_device keeps its foreign entry, loses Firewalla entry,
        # and is not deleted.
        after_empty = device_registry.async_get(foreign_empty_device.id)
        assert after_empty is not None
        assert foreign_entry.entry_id in after_empty.config_entries
        assert entry.entry_id not in after_empty.config_entries

        # foreign_shared_device still has a Firewalla entity, so it stays linked.
        after_shared = device_registry.async_get(foreign_shared_device.id)
        assert after_shared is not None
        assert foreign_entry.entry_id in after_shared.config_entries
        assert entry.entry_id in after_shared.config_entries

        # Host-gone case: re-attach a tracker onto foreign_empty_device and
        # reconcile with the host absent -> unlinks again.
        host_gone_tracker = entity_registry.async_get_or_create(
            "device_tracker",
            DOMAIN,
            f"{entry.entry_id}_02:00:00:00:AA:02_device_tracker",
            config_entry=entry,
            device_id=foreign_empty_device.id,
        )
        device_registry.async_update_device(
            foreign_empty_device.id, add_config_entry_id=entry.entry_id
        )
        im = entry.runtime_data.integration_manager
        await im.async_reconcile_device_tracker_entities(
            ("02:00:00:00:AA:01",),
            wifi_client_trackers_enabled=True,
            known_host_macs=frozenset({"02:00:00:00:aa:01"}),
        )
        assert entity_registry.async_get(host_gone_tracker.entity_id) is None
        after_host_gone = device_registry.async_get(foreign_empty_device.id)
        assert after_host_gone is not None
        assert foreign_entry.entry_id in after_host_gone.config_entries
        assert entry.entry_id not in after_host_gone.config_entries

        # Primary, AP, and tracked-client devices are never unlinked even if a
        # tracker is removed.
        primary_device = async_get_entry_device(
            device_registry, im.build_primary_device_identifier(), entry.entry_id
        )
        ap_device = async_get_entry_device(
            device_registry,
            im.build_ap_device_identifier("02:00:00:00:01:01"),
            entry.entry_id,
        )
        picked_device = _tracked_client_device(hass, entry, "02:00:00:00:AA:01")
        assert primary_device is not None
        assert ap_device is not None
        assert picked_device is not None

        synthetic_primary_tracker = entity_registry.async_get_or_create(
            "device_tracker",
            DOMAIN,
            f"{entry.entry_id}_02:00:00:00:AA:99_device_tracker",
            config_entry=entry,
            device_id=primary_device.id,
        )
        synthetic_ap_tracker = entity_registry.async_get_or_create(
            "device_tracker",
            DOMAIN,
            f"{entry.entry_id}_02:00:00:00:AA:98_device_tracker",
            config_entry=entry,
            device_id=ap_device.id,
        )
        synthetic_picked_tracker = entity_registry.async_get_or_create(
            "device_tracker",
            DOMAIN,
            f"{entry.entry_id}_02:00:00:00:AA:97_device_tracker",
            config_entry=entry,
            device_id=picked_device.id,
        )
        # Also test bare entry-owned AP and tracked-client devices with no
        # remaining entities so _is_entry_owned_identifiers alone guards them.
        bare_owned_ap = device_registry.async_get_or_create(
            config_entry_id=entry.entry_id,
            identifiers={im.build_ap_device_identifier("02:00:00:00:01:99")},
            name="Bare AP",
        )
        bare_owned_tracked = device_registry.async_get_or_create(
            config_entry_id=entry.entry_id,
            identifiers={
                im.build_tracked_client_device_identifier("02:00:00:00:AA:96")
            },
            name="Bare Tracked",
        )
        bare_ap_tracker = entity_registry.async_get_or_create(
            "device_tracker",
            DOMAIN,
            f"{entry.entry_id}_02:00:00:00:AA:95_device_tracker",
            config_entry=entry,
            device_id=bare_owned_ap.id,
        )
        bare_tracked_tracker = entity_registry.async_get_or_create(
            "device_tracker",
            DOMAIN,
            f"{entry.entry_id}_02:00:00:00:AA:96_device_tracker",
            config_entry=entry,
            device_id=bare_owned_tracked.id,
        )
        await im.async_reconcile_device_tracker_entities(
            ("02:00:00:00:AA:01",),
            wifi_client_trackers_enabled=False,
            known_host_macs=frozenset(),
        )
        assert entity_registry.async_get(synthetic_primary_tracker.entity_id) is None
        assert entity_registry.async_get(synthetic_ap_tracker.entity_id) is None
        assert entity_registry.async_get(synthetic_picked_tracker.entity_id) is None
        assert entity_registry.async_get(bare_ap_tracker.entity_id) is None
        assert entity_registry.async_get(bare_tracked_tracker.entity_id) is None
        primary_after = device_registry.async_get(primary_device.id)
        assert primary_after is not None
        assert entry.entry_id in primary_after.config_entries
        assert entry.entry_id in device_registry.async_get(ap_device.id).config_entries
        assert (
            entry.entry_id in device_registry.async_get(picked_device.id).config_entries
        )
        assert (
            entry.entry_id in device_registry.async_get(bare_owned_ap.id).config_entries
        )
        assert (
            entry.entry_id
            in device_registry.async_get(bare_owned_tracked.id).config_entries
        )


async def test_auto_tracker_removal_deletes_sole_owner_device(
    hass: HomeAssistant,
) -> None:
    """Test D2r: removing an auto tracker deletes a sole-owner MAC-only device."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="license-123",
        title="Firewalla (192.0.2.1)",
        data={
            CONF_LICENSE: "license-123",
            CONF_HOST: "192.0.2.1",
            CONF_GID: "gid-123",
            CONF_EID: "eid-123",
            CONF_AID: "aid-123",
            CONF_SYMMETRIC_KEY: "symmetric-key",
        },
        options={
            CONF_DEVICE_TRACKERS: [],
            CONF_DEVICE_TRACKER_AWAY_WINDOW: 15,
            CONF_WIFI_CLIENT_TRACKERS: True,
        },
    )
    entry.add_to_hass(hass)

    device_registry = dr.async_get(hass)
    sole_empty_device = device_registry.async_get_or_create(
        config_entry_id=entry.entry_id,
        connections={(dr.CONNECTION_NETWORK_MAC, "02:00:00:00:aa:02")},
        name="Sole Auto Phone",
    )
    sole_kept_device = device_registry.async_get_or_create(
        config_entry_id=entry.entry_id,
        connections={(dr.CONNECTION_NETWORK_MAC, "02:00:00:00:aa:03")},
        name="Sole Shared Tablet",
    )

    hosts = tuple(
        FirewallaHostRuntime(
            mac=mac,
            host_name=name,
            ip_address=ip,
            group_name=None,
            network_name="LAN",
            connection_type=None,
            last_active=1774285600.0,
            download_bytes=None,
            upload_bytes=None,
            stale=False,
        )
        for mac, name, ip in (
            ("02:00:00:00:AA:02", "Auto Phone", "192.0.2.12"),
            ("02:00:00:00:AA:03", "Auto Tablet", "192.0.2.13"),
        )
    )
    payload: dict[str, object] = {
        "policyRules": [],
        "networkConfig": {
            "apc": {
                "assets": {
                    "02:00:00:00:01:01": {
                        "model": "fwap-D",
                        "sysConfig": {"name": "Lab AP"},
                    }
                }
            }
        },
        "hosts": [
            {
                "mac": "02:00:00:00:AA:02",
                "staInfo": {"assetUID": "02:00:00:00:01:01", "ssid": "StudioWifi"},
            },
            {
                "mac": "02:00:00:00:AA:03",
                "staInfo": {"assetUID": "02:00:00:00:01:01", "ssid": "StudioWifi"},
            },
        ],
    }

    with (
        patch(
            "custom_components.firewalla_local.managers.host_manager.dt_util.utcnow",
            return_value=_PATCHED_NOW,
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.async_get_runtime_init_payload",
            new=AsyncMock(return_value=payload),
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.build_runtime_snapshot",
            return_value=_snapshot_with_hosts(*hosts),
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        entity_registry = er.async_get(hass)
        # Keep one extra Firewalla entity on sole_kept_device so removing its
        # auto tracker must leave both the entity link and the device intact.
        entity_registry.async_get_or_create(
            "sensor",
            DOMAIN,
            f"{entry.entry_id}_extra_on_sole_kept",
            config_entry=entry,
            device_id=sole_kept_device.id,
        )

        # Turn off automatic Wi-Fi trackers so both trackers are removed on reload.
        hass.config_entries.async_update_entry(
            entry,
            options={
                CONF_DEVICE_TRACKERS: [],
                CONF_DEVICE_TRACKER_AWAY_WINDOW: 15,
                CONF_WIFI_CLIENT_TRACKERS: False,
            },
        )
        await hass.async_block_till_done()

        # Sole-owner device with no remaining entities is deleted.
        assert device_registry.async_get(sole_empty_device.id) is None

        # Sole-owner device with a remaining Firewalla entity stays intact.
        kept_after = device_registry.async_get(sole_kept_device.id)
        assert kept_after is not None
        assert device_belongs_to_entry(kept_after, entry.entry_id)

        # Host-gone case on a sole-owner MAC-only device also deletes it.
        sole_host_gone_device = device_registry.async_get_or_create(
            config_entry_id=entry.entry_id,
            connections={(dr.CONNECTION_NETWORK_MAC, "02:00:00:00:aa:04")},
            name="Sole Host Gone",
        )
        host_gone_tracker = entity_registry.async_get_or_create(
            "device_tracker",
            DOMAIN,
            f"{entry.entry_id}_02:00:00:00:AA:04_device_tracker",
            config_entry=entry,
            device_id=sole_host_gone_device.id,
        )
        im = entry.runtime_data.integration_manager
        await im.async_reconcile_device_tracker_entities(
            (),
            wifi_client_trackers_enabled=True,
            known_host_macs=frozenset({"02:00:00:00:aa:01"}),
        )
        assert entity_registry.async_get(host_gone_tracker.entity_id) is None
        assert device_registry.async_get(sole_host_gone_device.id) is None


async def test_unpicking_wifi_client_preserves_tracker_entity_id(
    hass: HomeAssistant,
) -> None:
    """Regression guard (D3r): unpicking a Wi-Fi client keeps its custom entity ID.

    Relies on Home Assistant restoring the entity ID from ``deleted_entities``
    when the automatic Wi-Fi tracker is re-added after device pruning, not on
    integration detach code.
    """
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="license-123",
        title="Firewalla (192.0.2.1)",
        data={
            CONF_LICENSE: "license-123",
            CONF_HOST: "192.0.2.1",
            CONF_GID: "gid-123",
            CONF_EID: "eid-123",
            CONF_AID: "aid-123",
            CONF_SYMMETRIC_KEY: "symmetric-key",
        },
        options={
            CONF_DEVICE_TRACKERS: ["02:00:00:00:AA:01"],
            CONF_DEVICE_TRACKER_AWAY_WINDOW: 15,
            CONF_WIFI_CLIENT_TRACKERS: True,
        },
    )
    entry.add_to_hass(hass)

    host_wifi = FirewallaHostRuntime(
        mac="02:00:00:00:AA:01",
        host_name="Picked Wifi Phone",
        ip_address="192.0.2.11",
        group_name=None,
        network_name="LAN",
        connection_type="phone",
        last_active=1774285600.0,
        download_bytes=None,
        upload_bytes=None,
        stale=False,
    )
    payload: dict[str, object] = {
        "policyRules": [],
        "networkConfig": {
            "apc": {
                "assets": {
                    "02:00:00:00:01:01": {
                        "model": "fwap-D",
                        "sysConfig": {"name": "Lab AP"},
                    }
                }
            }
        },
        "hosts": [
            {
                "mac": "02:00:00:00:AA:01",
                "staInfo": {
                    "assetUID": "02:00:00:00:01:01",
                    "bssid": "02:00:00:00:01:11",
                    "ssid": "StudioWifi",
                    "band": "5g",
                },
            }
        ],
    }

    with (
        patch(
            "custom_components.firewalla_local.managers.host_manager.dt_util.utcnow",
            return_value=_PATCHED_NOW,
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.async_get_runtime_init_payload",
            new=AsyncMock(return_value=payload),
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.build_runtime_snapshot",
            return_value=_snapshot_with_hosts(host_wifi),
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        entity_registry = er.async_get(hass)
        unique_id = f"{entry.entry_id}_02:00:00:00:AA:01_device_tracker"
        original_entity_id = entity_registry.async_get_entity_id(
            "device_tracker", DOMAIN, unique_id
        )
        assert original_entity_id is not None

        # Customize entity_id so survival of the exact registry entry is unmistakable.
        custom_entity_id = "device_tracker.custom_picked_wifi_phone"
        entity_registry.async_update_entity(
            original_entity_id, new_entity_id=custom_entity_id
        )
        assert _tracked_client_device(hass, entry, "02:00:00:00:AA:01") is not None

        # Unpick AA:01 while Wi-Fi trackers remain enabled and AA:01 is on Wi-Fi.
        hass.config_entries.async_update_entry(
            entry,
            options={
                CONF_DEVICE_TRACKERS: [],
                CONF_DEVICE_TRACKER_AWAY_WINDOW: 15,
                CONF_WIFI_CLIENT_TRACKERS: True,
            },
        )
        await hass.async_block_till_done()

        # Tracked-client device is pruned; HA restores custom entity_id from
        # deleted_entities when the automatic Wi-Fi tracker is added.
        assert _tracked_client_device(hass, entry, "02:00:00:00:AA:01") is None
        survived_id = entity_registry.async_get_entity_id(
            "device_tracker", DOMAIN, unique_id
        )
        assert survived_id == custom_entity_id
        survived_entry = entity_registry.async_get(custom_entity_id)
        assert survived_entry is not None
        assert survived_entry.device_id is None

        state = hass.states.get(custom_entity_id)
        assert state is not None
        assert state.state == STATE_HOME
        assert state.attributes[ATTR_DEVICE_TRACKER_SSID] == "StudioWifi"


async def test_device_registry_lifecycle_emits_no_deprecation_reports(
    hass: HomeAssistant,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Verify D4: registry lifecycle paths emit no frame deprecation reports."""
    from homeassistant.helpers import frame as ha_frame

    from custom_components.firewalla_local.device_tracker import FirewallaDeviceTracker

    device_registry = dr.async_get(hass)
    foreign_entry = MockConfigEntry(domain="upnp", unique_id="foreign-ap-owner")
    foreign_entry.add_to_hass(hass)
    device_registry.async_get_or_create(
        config_entry_id=foreign_entry.entry_id,
        identifiers={("upnp", "foreign-ap-colliding")},
        connections={(dr.CONNECTION_NETWORK_MAC, "02:00:00:00:01:02")},
        name="Foreign AP",
    )

    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="license-123",
        title="Firewalla (192.0.2.1)",
        data={
            CONF_LICENSE: "license-123",
            CONF_HOST: "192.0.2.1",
            CONF_GID: "gid-123",
            CONF_EID: "eid-123",
            CONF_AID: "aid-123",
            CONF_SYMMETRIC_KEY: "symmetric-key",
        },
        options={
            CONF_DEVICE_TRACKERS: ["02:00:00:00:AA:01"],
            CONF_DEVICE_TRACKER_AWAY_WINDOW: 15,
            CONF_WIFI_CLIENT_TRACKERS: True,
        },
    )
    entry.add_to_hass(hass)

    host_picked = FirewallaHostRuntime(
        mac="02:00:00:00:AA:01",
        host_name="Picked Phone",
        ip_address="192.0.2.11",
        group_name=None,
        network_name="LAN",
        connection_type="phone",
        last_active=1774285600.0,
        download_bytes=None,
        upload_bytes=None,
        stale=False,
    )
    host_auto = FirewallaHostRuntime(
        mac="02:00:00:00:AA:02",
        host_name="Auto Phone",
        ip_address="192.0.2.12",
        group_name=None,
        network_name="LAN",
        connection_type="phone",
        last_active=1774285600.0,
        download_bytes=None,
        upload_bytes=None,
        stale=False,
    )
    payload_initial: dict[str, object] = {
        "policyRules": [],
        "networkConfig": {
            "apc": {
                "assets": {
                    "02:00:00:00:01:01": {
                        "model": "fwap-D",
                        "sysConfig": {"name": "Lab AP"},
                    },
                    "02:00:00:00:01:02": {
                        "model": "fwap-D",
                        "sysConfig": {"name": "Colliding AP"},
                    },
                }
            }
        },
        "hosts": [
            {
                "mac": "02:00:00:00:AA:02",
                "staInfo": {"assetUID": "02:00:00:00:01:01", "ssid": "StudioWifi"},
            }
        ],
    }
    payload_after_prune: dict[str, object] = {
        "policyRules": [],
        "networkConfig": {
            "apc": {
                "assets": {
                    "02:00:00:00:01:01": {
                        "model": "fwap-D",
                        "sysConfig": {"name": "Lab AP"},
                    }
                }
            }
        },
        "hosts": [{"mac": "02:00:00:00:AA:01"}],
    }

    real_report_usage = ha_frame.report_usage
    frame_reports: list[str] = []

    def _recording_report_usage(*args: object, **kwargs: object) -> None:
        what = str(args[0] if args else kwargs.get("what", ""))
        frame_reports.append(what)
        real_report_usage(*args, **kwargs)  # type: ignore[arg-type]

    with (
        caplog.at_level("WARNING", logger="homeassistant.helpers.frame"),
        patch(
            "homeassistant.helpers.frame.report_usage",
            side_effect=_recording_report_usage,
        ),
        patch(
            "custom_components.firewalla_local.managers.host_manager.dt_util.utcnow",
            return_value=_PATCHED_NOW,
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.async_get_runtime_init_payload",
            new=AsyncMock(side_effect=[payload_initial, payload_after_prune]),
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.build_runtime_snapshot",
            side_effect=[
                _snapshot_with_hosts(host_picked, host_auto),
                _snapshot_with_hosts(host_picked),
            ],
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        # Exercise FirewallaDeviceTracker.find_device_entry on an auto tracker.
        auto_tracker = FirewallaDeviceTracker(entry, "02:00:00:00:AA:02")
        auto_tracker.hass = hass
        assert auto_tracker.find_device_entry() is None

        # Create a sole-owner MAC-only device and an auto-tracker on it so
        # reconciliation exercises device_belongs_to_entry + async_remove_entry_device.
        sole_device = device_registry.async_get_or_create(
            config_entry_id=entry.entry_id,
            connections={(dr.CONNECTION_NETWORK_MAC, "02:00:00:00:aa:09")},
            name="Sole Temp Client",
        )
        entity_registry = er.async_get(hass)
        entity_registry.async_get_or_create(
            "device_tracker",
            DOMAIN,
            f"{entry.entry_id}_02:00:00:00:AA:09_device_tracker",
            config_entry=entry,
            device_id=sole_device.id,
        )

        # Unpick AA:01 and disable Wi-Fi trackers so reload prunes the removed AP,
        # the unpicked tracked-client device, and the sole-owner auto-tracker device.
        hass.config_entries.async_update_entry(
            entry,
            options={
                CONF_DEVICE_TRACKERS: [],
                CONF_DEVICE_TRACKER_AWAY_WINDOW: 15,
                CONF_WIFI_CLIENT_TRACKERS: False,
            },
        )
        await hass.async_block_till_done()

    assert device_registry.async_get(sole_device.id) is None
    assert [r for r in caplog.records if r.name == "homeassistant.helpers.frame"] == []
    assert frame_reports == []


def test_device_registry_helpers_feature_detection_both_models(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify D4 helpers support both multi-entry and single-entry models."""
    from custom_components.firewalla_local.helpers import (
        device_registry as dr_helpers,
    )

    connection = (dr.CONNECTION_NETWORK_MAC, "02:00:00:00:aa:01")
    single_dev = SimpleNamespace(
        id="dev-1",
        config_entry_id="entry-1",
        config_entries={"entry-other"},
    )
    multi_dev = SimpleNamespace(
        id="dev-2",
        config_entries={"entry-1", "entry-2"},
    )

    # Single-entry model checks config_entry_id without reading config_entries.
    assert device_belongs_to_entry(single_dev, "entry-1") is True
    assert device_belongs_to_entry(single_dev, "entry-other") is False
    # Multi-entry fallback checks config_entries.
    assert device_belongs_to_entry(multi_dev, "entry-1") is True
    assert device_belongs_to_entry(multi_dev, "entry-3") is False

    # 2026.10+ registry path: async_get_device_by_connection & async_get_devices.
    single_reg = MagicMock(
        spec=[
            "async_get_device_by_connection",
            "async_get_devices",
            "async_remove_device",
        ]
    )
    single_reg.async_get_device_by_connection.return_value = single_dev
    single_reg.async_get_devices.return_value = [single_dev, multi_dev]
    assert (
        async_get_entry_device_by_connection(single_reg, connection, "entry-1")
        is single_dev
    )
    single_reg.async_get_device_by_connection.assert_called_once_with(
        connection, "entry-1"
    )
    assert (
        find_other_device_with_connection(single_reg, connection, "dev-1") is multi_dev
    )
    single_reg.async_get_devices.assert_called_once_with(connections={connection})

    # 2026.2 fallback path: async_get_device(connections=...).
    multi_reg = MagicMock(spec=["async_get_device", "async_update_device"])
    multi_reg.async_get_device.return_value = multi_dev
    assert (
        async_get_entry_device_by_connection(multi_reg, connection, "entry-1")
        is multi_dev
    )
    multi_reg.async_get_device.assert_called_once_with(connections={connection})
    assert (
        find_other_device_with_connection(multi_reg, connection, "dev-1") is multi_dev
    )
    assert find_other_device_with_connection(multi_reg, connection, "dev-2") is None

    # async_remove_entry_device & entry-scoped find_other_device_with_connection:
    # single-entry vs multi-entry DeviceEntry shape.
    monkeypatch.setattr(
        dr_helpers.dr,
        "DeviceEntry",
        type("SingleEntryDevice", (), {"config_entry_id": None}),
    )
    async_remove_entry_device(single_reg, "dev-1", "entry-1")
    single_reg.async_remove_device.assert_called_once_with("dev-1")

    # Single-entry with config_entry_id ignores other entries' devices.
    single_reg.async_get_device_by_connection.reset_mock()
    single_reg.async_get_device_by_connection.return_value = None
    assert (
        find_other_device_with_connection(
            single_reg, connection, "dev-1", config_entry_id="entry-1"
        )
        is None
    )
    single_reg.async_get_device_by_connection.assert_called_once_with(
        connection, "entry-1"
    )
    same_entry_other = SimpleNamespace(id="dev-3", config_entry_id="entry-1")
    single_reg.async_get_device_by_connection.return_value = same_entry_other
    assert (
        find_other_device_with_connection(
            single_reg, connection, "dev-1", config_entry_id="entry-1"
        )
        is same_entry_other
    )
    assert (
        find_other_device_with_connection(
            single_reg, connection, "dev-3", config_entry_id="entry-1"
        )
        is None
    )

    monkeypatch.setattr(
        dr_helpers.dr,
        "DeviceEntry",
        type("MultiEntryDevice", (), {"config_entries": set()}),
    )
    async_remove_entry_device(multi_reg, "dev-2", "entry-1")
    multi_reg.async_update_device.assert_called_once_with(
        "dev-2", remove_config_entry_id="entry-1"
    )
    # Multi-entry with config_entry_id still checks across all entries.
    assert (
        find_other_device_with_connection(
            multi_reg, connection, "dev-1", config_entry_id="entry-1"
        )
        is multi_dev
    )


def test_device_registry_helpers_entry_filtered_lookup_2026_8(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify D2: the 2026.8-2026.9 entry-filtered lookup path per entry.

    Core 2026.8 added ``async_get_device_by_identifier`` /
    ``async_get_device_by_connection`` (entry-filtered) while the device model
    stayed multi-entry until 2026.10. A fake registry with the 2026.8 method
    signatures and the pre-2026.10 device model must return the device for the
    right entry and None for another entry's device.
    """
    from custom_components.firewalla_local.helpers import (
        device_registry as dr_helpers,
    )

    # Pre-2026.10 device model: DeviceEntry has no ``config_entry_id``.
    monkeypatch.setattr(
        dr_helpers.dr,
        "DeviceEntry",
        type("MultiEntryDevice", (), {"config_entries": set()}),
    )

    identifier = (DOMAIN, "license-123_tracked_client_02:00:00:00:aa:01")
    connection = (dr.CONNECTION_NETWORK_MAC, "02:00:00:00:aa:01")
    own_device = SimpleNamespace(
        id="dev-own",
        identifiers={identifier},
        connections={connection},
        config_entries={"entry-1"},
    )
    other_device = SimpleNamespace(
        id="dev-other",
        identifiers={identifier},
        connections={connection},
        config_entries={"entry-9"},
    )

    class _EntryFilteredRegistry:
        """Fake 2026.8 registry: new methods filter by value and entry."""

        def __init__(self, devices: list[SimpleNamespace]) -> None:
            self._devices = devices

        def async_get_device_by_identifier(
            self, wanted: tuple[str, str], config_entry_id: str
        ) -> SimpleNamespace | None:
            """Return the device with ``wanted`` owned by ``config_entry_id``."""
            for device in self._devices:
                if (
                    wanted in device.identifiers
                    and config_entry_id in device.config_entries
                ):
                    return device
            return None

        def async_get_device_by_connection(
            self, wanted: tuple[str, str], config_entry_id: str
        ) -> SimpleNamespace | None:
            """Return the device with ``wanted`` owned by ``config_entry_id``."""
            for device in self._devices:
                if (
                    wanted in device.connections
                    and config_entry_id in device.config_entries
                ):
                    return device
            return None

    both_entries = _EntryFilteredRegistry([own_device, other_device])
    assert (
        async_get_entry_device(both_entries, identifier, "entry-1")  # type: ignore[arg-type]
        is own_device
    )
    assert (
        async_get_entry_device(both_entries, identifier, "entry-9")  # type: ignore[arg-type]
        is other_device
    )
    assert (
        async_get_entry_device_by_connection(both_entries, connection, "entry-1")  # type: ignore[arg-type]
        is own_device
    )
    # Another entry's device is invisible to this entry: with only the
    # foreign device present, the lookup returns None.
    assert (
        async_get_entry_device_by_connection(
            _EntryFilteredRegistry([other_device]),  # type: ignore[arg-type]
            connection,
            "entry-1",
        )
        is None
    )


async def test_auto_tracker_empty_inventory_keeps_trackers_and_option_off_removes(
    hass: HomeAssistant,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Verify D1: empty inventory keeps auto trackers/devices; option off removes."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="license-123",
        title="Firewalla (192.0.2.1)",
        data={
            CONF_LICENSE: "license-123",
            CONF_HOST: "192.0.2.1",
            CONF_GID: "gid-123",
            CONF_EID: "eid-123",
            CONF_AID: "aid-123",
            CONF_SYMMETRIC_KEY: "symmetric-key",
        },
        options={
            CONF_DEVICE_TRACKERS: ["02:00:00:00:AA:01"],
            CONF_DEVICE_TRACKER_AWAY_WINDOW: 15,
            CONF_WIFI_CLIENT_TRACKERS: True,
        },
    )
    entry.add_to_hass(hass)

    host_picked = FirewallaHostRuntime(
        mac="02:00:00:00:AA:01",
        host_name="Picked Phone",
        ip_address="192.0.2.11",
        group_name=None,
        network_name="LAN",
        connection_type="phone",
        last_active=1774285600.0,
        download_bytes=None,
        upload_bytes=None,
        stale=False,
    )
    payload: dict[str, object] = {
        "policyRules": [],
        "networkConfig": {},
        "hosts": [],
    }

    with (
        patch(
            "custom_components.firewalla_local.managers.host_manager.dt_util.utcnow",
            return_value=_PATCHED_NOW,
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.async_get_runtime_init_payload",
            new=AsyncMock(return_value=payload),
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.build_runtime_snapshot",
            return_value=_snapshot_with_hosts(host_picked),
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        device_registry = dr.async_get(hass)
        entity_registry = er.async_get(hass)
        auto_devices = []
        auto_trackers = []
        for idx, mac in enumerate(("02:00:00:00:AA:02", "02:00:00:00:AA:03"), start=1):
            dev = device_registry.async_get_or_create(
                config_entry_id=entry.entry_id,
                connections={(dr.CONNECTION_NETWORK_MAC, mac.lower())},
                name=f"Auto Client {idx}",
            )
            tracker = entity_registry.async_get_or_create(
                "device_tracker",
                DOMAIN,
                f"{entry.entry_id}_{mac}_device_tracker",
                config_entry=entry,
                device_id=dev.id,
            )
            auto_devices.append(dev)
            auto_trackers.append(tracker)

        im = entry.runtime_data.integration_manager
        with caplog.at_level("DEBUG", logger="custom_components.firewalla_local"):
            caplog.clear()
            await im.async_reconcile_device_tracker_entities(
                ("02:00:00:00:AA:01",),
                wifi_client_trackers_enabled=True,
                known_host_macs=frozenset(),
            )

        skip_logs = [
            record
            for record in caplog.records
            if "host inventory is empty" in record.message
        ]
        assert len(skip_logs) == 1
        for tracker, dev in zip(auto_trackers, auto_devices, strict=True):
            assert entity_registry.async_get(tracker.entity_id) is not None
            assert device_registry.async_get(dev.id) is not None

        # Turning the option off removes all auto trackers and their devices
        # even when known_host_macs is empty.
        await im.async_reconcile_device_tracker_entities(
            ("02:00:00:00:AA:01",),
            wifi_client_trackers_enabled=False,
            known_host_macs=frozenset(),
        )
        for tracker, dev in zip(auto_trackers, auto_devices, strict=True):
            assert entity_registry.async_get(tracker.entity_id) is None
            assert device_registry.async_get(dev.id) is None
        assert (
            entity_registry.async_get_entity_id(
                "device_tracker",
                DOMAIN,
                f"{entry.entry_id}_02:00:00:00:AA:01_device_tracker",
            )
            is not None
        )


async def test_device_tracker_wired_switch_attributes_d3_d4_d2(
    hass: HomeAssistant,
) -> None:
    """Test D3/D4/D2 switch attributes on picked device trackers."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="license-123",
        title="Firewalla (192.0.2.1)",
        data={
            CONF_LICENSE: "license-123",
            CONF_HOST: "192.0.2.1",
            CONF_GID: "gid-123",
            CONF_EID: "eid-123",
            CONF_AID: "aid-123",
            CONF_SYMMETRIC_KEY: "symmetric-key",
        },
        options={
            CONF_DEVICE_TRACKERS: [
                "02:00:00:00:AA:01",
                "02:00:00:00:AA:02",
                "02:00:00:00:AA:03",
                "02:00:00:00:AA:04",
                "02:00:00:00:AA:05",
                "02:00:00:00:AA:06",
            ],
            CONF_DEVICE_TRACKER_AWAY_WINDOW: 15,
            CONF_WIFI_CLIENT_TRACKERS: False,
        },
    )
    entry.add_to_hass(hass)

    hosts = tuple(
        FirewallaHostRuntime(
            mac=mac,
            host_name=name,
            ip_address=ip,
            group_name=None,
            network_name="LAN",
            connection_type="wired",
            last_active=1774285600.0,
            download_bytes=None,
            upload_bytes=None,
            stale=False,
        )
        for mac, name, ip in (
            ("02:00:00:00:AA:01", "Switch Host", "192.0.2.11"),
            ("02:00:00:00:AA:02", "Box Host", "192.0.2.12"),
            ("02:00:00:00:AA:03", "AP Wired Host", "192.0.2.13"),
            ("02:00:00:00:AA:04", "Uplink Host", "192.0.2.14"),
            ("02:00:00:00:AA:05", "WiFi Host", "192.0.2.15"),
            ("02:00:00:00:AA:06", "No Port Host", "192.0.2.16"),
        )
    )
    apc_section: dict[str, object] = {
        "apc": {
            "assets": {
                "02:00:00:00:02:01": {
                    "model": "fwsw-B",
                    "sysConfig": {"name": "Core Switch"},
                },
                "02:00:00:00:01:01": {
                    "model": "fwap-D",
                    "sysConfig": {"name": "Lab AP"},
                },
            }
        }
    }
    payload_with_tree: dict[str, object] = {
        "policyRules": [],
        "networkConfig": apc_section,
        "hosts": [
            {
                "mac": "02:00:00:00:AA:05",
                "staInfo": {
                    "assetUID": "02:00:00:00:01:01",
                    "ssid": "StudioWifi",
                    "band": "5g",
                },
            }
        ],
        "switchTopology": {
            "info": {
                "tree": [
                    {
                        "type": "box",
                        "name": "Router Box",
                        "mac": "02:00:00:00:00:01",
                        "children": [
                            {
                                "type": "switch",
                                "name": "Switch Tree Name",
                                "mac": "02:00:00:00:02:01",
                                "parent_port": "eth3",
                                "child_port": "1",
                                "children": [
                                    {
                                        "type": "device",
                                        "name": "Switch Host",
                                        "mac": "02:00:00:00:AA:01",
                                        "connectionType": "wired",
                                        "parent_port": "2",
                                    },
                                    {
                                        "type": "device",
                                        "name": "Uplink Host",
                                        "mac": "02:00:00:00:AA:04",
                                        "connectionType": "wired",
                                        "parent_port": "1",
                                    },
                                    {
                                        "type": "device",
                                        "name": "WiFi Host",
                                        "mac": "02:00:00:00:AA:05",
                                        "connectionType": "wired",
                                        "parent_port": "3",
                                    },
                                    {
                                        "type": "device",
                                        "name": "No Port Host",
                                        "mac": "02:00:00:00:AA:06",
                                        "connectionType": "wired",
                                        "parent_port": "",
                                    },
                                ],
                            },
                            {
                                "type": "ap",
                                "name": "Lab AP",
                                "mac": "02:00:00:00:01:01",
                                "children": [
                                    {
                                        "type": "device",
                                        "name": "AP Wired Host",
                                        "mac": "02:00:00:00:AA:03",
                                        "connectionType": "wired",
                                        "parent_port": "eth0",
                                    }
                                ],
                            },
                            {
                                "type": "device",
                                "name": "Box Host",
                                "mac": "02:00:00:00:AA:02",
                                "connectionType": "wired",
                                "parent_port": "eth3",
                            },
                        ],
                    }
                ]
            }
        },
    }
    payload_missing_tree: dict[str, object] = {
        "policyRules": [],
        "networkConfig": apc_section,
        "hosts": payload_with_tree["hosts"],
    }

    with (
        patch(
            "custom_components.firewalla_local.managers.host_manager.dt_util.utcnow",
            return_value=_PATCHED_NOW,
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.async_get_runtime_init_payload",
            new=AsyncMock(
                side_effect=[
                    payload_with_tree,
                    payload_missing_tree,
                    payload_missing_tree,
                    payload_missing_tree,
                ]
            ),
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.build_runtime_snapshot",
            return_value=_snapshot_with_hosts(*hosts),
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        # Host behind switch gets all four keys.
        sw_state = _device_tracker_state_for_unique_suffix(
            hass, "_02:00:00:00:AA:01_device_tracker"
        )
        assert (
            sw_state.attributes[ATTR_DEVICE_TRACKER_SWITCH_MAC] == "02:00:00:00:02:01"
        )
        assert sw_state.attributes[ATTR_SWITCH_NAME] == "Core Switch"
        assert sw_state.attributes[ATTR_DEVICE_TRACKER_SWITCH_PORT] == 2
        assert sw_state.attributes[ATTR_DEVICE_TRACKER_IS_WIRED] is True

        # Empty parent_port omits switch_port (D14), keeps other 3 keys.
        no_port_state = _device_tracker_state_for_unique_suffix(
            hass, "_02:00:00:00:AA:06_device_tracker"
        )
        assert (
            no_port_state.attributes[ATTR_DEVICE_TRACKER_SWITCH_MAC]
            == "02:00:00:00:02:01"
        )
        assert no_port_state.attributes[ATTR_SWITCH_NAME] == "Core Switch"
        assert ATTR_DEVICE_TRACKER_SWITCH_PORT not in no_port_state.attributes
        assert no_port_state.attributes[ATTR_DEVICE_TRACKER_IS_WIRED] is True

        # Host under box, AP, or uplink port gets no switch_* keys and no is_wired.
        for suffix in (
            "_02:00:00:00:AA:02_device_tracker",
            "_02:00:00:00:AA:03_device_tracker",
            "_02:00:00:00:AA:04_device_tracker",
        ):
            state = _device_tracker_state_for_unique_suffix(hass, suffix)
            assert ATTR_DEVICE_TRACKER_SWITCH_MAC not in state.attributes
            assert ATTR_SWITCH_NAME not in state.attributes
            assert ATTR_DEVICE_TRACKER_SWITCH_PORT not in state.attributes
            assert ATTR_DEVICE_TRACKER_IS_WIRED not in state.attributes

        # Wi-Fi host keeps Wi-Fi attributes and no switch_* keys.
        wifi_state = _device_tracker_state_for_unique_suffix(
            hass, "_02:00:00:00:AA:05_device_tracker"
        )
        assert wifi_state.attributes[ATTR_DEVICE_TRACKER_AP_MAC] == "02:00:00:00:01:01"
        assert wifi_state.attributes[ATTR_DEVICE_TRACKER_IS_WIRED] is False
        assert ATTR_DEVICE_TRACKER_SWITCH_MAC not in wifi_state.attributes
        assert ATTR_SWITCH_NAME not in wifi_state.attributes
        assert ATTR_DEVICE_TRACKER_SWITCH_PORT not in wifi_state.attributes

        # D2: missing tree for 1st and 2nd poll retains switch_* attributes; 3rd drops.
        for _ in range(2):
            await entry.runtime_data.coordinator.async_refresh()
            await hass.async_block_till_done()
            retained = _device_tracker_state_for_unique_suffix(
                hass, "_02:00:00:00:AA:01_device_tracker"
            )
            assert (
                retained.attributes[ATTR_DEVICE_TRACKER_SWITCH_MAC]
                == "02:00:00:00:02:01"
            )

        await entry.runtime_data.coordinator.async_refresh()
        await hass.async_block_till_done()
        dropped = _device_tracker_state_for_unique_suffix(
            hass, "_02:00:00:00:AA:01_device_tracker"
        )
        assert ATTR_DEVICE_TRACKER_SWITCH_MAC not in dropped.attributes
        assert ATTR_SWITCH_NAME not in dropped.attributes
        assert ATTR_DEVICE_TRACKER_SWITCH_PORT not in dropped.attributes
        assert ATTR_DEVICE_TRACKER_IS_WIRED not in dropped.attributes


async def test_wired_client_trackers_creation_dedupe_presence_and_removal_d15(
    hass: HomeAssistant,
) -> None:
    """Test U1=B/D15 wired auto trackers: off, creation, presence, and removal."""
    # Entry with wired_client_trackers absent (defaults off) creates no auto trackers.
    entry_off = MockConfigEntry(
        domain=DOMAIN,
        unique_id="license-wired-off",
        title="Firewalla (192.0.2.1)",
        data={
            CONF_LICENSE: "license-wired-off",
            CONF_HOST: "192.0.2.1",
            CONF_GID: "gid-123",
            CONF_EID: "eid-123",
            CONF_AID: "aid-123",
            CONF_SYMMETRIC_KEY: "symmetric-key",
        },
        options={
            CONF_WIFI_CLIENT_TRACKERS: False,
        },
    )
    entry_off.add_to_hass(hass)

    host_sw = FirewallaHostRuntime(
        mac="02:00:00:00:AA:01",
        host_name="Switch Client",
        ip_address="192.0.2.11",
        group_name=None,
        network_name="LAN",
        connection_type=None,
        last_active=1774285600.0,
        download_bytes=None,
        upload_bytes=None,
        stale=False,
    )
    host_picked = FirewallaHostRuntime(
        mac="02:00:00:00:AA:02",
        host_name="Picked Switch Client",
        ip_address="192.0.2.12",
        group_name=None,
        network_name="LAN",
        connection_type=None,
        last_active=1774285600.0,
        download_bytes=None,
        upload_bytes=None,
        stale=False,
    )
    host_wifi = FirewallaHostRuntime(
        mac="02:00:00:00:AA:03",
        host_name="WiFi Client",
        ip_address="192.0.2.13",
        group_name=None,
        network_name="LAN",
        connection_type=None,
        last_active=1774285600.0,
        download_bytes=None,
        upload_bytes=None,
        stale=False,
    )
    host_box = FirewallaHostRuntime(
        mac="02:00:00:00:AA:04",
        host_name="Direct Box Client",
        ip_address="192.0.2.14",
        group_name=None,
        network_name="LAN",
        connection_type=None,
        last_active=1774285600.0,
        download_bytes=None,
        upload_bytes=None,
        stale=False,
    )
    host_dynamic_old = FirewallaHostRuntime(
        mac="02:00:00:00:AA:05",
        host_name="Dynamic Switch Away",
        ip_address="192.0.2.15",
        group_name=None,
        network_name="LAN",
        connection_type=None,
        # Far older than the 15-minute away window relative to _PATCHED_NOW.
        last_active=1700000000.0,
        download_bytes=None,
        upload_bytes=None,
        stale=False,
    )
    # AA:06 is intentionally omitted from hosts[] to verify unknown -> not_home (D15).

    apc_assets = {
        "02:00:00:00:02:01": {
            "model": "fwsw-B",
            "sysConfig": {"name": "Core Switch"},
        },
        "02:00:00:00:01:01": {
            "model": "fwap-D",
            "sysConfig": {"name": "Lab AP"},
        },
    }
    payload_1: dict[str, object] = {
        "policyRules": [],
        "networkConfig": {"apc": {"assets": apc_assets}},
        "hosts": [
            {
                "mac": "02:00:00:00:AA:03",
                "staInfo": {"assetUID": "02:00:00:00:01:01", "ssid": "StudioWifi"},
            }
        ],
        "switchTopology": {
            "info": {
                "tree": [
                    {
                        "type": "box",
                        "name": "Router Box",
                        "mac": "02:00:00:00:00:01",
                        "children": [
                            {
                                "type": "switch",
                                "name": "Core Switch",
                                "mac": "02:00:00:00:02:01",
                                "parent_port": "eth3",
                                "child_port": "1",
                                "children": [
                                    {
                                        "type": "device",
                                        "name": "Switch Client",
                                        "mac": "02:00:00:00:AA:01",
                                        "connectionType": "wired",
                                        "parent_port": "2",
                                    },
                                    {
                                        "type": "device",
                                        "name": "Picked Switch Client",
                                        "mac": "02:00:00:00:AA:02",
                                        "connectionType": "wired",
                                        "parent_port": "3",
                                    },
                                    {
                                        "type": "device",
                                        "name": "WiFi Client",
                                        "mac": "02:00:00:00:AA:03",
                                        "connectionType": "wired",
                                        "parent_port": "4",
                                    },
                                    {
                                        "type": "device",
                                        "name": "Uplink Host",
                                        "mac": "02:00:00:00:AA:07",
                                        "connectionType": "wired",
                                        "parent_port": "1",
                                    },
                                ],
                            },
                            {
                                "type": "device",
                                "name": "Direct Box Client",
                                "mac": "02:00:00:00:AA:04",
                                "connectionType": "wired",
                                "parent_port": "eth3",
                            },
                        ],
                    }
                ]
            }
        },
    }
    payload_2: dict[str, object] = {
        "policyRules": [],
        "networkConfig": {"apc": {"assets": apc_assets}},
        "hosts": payload_1["hosts"],
        "switchTopology": {
            "info": {
                "tree": [
                    {
                        "type": "box",
                        "name": "Router Box",
                        "mac": "02:00:00:00:00:01",
                        "children": [
                            {
                                "type": "switch",
                                "name": "Core Switch",
                                "mac": "02:00:00:00:02:01",
                                "parent_port": "eth3",
                                "child_port": "1",
                                "children": [
                                    # AA:01 intentionally dropped from tree on poll 2!
                                    {
                                        "type": "device",
                                        "name": "Dynamic Switch Away",
                                        "mac": "02:00:00:00:AA:05",
                                        "connectionType": "wired",
                                        "parent_port": "5",
                                    },
                                    {
                                        "type": "device",
                                        "name": "Unknown Host",
                                        "mac": "02:00:00:00:AA:06",
                                        "connectionType": "wired",
                                        "parent_port": "6",
                                    },
                                ],
                            }
                        ],
                    }
                ]
            }
        },
    }
    # Poll 3 & 4 also drop switchTopology completely (>2 polls drops retained tree).
    payload_no_tree: dict[str, object] = {
        "policyRules": [],
        "networkConfig": {"apc": {"assets": apc_assets}},
        "hosts": payload_1["hosts"],
    }

    with (
        patch(
            "custom_components.firewalla_local.managers.host_manager.dt_util.utcnow",
            return_value=_PATCHED_NOW,
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.async_get_runtime_init_payload",
            new=AsyncMock(return_value=payload_1),
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.build_runtime_snapshot",
            return_value=_snapshot_with_hosts(
                host_sw, host_picked, host_wifi, host_box
            ),
        ),
    ):
        assert await hass.config_entries.async_setup(entry_off.entry_id)
        await hass.async_block_till_done()

    registry = er.async_get(hass)
    assert [
        e
        for e in er.async_entries_for_config_entry(registry, entry_off.entry_id)
        if e.domain == "device_tracker"
    ] == []
    await hass.config_entries.async_unload(entry_off.entry_id)
    await hass.config_entries.async_remove(entry_off.entry_id)
    await hass.async_block_till_done()

    # Now enable both Wi-Fi and wired auto trackers, with AA:02 picked.
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="license-wired-on",
        title="Firewalla (192.0.2.1)",
        data={
            CONF_LICENSE: "license-wired-on",
            CONF_HOST: "192.0.2.1",
            CONF_GID: "gid-123",
            CONF_EID: "eid-123",
            CONF_AID: "aid-123",
            CONF_SYMMETRIC_KEY: "symmetric-key",
        },
        options={
            CONF_DEVICE_TRACKERS: ["02:00:00:00:AA:02"],
            CONF_DEVICE_TRACKER_AWAY_WINDOW: 15,
            CONF_WIFI_CLIENT_TRACKERS: True,
            CONF_WIRED_CLIENT_TRACKERS: True,
        },
    )
    entry.add_to_hass(hass)

    with (
        patch(
            "custom_components.firewalla_local.managers.host_manager.dt_util.utcnow",
            return_value=_PATCHED_NOW,
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.async_get_runtime_init_payload",
            new=AsyncMock(
                side_effect=[
                    payload_1,
                    payload_2,
                    payload_no_tree,
                    payload_no_tree,
                    payload_no_tree,
                    payload_no_tree,
                ]
            ),
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.build_runtime_snapshot",
            return_value=_snapshot_with_hosts(
                host_sw, host_picked, host_wifi, host_box, host_dynamic_old
            ),
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        tracker_entries = [
            e
            for e in er.async_entries_for_config_entry(registry, entry.entry_id)
            if e.domain == "device_tracker"
        ]
        # AA:01 (wired auto), AA:02 (picked), AA:03 (wifi auto; no wired dup).
        # AA:04 (box) and AA:07 (uplink) excluded.
        assert {e.unique_id for e in tracker_entries} == {
            f"{entry.entry_id}_02:00:00:00:AA:01_device_tracker",
            f"{entry.entry_id}_02:00:00:00:AA:02_device_tracker",
            f"{entry.entry_id}_02:00:00:00:AA:03_device_tracker",
        }
        aa01_reg = registry.async_get(
            registry.async_get_entity_id(
                "device_tracker",
                DOMAIN,
                f"{entry.entry_id}_02:00:00:00:AA:01_device_tracker",
            )
        )
        assert aa01_reg is not None
        assert aa01_reg.hidden_by == RegistryEntryHider.INTEGRATION
        assert aa01_reg.disabled_by is None
        assert _tracked_client_device(hass, entry, "02:00:00:00:AA:01") is None

        aa01_state = hass.states.get(aa01_reg.entity_id)
        assert aa01_state is not None
        assert aa01_state.state == STATE_HOME
        assert aa01_state.attributes[ATTR_DEVICE_TRACKER_SWITCH_MAC] == (
            "02:00:00:00:02:01"
        )
        assert aa01_state.attributes[ATTR_SWITCH_NAME] == "Core Switch"
        assert aa01_state.attributes[ATTR_DEVICE_TRACKER_SWITCH_PORT] == 2
        assert aa01_state.attributes[ATTR_DEVICE_TRACKER_IS_WIRED] is True

        # Wi-Fi wins for AA:03 (only 1 tracker, Wi-Fi attributes).
        aa03_state = _device_tracker_state_for_unique_suffix(
            hass, "_02:00:00:00:AA:03_device_tracker"
        )
        assert aa03_state.attributes[ATTR_DEVICE_TRACKER_IS_WIRED] is False
        assert ATTR_DEVICE_TRACKER_SWITCH_MAC not in aa03_state.attributes

        # Poll 2: dynamic wired trackers AA:05 (stale -> not_home) and AA:06 (unknown
        # -> not_home) added without reload; AA:01 missing from tree stays home!
        await entry.runtime_data.coordinator.async_refresh()
        await hass.async_block_till_done()

        aa05_state = _device_tracker_state_for_unique_suffix(
            hass, "_02:00:00:00:AA:05_device_tracker"
        )
        aa06_state = _device_tracker_state_for_unique_suffix(
            hass, "_02:00:00:00:AA:06_device_tracker"
        )
        assert aa05_state.state == STATE_NOT_HOME
        assert aa06_state.state == STATE_NOT_HOME
        assert hass.states.get(aa01_reg.entity_id).state == STATE_HOME

        # Poll 3-5: 3 polls without tree drops retained tree, yet AA:01 still stays
        # home because wired auto trackers follow host_manager away window (D15).
        for _ in range(3):
            await entry.runtime_data.coordinator.async_refresh()
            await hass.async_block_till_done()
        aa01_after = hass.states.get(aa01_reg.entity_id)
        assert aa01_after is not None
        assert aa01_after.state == STATE_HOME
        assert ATTR_DEVICE_TRACKER_SWITCH_MAC not in aa01_after.attributes

        # Turning both options off removes all auto trackers on reload, keeps picked.
        hass.config_entries.async_update_entry(
            entry,
            options={
                CONF_DEVICE_TRACKERS: ["02:00:00:00:AA:02"],
                CONF_DEVICE_TRACKER_AWAY_WINDOW: 15,
                CONF_WIFI_CLIENT_TRACKERS: False,
                CONF_WIRED_CLIENT_TRACKERS: False,
            },
        )
        await hass.async_block_till_done()

        remaining = [
            e
            for e in er.async_entries_for_config_entry(registry, entry.entry_id)
            if e.domain == "device_tracker"
        ]
        assert [e.unique_id for e in remaining] == [
            f"{entry.entry_id}_02:00:00:00:AA:02_device_tracker"
        ]


async def test_wired_only_startup_reconcile_and_registry_restore_d17(
    hass: HomeAssistant,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Test D17 reconcile with wired-only, Wi-Fi station pruning, and empty skip."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="license-d17",
        title="Firewalla (192.0.2.1)",
        data={
            CONF_LICENSE: "license-d17",
            CONF_HOST: "192.0.2.1",
            CONF_GID: "gid-123",
            CONF_EID: "eid-123",
            CONF_AID: "aid-123",
            CONF_SYMMETRIC_KEY: "symmetric-key",
        },
        options={
            CONF_DEVICE_TRACKERS: [],
            CONF_DEVICE_TRACKER_AWAY_WINDOW: 15,
            CONF_WIFI_CLIENT_TRACKERS: False,
            CONF_WIRED_CLIENT_TRACKERS: True,
        },
    )
    entry.add_to_hass(hass)

    device_registry = dr.async_get(hass)
    entity_registry = er.async_get(hass)

    # Pre-create two unpicked registry trackers + sole-owner MAC devices:
    # AA:01 = known wired host (offline in tree, still in hosts[]) -> kept & restored.
    # AA:02 = current Wi-Fi station in staInfo -> removed at startup + device deleted.
    wired_dev = device_registry.async_get_or_create(
        config_entry_id=entry.entry_id,
        connections={(dr.CONNECTION_NETWORK_MAC, "02:00:00:00:aa:01")},
        name="Offline Wired Client",
    )
    wired_tracker = entity_registry.async_get_or_create(
        "device_tracker",
        DOMAIN,
        f"{entry.entry_id}_02:00:00:00:AA:01_device_tracker",
        config_entry=entry,
        device_id=wired_dev.id,
    )
    wifi_dev = device_registry.async_get_or_create(
        config_entry_id=entry.entry_id,
        connections={(dr.CONNECTION_NETWORK_MAC, "02:00:00:00:aa:02")},
        name="Former WiFi Client",
    )
    wifi_tracker = entity_registry.async_get_or_create(
        "device_tracker",
        DOMAIN,
        f"{entry.entry_id}_02:00:00:00:AA:02_device_tracker",
        config_entry=entry,
        device_id=wifi_dev.id,
    )

    hosts = (
        FirewallaHostRuntime(
            mac="02:00:00:00:AA:01",
            host_name="Offline Wired Client",
            ip_address="192.0.2.11",
            group_name=None,
            network_name="LAN",
            connection_type=None,
            last_active=1774285600.0,
            download_bytes=None,
            upload_bytes=None,
            stale=False,
        ),
        FirewallaHostRuntime(
            mac="02:00:00:00:AA:02",
            host_name="Former WiFi Client",
            ip_address="192.0.2.12",
            group_name=None,
            network_name="LAN",
            connection_type=None,
            last_active=1774285600.0,
            download_bytes=None,
            upload_bytes=None,
            stale=False,
        ),
    )
    payload: dict[str, object] = {
        "policyRules": [],
        "networkConfig": {
            "apc": {
                "assets": {
                    "02:00:00:00:01:01": {
                        "model": "fwap-D",
                        "sysConfig": {"name": "Lab AP"},
                    }
                }
            }
        },
        "hosts": [
            {
                "mac": "02:00:00:00:AA:02",
                "staInfo": {"assetUID": "02:00:00:00:01:01", "ssid": "StudioWifi"},
            }
        ],
    }

    with (
        patch(
            "custom_components.firewalla_local.managers.host_manager.dt_util.utcnow",
            return_value=_PATCHED_NOW,
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.async_get_runtime_init_payload",
            new=AsyncMock(return_value=payload),
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.build_runtime_snapshot",
            return_value=_snapshot_with_hosts(*hosts),
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    # Former Wi-Fi station removed (and sole-owner device deleted).
    assert entity_registry.async_get(wifi_tracker.entity_id) is None
    assert device_registry.async_get(wifi_dev.id) is None

    # Known non-Wi-Fi tracker kept, restored by device_tracker.py, and follows
    # host_manager away window (home).
    assert entity_registry.async_get(wired_tracker.entity_id) is not None
    assert device_registry.async_get(wired_dev.id) is not None
    restored_state = hass.states.get(wired_tracker.entity_id)
    assert restored_state is not None
    assert restored_state.state == STATE_HOME

    # Empty inventory skip applies when wired_client_trackers_enabled=True alone.
    im = entry.runtime_data.integration_manager
    with caplog.at_level("DEBUG", logger="custom_components.firewalla_local"):
        caplog.clear()
        await im.async_reconcile_device_tracker_entities(
            (),
            wifi_client_trackers_enabled=False,
            wired_client_trackers_enabled=True,
            known_host_macs=frozenset(),
            wifi_station_macs=frozenset(),
        )
    assert any("host inventory is empty" in r.message for r in caplog.records)
    assert entity_registry.async_get(wired_tracker.entity_id) is not None

    # Wi-Fi on keeps known hosts even when in wifi_station_macs (unchanged).
    re_wifi_tracker = entity_registry.async_get_or_create(
        "device_tracker",
        DOMAIN,
        f"{entry.entry_id}_02:00:00:00:AA:02_device_tracker",
        config_entry=entry,
    )
    await im.async_reconcile_device_tracker_entities(
        (),
        wifi_client_trackers_enabled=True,
        wired_client_trackers_enabled=False,
        known_host_macs=frozenset({"02:00:00:00:aa:01", "02:00:00:00:aa:02"}),
        wifi_station_macs=frozenset({"02:00:00:00:aa:02"}),
    )
    assert entity_registry.async_get(wired_tracker.entity_id) is not None
    assert entity_registry.async_get(re_wifi_tracker.entity_id) is not None

    # Both options off removes all unpicked trackers (unchanged).
    await im.async_reconcile_device_tracker_entities(
        (),
        wifi_client_trackers_enabled=False,
        wired_client_trackers_enabled=False,
        known_host_macs=frozenset({"02:00:00:00:aa:01", "02:00:00:00:aa:02"}),
        wifi_station_macs=frozenset(),
    )
    assert entity_registry.async_get(wired_tracker.entity_id) is None
    assert entity_registry.async_get(re_wifi_tracker.entity_id) is None


async def test_restored_wired_auto_tracker_uses_host_list_presence_d3(
    hass: HomeAssistant,
) -> None:
    """Test D3: restart restore marks wired auto trackers wired, nothing else."""
    from homeassistant.core import State

    from custom_components.firewalla_local.device_tracker import FirewallaDeviceTracker

    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="license-d3",
        title="Firewalla (192.0.2.1)",
        data={
            CONF_LICENSE: "license-d3",
            CONF_HOST: "192.0.2.1",
            CONF_GID: "gid-123",
            CONF_EID: "eid-123",
            CONF_AID: "aid-123",
            CONF_SYMMETRIC_KEY: "symmetric-key",
        },
        options={
            CONF_DEVICE_TRACKERS: ["02:00:00:00:AA:05"],
            CONF_DEVICE_TRACKER_AWAY_WINDOW: 15,
            CONF_WIFI_CLIENT_TRACKERS: True,
            CONF_WIRED_CLIENT_TRACKERS: True,
        },
    )
    entry.add_to_hass(hass)

    entity_registry = er.async_get(hass)
    for mac in (
        "02:00:00:00:AA:01",
        "02:00:00:00:AA:02",
        "02:00:00:00:AA:03",
        "02:00:00:00:AA:04",
    ):
        entity_registry.async_get_or_create(
            "device_tracker",
            DOMAIN,
            f"{entry.entry_id}_{mac}_device_tracker",
            config_entry=entry,
        )

    hosts = tuple(
        FirewallaHostRuntime(
            mac=mac,
            host_name=name,
            ip_address=ip,
            group_name=None,
            network_name="LAN",
            connection_type=None,
            last_active=1774285600.0,
            download_bytes=None,
            upload_bytes=None,
            stale=False,
        )
        for mac, name, ip in (
            ("02:00:00:00:AA:01", "Restored Wired", "192.0.2.11"),
            ("02:00:00:00:AA:02", "Plain Offline", "192.0.2.12"),
            ("02:00:00:00:AA:03", "No History", "192.0.2.13"),
            ("02:00:00:00:AA:04", "Back On WiFi", "192.0.2.14"),
            ("02:00:00:00:AA:05", "Picked Host", "192.0.2.15"),
        )
    )
    # No switchTopology: every wired auto tracker host left the tree, and
    # AA:04 is back on Wi-Fi via staInfo.
    payload: dict[str, object] = {
        "policyRules": [],
        "networkConfig": {
            "apc": {
                "assets": {
                    "02:00:00:00:01:01": {
                        "model": "fwap-D",
                        "sysConfig": {"name": "Lab AP"},
                    }
                }
            }
        },
        "hosts": [
            {
                "mac": "02:00:00:00:AA:04",
                "staInfo": {
                    "assetUID": "02:00:00:00:01:01",
                    "ssid": "StudioWifi",
                    "band": "5g",
                },
            }
        ],
    }

    last_states = {
        "02:00:00:00:aa:01": State(
            "device_tracker.restored_wired",
            STATE_NOT_HOME,
            {ATTR_DEVICE_TRACKER_IS_WIRED: True},
        ),
        "02:00:00:00:aa:02": State(
            "device_tracker.plain_offline",
            STATE_NOT_HOME,
            {ATTR_DEVICE_TRACKER_IS_WIRED: False},
        ),
        "02:00:00:00:aa:04": State(
            "device_tracker.back_on_wifi",
            STATE_NOT_HOME,
            {ATTR_DEVICE_TRACKER_IS_WIRED: True},
        ),
        "02:00:00:00:aa:05": State(
            "device_tracker.picked_host",
            STATE_NOT_HOME,
            {ATTR_DEVICE_TRACKER_IS_WIRED: True},
        ),
    }

    def _fake_last_state(tracker: FirewallaDeviceTracker) -> State | None:
        return last_states.get(dr.format_mac(tracker._mac))

    with (
        patch(
            "custom_components.firewalla_local.managers.host_manager.dt_util.utcnow",
            return_value=_PATCHED_NOW,
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.async_get_runtime_init_payload",
            new=AsyncMock(return_value=payload),
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.build_runtime_snapshot",
            return_value=_snapshot_with_hosts(*hosts),
        ),
        patch.object(
            FirewallaDeviceTracker,
            "async_get_last_state",
            autospec=True,
            side_effect=_fake_last_state,
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    # Restored is_wired: true keeps host-list presence (home).
    restored = _device_tracker_state_for_unique_suffix(
        hass, "_02:00:00:00:AA:01_device_tracker"
    )
    assert restored.state == STATE_HOME

    # Restored is_wired: false or absent keeps the old behaviour (not_home).
    for suffix in (
        "_02:00:00:00:AA:02_device_tracker",
        "_02:00:00:00:AA:03_device_tracker",
    ):
        assert (
            _device_tracker_state_for_unique_suffix(hass, suffix).state
            == STATE_NOT_HOME
        )

    # A Wi-Fi match wins over a wired restore: Wi-Fi keys, is_wired false.
    wifi_state = _device_tracker_state_for_unique_suffix(
        hass, "_02:00:00:00:AA:04_device_tracker"
    )
    assert wifi_state.attributes[ATTR_DEVICE_TRACKER_SSID] == "StudioWifi"
    assert wifi_state.attributes[ATTR_DEVICE_TRACKER_IS_WIRED] is False
    assert ATTR_DEVICE_TRACKER_SWITCH_MAC not in wifi_state.attributes

    # A picked tracker is unaffected by the restore (home via the host list).
    picked_state = _device_tracker_state_for_unique_suffix(
        hass, "_02:00:00:00:AA:05_device_tracker"
    )
    assert picked_state.state == STATE_HOME


async def test_wired_auto_flag_survives_two_restarts_via_restore_cache_d3(
    hass: HomeAssistant,
) -> None:
    """Test D3 amendment (B1): the wired-auto flag persists across restarts.

    The `is_wired` attribute only exists while a topology attachment does,
    so the flag itself is saved in the restore cache. Goes through the real
    restore cache across two entry reloads: in tree, out of tree across a
    restart, and a second restart all stay home; leaving the tree while
    running then restarting stays home too.
    """
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="license-d3b",
        title="Firewalla (192.0.2.1)",
        data={
            CONF_LICENSE: "license-d3b",
            CONF_HOST: "192.0.2.1",
            CONF_GID: "gid-123",
            CONF_EID: "eid-123",
            CONF_AID: "aid-123",
            CONF_SYMMETRIC_KEY: "symmetric-key",
        },
        options={
            CONF_DEVICE_TRACKER_AWAY_WINDOW: 15,
            CONF_WIFI_CLIENT_TRACKERS: True,
            CONF_WIRED_CLIENT_TRACKERS: True,
        },
    )
    entry.add_to_hass(hass)

    host = FirewallaHostRuntime(
        mac="02:00:00:00:AA:01",
        host_name="Cache Probe",
        ip_address="192.0.2.11",
        group_name=None,
        network_name="LAN",
        connection_type="wired",
        last_active=1774285600.0,
        download_bytes=None,
        upload_bytes=None,
        stale=False,
    )
    tree_payload: dict[str, object] = {
        "policyRules": [],
        "switchTopology": {
            "info": {
                "tree": [
                    {
                        "type": "box",
                        "mac": "02:00:00:00:00:01",
                        "children": [
                            {
                                "type": "switch",
                                "mac": "02:00:00:00:02:01",
                                "parent_port": "eth3",
                                "child_port": "1",
                                "children": [
                                    {
                                        "type": "device",
                                        "mac": "02:00:00:00:AA:01",
                                        "connectionType": "wired",
                                        "parent_port": "2",
                                    }
                                ],
                            }
                        ],
                    }
                ]
            }
        },
    }
    gone_payload: dict[str, object] = {
        "policyRules": [],
        "switchTopology": {
            "info": {
                "tree": [{"type": "box", "mac": "02:00:00:00:00:01", "children": []}]
            }
        },
    }
    current = {"payload": tree_payload}

    async def _payload(*args: object, **kwargs: object) -> dict[str, object]:
        return current["payload"]

    def _tracker_state():
        return _device_tracker_state_for_unique_suffix(
            hass, "_02:00:00:00:AA:01_device_tracker"
        )

    with (
        patch(
            "custom_components.firewalla_local.managers.host_manager.dt_util.utcnow",
            return_value=_PATCHED_NOW,
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.async_get_runtime_init_payload",
            new=_payload,
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.build_runtime_snapshot",
            return_value=_snapshot_with_hosts(host),
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        in_tree = _tracker_state()
        assert in_tree.state == STATE_HOME
        assert in_tree.attributes[ATTR_DEVICE_TRACKER_IS_WIRED] is True

        # Host leaves the tree across a restart: host-list presence stays.
        current["payload"] = gone_payload
        await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
        reload_one = _tracker_state()
        assert reload_one.state == STATE_HOME
        assert ATTR_DEVICE_TRACKER_IS_WIRED not in reload_one.attributes

        # A second restart keeps the flag via the restore cache (B1).
        await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
        assert _tracker_state().state == STATE_HOME

        # Back in the tree, then out again while running: still home.
        current["payload"] = tree_payload
        await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
        assert _tracker_state().state == STATE_HOME
        current["payload"] = gone_payload
        for _ in range(4):
            await entry.runtime_data.coordinator.async_refresh()
        await hass.async_block_till_done()
        assert _tracker_state().state == STATE_HOME

        # Restarting after the host left while running stays home too.
        await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
        assert _tracker_state().state == STATE_HOME


async def test_wired_switch_name_omitted_when_none_d6(
    hass: HomeAssistant,
) -> None:
    """Test D6: a wired attachment without a switch name omits switch_name."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="license-d6",
        title="Firewalla (192.0.2.1)",
        data={
            CONF_LICENSE: "license-d6",
            CONF_HOST: "192.0.2.1",
            CONF_GID: "gid-123",
            CONF_EID: "eid-123",
            CONF_AID: "aid-123",
            CONF_SYMMETRIC_KEY: "symmetric-key",
        },
        options={
            CONF_DEVICE_TRACKERS: ["02:00:00:00:AA:01"],
            CONF_DEVICE_TRACKER_AWAY_WINDOW: 15,
            CONF_WIFI_CLIENT_TRACKERS: False,
        },
    )
    entry.add_to_hass(hass)

    hosts = (
        FirewallaHostRuntime(
            mac="02:00:00:00:AA:01",
            host_name="Unnamed Switch Host",
            ip_address="192.0.2.11",
            group_name=None,
            network_name="LAN",
            connection_type="wired",
            last_active=1774285600.0,
            download_bytes=None,
            upload_bytes=None,
            stale=False,
        ),
    )
    # The switch node carries no name and matches no apc asset, so the
    # attachment has a switch MAC and port but switch_name None.
    payload: dict[str, object] = {
        "policyRules": [],
        "switchTopology": {
            "info": {
                "tree": [
                    {
                        "type": "box",
                        "name": "Router Box",
                        "mac": "02:00:00:00:00:01",
                        "children": [
                            {
                                "type": "switch",
                                "mac": "02:00:00:00:02:01",
                                "parent_port": "eth3",
                                "child_port": "1",
                                "children": [
                                    {
                                        "type": "device",
                                        "name": "Unnamed Switch Host",
                                        "mac": "02:00:00:00:AA:01",
                                        "connectionType": "wired",
                                        "parent_port": "2",
                                    }
                                ],
                            }
                        ],
                    }
                ]
            }
        },
    }

    with (
        patch(
            "custom_components.firewalla_local.managers.host_manager.dt_util.utcnow",
            return_value=_PATCHED_NOW,
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.async_get_runtime_init_payload",
            new=AsyncMock(return_value=payload),
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.build_runtime_snapshot",
            return_value=_snapshot_with_hosts(*hosts),
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    state = _device_tracker_state_for_unique_suffix(
        hass, "_02:00:00:00:AA:01_device_tracker"
    )
    assert state.attributes[ATTR_DEVICE_TRACKER_SWITCH_MAC] == "02:00:00:00:02:01"
    assert state.attributes[ATTR_DEVICE_TRACKER_SWITCH_PORT] == 2
    assert ATTR_SWITCH_NAME not in state.attributes
    assert state.attributes[ATTR_DEVICE_TRACKER_IS_WIRED] is True


async def test_wifi_auto_tracker_on_switch_port_gates_presence_on_wired_option(
    hass: HomeAssistant,
) -> None:
    """Test T6: unpicked Wi-Fi auto tracker presence gates wired fallback on option."""
    apc_assets = {
        "02:00:00:00:02:01": {
            "model": "fwsw-B",
            "sysConfig": {"name": "Core Switch"},
        },
        "02:00:00:00:01:01": {
            "model": "fwap-D",
            "sysConfig": {"name": "Lab AP"},
        },
    }
    host_auto = FirewallaHostRuntime(
        mac="02:00:00:00:AA:01",
        host_name="Roaming Client",
        ip_address="192.0.2.21",
        group_name=None,
        network_name="LAN",
        connection_type=None,
        last_active=1774285600.0,
        download_bytes=None,
        upload_bytes=None,
        stale=False,
    )
    host_pre_wired = FirewallaHostRuntime(
        mac="02:00:00:00:AA:02",
        host_name="Dock Client",
        ip_address="192.0.2.22",
        group_name=None,
        network_name="LAN",
        connection_type=None,
        last_active=1774285600.0,
        download_bytes=None,
        upload_bytes=None,
        stale=False,
    )
    host_picked = FirewallaHostRuntime(
        mac="02:00:00:00:AA:03",
        host_name="Picked Client",
        ip_address="192.0.2.23",
        group_name=None,
        network_name="LAN",
        connection_type=None,
        last_active=1774285600.0,
        download_bytes=None,
        upload_bytes=None,
        stale=False,
    )
    host_stale = FirewallaHostRuntime(
        mac="02:00:00:00:AA:04",
        host_name="Stale Roaming Client",
        ip_address="192.0.2.24",
        group_name=None,
        network_name="LAN",
        connection_type=None,
        # Far older than the 15-minute away window relative to _PATCHED_NOW.
        last_active=1700000000.0,
        download_bytes=None,
        upload_bytes=None,
        stale=False,
    )

    payload_wifi_then_docked: dict[str, object] = {
        "policyRules": [],
        "networkConfig": {"apc": {"assets": apc_assets}},
        "hosts": [
            {
                "mac": "02:00:00:00:AA:01",
                "staInfo": {"assetUID": "02:00:00:00:01:01", "ssid": "StudioWifi"},
            },
            {
                "mac": "02:00:00:00:AA:04",
                "staInfo": {"assetUID": "02:00:00:00:01:01", "ssid": "StudioWifi"},
            },
        ],
        "switchTopology": {
            "info": {
                "tree": [
                    {
                        "type": "box",
                        "name": "Router Box",
                        "mac": "02:00:00:00:00:01",
                        "children": [
                            {
                                "type": "switch",
                                "name": "Core Switch",
                                "mac": "02:00:00:00:02:01",
                                "parent_port": "eth3",
                                "child_port": "1",
                                "children": [
                                    {
                                        "type": "device",
                                        "name": "Dock Client",
                                        "mac": "02:00:00:00:AA:02",
                                        "connectionType": "wired",
                                        "parent_port": "3",
                                    }
                                ],
                            }
                        ],
                    }
                ]
            }
        },
    }
    payload_both_wired: dict[str, object] = {
        "policyRules": [],
        "networkConfig": {"apc": {"assets": apc_assets}},
        "hosts": [],
        "switchTopology": {
            "info": {
                "tree": [
                    {
                        "type": "box",
                        "name": "Router Box",
                        "mac": "02:00:00:00:00:01",
                        "children": [
                            {
                                "type": "switch",
                                "name": "Core Switch",
                                "mac": "02:00:00:00:02:01",
                                "parent_port": "eth3",
                                "child_port": "1",
                                "children": [
                                    {
                                        "type": "device",
                                        "name": "Roaming Client",
                                        "mac": "02:00:00:00:AA:01",
                                        "connectionType": "wired",
                                        "parent_port": "2",
                                    },
                                    {
                                        "type": "device",
                                        "name": "Dock Client",
                                        "mac": "02:00:00:00:AA:02",
                                        "connectionType": "wired",
                                        "parent_port": "3",
                                    },
                                    {
                                        "type": "device",
                                        "name": "Picked Client",
                                        "mac": "02:00:00:00:AA:03",
                                        "connectionType": "wired",
                                        "parent_port": "4",
                                    },
                                    {
                                        "type": "device",
                                        "name": "Stale Roaming Client",
                                        "mac": "02:00:00:00:AA:04",
                                        "connectionType": "wired",
                                        "parent_port": "5",
                                    },
                                ],
                            }
                        ],
                    }
                ]
            }
        },
    }
    payload_no_tree: dict[str, object] = {
        "policyRules": [],
        "networkConfig": {"apc": {"assets": apc_assets}},
        "hosts": [],
    }

    # (a) Wired option OFF + Wi-Fi option ON:
    # - AA:02 (pre-existing unpicked tracker sitting under a switch port at setup)
    #   and AA:01 (Wi-Fi auto tracker moved from staInfo to a switch port on poll 2)
    #   both report not_home while still exposing D3 switch_* attributes.
    # - After switchTopology is dropped for >2 polls, both stay not_home (_is_wired_auto
    #   was never set).
    # - Picked tracker AA:03 stays home.
    entry_wired_off = MockConfigEntry(
        domain=DOMAIN,
        unique_id="license-t6-wired-off",
        title="Firewalla (192.0.2.1)",
        data={
            CONF_LICENSE: "license-t6-wired-off",
            CONF_HOST: "192.0.2.1",
            CONF_GID: "gid-123",
            CONF_EID: "eid-123",
            CONF_AID: "aid-123",
            CONF_SYMMETRIC_KEY: "symmetric-key",
        },
        options={
            CONF_DEVICE_TRACKERS: ["02:00:00:00:AA:03"],
            CONF_DEVICE_TRACKER_AWAY_WINDOW: 15,
            CONF_WIFI_CLIENT_TRACKERS: True,
            CONF_WIRED_CLIENT_TRACKERS: False,
        },
    )
    entry_wired_off.add_to_hass(hass)
    entity_registry = er.async_get(hass)
    entity_registry.async_get_or_create(
        "device_tracker",
        DOMAIN,
        f"{entry_wired_off.entry_id}_02:00:00:00:AA:02_device_tracker",
        config_entry=entry_wired_off,
    )

    with (
        patch(
            "custom_components.firewalla_local.managers.host_manager.dt_util.utcnow",
            return_value=_PATCHED_NOW,
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.async_get_runtime_init_payload",
            new=AsyncMock(
                side_effect=[
                    payload_wifi_then_docked,
                    payload_both_wired,
                    payload_no_tree,
                    payload_no_tree,
                    payload_no_tree,
                ]
            ),
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.build_runtime_snapshot",
            return_value=_snapshot_with_hosts(host_auto, host_pre_wired, host_picked),
        ),
    ):
        assert await hass.config_entries.async_setup(entry_wired_off.entry_id)
        await hass.async_block_till_done()

        # At setup: AA:01 is on Wi-Fi -> home; AA:02 is wired on switch port -> not_home
        # with switch_* attributes; AA:03 is picked -> home.
        assert (
            _device_tracker_state_for_unique_suffix(
                hass, f"{entry_wired_off.entry_id}_02:00:00:00:AA:01_device_tracker"
            ).state
            == STATE_HOME
        )
        aa02_setup = _device_tracker_state_for_unique_suffix(
            hass, f"{entry_wired_off.entry_id}_02:00:00:00:AA:02_device_tracker"
        )
        assert aa02_setup.state == STATE_NOT_HOME
        assert aa02_setup.attributes[ATTR_DEVICE_TRACKER_SWITCH_MAC] == (
            "02:00:00:00:02:01"
        )
        assert aa02_setup.attributes[ATTR_SWITCH_NAME] == "Core Switch"
        assert aa02_setup.attributes[ATTR_DEVICE_TRACKER_SWITCH_PORT] == 3
        assert aa02_setup.attributes[ATTR_DEVICE_TRACKER_IS_WIRED] is True
        assert (
            _device_tracker_state_for_unique_suffix(
                hass, f"{entry_wired_off.entry_id}_02:00:00:00:AA:03_device_tracker"
            ).state
            == STATE_HOME
        )

        # Poll 2: AA:01 moves off Wi-Fi onto switch port 2 -> not_home,
        # while keeping D3 switch_* attributes.
        await entry_wired_off.runtime_data.coordinator.async_refresh()
        await hass.async_block_till_done()

        aa01_wired = _device_tracker_state_for_unique_suffix(
            hass, f"{entry_wired_off.entry_id}_02:00:00:00:AA:01_device_tracker"
        )
        assert aa01_wired.state == STATE_NOT_HOME
        assert aa01_wired.attributes[ATTR_DEVICE_TRACKER_SWITCH_MAC] == (
            "02:00:00:00:02:01"
        )
        assert aa01_wired.attributes[ATTR_SWITCH_NAME] == "Core Switch"
        assert aa01_wired.attributes[ATTR_DEVICE_TRACKER_SWITCH_PORT] == 2
        assert aa01_wired.attributes[ATTR_DEVICE_TRACKER_IS_WIRED] is True

        # Polls 3-5: missing tree drops retained tree; AA:01 and AA:02 remain not_home.
        for _ in range(3):
            await entry_wired_off.runtime_data.coordinator.async_refresh()
            await hass.async_block_till_done()

        aa01_after = _device_tracker_state_for_unique_suffix(
            hass, f"{entry_wired_off.entry_id}_02:00:00:00:AA:01_device_tracker"
        )
        aa02_after = _device_tracker_state_for_unique_suffix(
            hass, f"{entry_wired_off.entry_id}_02:00:00:00:AA:02_device_tracker"
        )
        assert aa01_after.state == STATE_NOT_HOME
        assert aa02_after.state == STATE_NOT_HOME
        assert ATTR_DEVICE_TRACKER_SWITCH_MAC not in aa01_after.attributes
        assert (
            _device_tracker_state_for_unique_suffix(
                hass, f"{entry_wired_off.entry_id}_02:00:00:00:AA:03_device_tracker"
            ).state
            == STATE_HOME
        )

    await hass.config_entries.async_unload(entry_wired_off.entry_id)
    await hass.config_entries.async_remove(entry_wired_off.entry_id)
    await hass.async_block_till_done()

    # (b) Same scenario with wired option ON + Wi-Fi option ON:
    # Unpicked tracker on switch port reports host_manager presence (home here),
    # has switch_* attrs, and retains host_manager presence after tree drops.
    entry_wired_on = MockConfigEntry(
        domain=DOMAIN,
        unique_id="license-t6-wired-on",
        title="Firewalla (192.0.2.1)",
        data={
            CONF_LICENSE: "license-t6-wired-on",
            CONF_HOST: "192.0.2.1",
            CONF_GID: "gid-123",
            CONF_EID: "eid-123",
            CONF_AID: "aid-123",
            CONF_SYMMETRIC_KEY: "symmetric-key",
        },
        options={
            CONF_DEVICE_TRACKERS: ["02:00:00:00:AA:03"],
            CONF_DEVICE_TRACKER_AWAY_WINDOW: 15,
            CONF_WIFI_CLIENT_TRACKERS: True,
            CONF_WIRED_CLIENT_TRACKERS: True,
        },
    )
    entry_wired_on.add_to_hass(hass)

    with (
        patch(
            "custom_components.firewalla_local.managers.host_manager.dt_util.utcnow",
            return_value=_PATCHED_NOW,
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.async_get_runtime_init_payload",
            new=AsyncMock(
                side_effect=[
                    payload_wifi_then_docked,
                    payload_both_wired,
                    payload_no_tree,
                    payload_no_tree,
                    payload_no_tree,
                ]
            ),
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.build_runtime_snapshot",
            return_value=_snapshot_with_hosts(
                host_auto, host_pre_wired, host_picked, host_stale
            ),
        ),
    ):
        assert await hass.config_entries.async_setup(entry_wired_on.entry_id)
        await hass.async_block_till_done()

        assert (
            _device_tracker_state_for_unique_suffix(
                hass, f"{entry_wired_on.entry_id}_02:00:00:00:AA:01_device_tracker"
            ).state
            == STATE_HOME
        )
        assert (
            _device_tracker_state_for_unique_suffix(
                hass, f"{entry_wired_on.entry_id}_02:00:00:00:AA:02_device_tracker"
            ).state
            == STATE_HOME
        )
        assert (
            _device_tracker_state_for_unique_suffix(
                hass, f"{entry_wired_on.entry_id}_02:00:00:00:AA:04_device_tracker"
            ).state
            == STATE_HOME
        )

        # Poll 2: AA:01 (fresh) and AA:04 (stale) move off Wi-Fi onto switch ports ->
        # both follow host_manager presence (AA:01 home, AA:04 not_home).
        await entry_wired_on.runtime_data.coordinator.async_refresh()
        await hass.async_block_till_done()

        aa01_wired_on = _device_tracker_state_for_unique_suffix(
            hass, f"{entry_wired_on.entry_id}_02:00:00:00:AA:01_device_tracker"
        )
        assert aa01_wired_on.state == STATE_HOME
        assert aa01_wired_on.attributes[ATTR_DEVICE_TRACKER_SWITCH_MAC] == (
            "02:00:00:00:02:01"
        )
        assert aa01_wired_on.attributes[ATTR_SWITCH_NAME] == "Core Switch"
        assert aa01_wired_on.attributes[ATTR_DEVICE_TRACKER_SWITCH_PORT] == 2
        assert aa01_wired_on.attributes[ATTR_DEVICE_TRACKER_IS_WIRED] is True

        aa04_wired_on = _device_tracker_state_for_unique_suffix(
            hass, f"{entry_wired_on.entry_id}_02:00:00:00:AA:04_device_tracker"
        )
        assert aa04_wired_on.state == STATE_NOT_HOME
        assert aa04_wired_on.attributes[ATTR_DEVICE_TRACKER_SWITCH_PORT] == 5
        assert aa04_wired_on.attributes[ATTR_DEVICE_TRACKER_IS_WIRED] is True

        # Polls 3-5: missing tree drops retained tree; _is_wired_auto keeps host_manager
        # presence (AA:01/AA:02 home, AA:04 not_home).
        for _ in range(3):
            await entry_wired_on.runtime_data.coordinator.async_refresh()
            await hass.async_block_till_done()

        aa01_on_after = _device_tracker_state_for_unique_suffix(
            hass, f"{entry_wired_on.entry_id}_02:00:00:00:AA:01_device_tracker"
        )
        aa02_on_after = _device_tracker_state_for_unique_suffix(
            hass, f"{entry_wired_on.entry_id}_02:00:00:00:AA:02_device_tracker"
        )
        aa04_on_after = _device_tracker_state_for_unique_suffix(
            hass, f"{entry_wired_on.entry_id}_02:00:00:00:AA:04_device_tracker"
        )
        assert aa01_on_after.state == STATE_HOME
        assert aa02_on_after.state == STATE_HOME
        assert aa04_on_after.state == STATE_NOT_HOME
        assert ATTR_DEVICE_TRACKER_SWITCH_MAC not in aa01_on_after.attributes
