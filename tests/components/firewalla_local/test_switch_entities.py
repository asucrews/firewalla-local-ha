"""Tests for the Firewalla switch telemetry entities (2.13.0, #22)."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, patch

from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.firewalla_local.const import (
    ATTR_SWITCH_AGENT_VERSION,
    ATTR_SWITCH_FIRMWARE_VERSION,
    ATTR_SWITCH_HEALTH,
    ATTR_SWITCH_LIVE_FIRMWARE_VERSION,
    ATTR_SWITCH_POE_BUDGET_UTIL,
    ATTR_SWITCH_UPTIME,
    CONF_AID,
    CONF_EID,
    CONF_GID,
    CONF_HOST,
    CONF_LICENSE,
    CONF_SYMMETRIC_KEY,
    DOMAIN,
)
from custom_components.firewalla_local.models import (
    FirewallaApplianceIdentityInput,
    FirewallaApplianceRuntimeInput,
    FirewallaHostRuntime,
    FirewallaRuntimeSnapshot,
)

_SWITCH_MAC = "02:00:00:00:02:01"
_AP_MAC = "02:00:00:00:01:01"


def _box_host() -> FirewallaHostRuntime:
    """Return the Firewalla box's own host record, always present in snapshots."""
    return FirewallaHostRuntime(
        mac="AA:BB:CC:DD:EE:00",
        host_name="Firewalla",
        ip_address="192.0.2.1",
        group_name=None,
        network_name=None,
        connection_type=None,
        last_active=None,
        download_bytes=None,
        upload_bytes=None,
        stale=False,
    )


def _snapshot() -> FirewallaRuntimeSnapshot:
    """Return a minimal runtime snapshot carrying the box host."""
    return FirewallaRuntimeSnapshot(
        appliance_identity=FirewallaApplianceIdentityInput(
            host="192.0.2.1",
            group_name="Firewalla",
            device_name=None,
            model="gold",
            serial_number="serial-123",
            software_version="1.0.0",
        ),
        appliance_runtime=FirewallaApplianceRuntimeInput(),
        policy_rules=(),
        exception_rule_count=0,
        hosts=(_box_host(),),
    )


def _cpu_util() -> dict[str, int]:
    """Build a cpuUtil counter mapping with a 19% since-boot ratio."""
    return {
        "usr": 100,
        "nice": 10,
        "sys": 50,
        "iowait": 20,
        "irq": 5,
        "soft": 5,
        "steal": 0,
        "guest": 0,
        "idle": 810,
    }


def _switch_ports() -> list[dict[str, Any]]:
    """Build 10 switch ports: 1-3 up with speeds, 4-10 down without speed."""
    speeds = {"1": 2500, "2": 1000, "3": 100}
    return [
        (
            {"port": str(port), "linkUp": True, "linkSpeed": speeds[str(port)]}
            if str(port) in speeds
            else {"port": str(port), "linkUp": False}
        )
        for port in range(1, 11)
    ]


def _payload(*, include_switch_info: bool = True) -> dict[str, object]:
    """Return a runtime payload with one AP and one 10-port switch."""
    payload: dict[str, object] = {
        "policyRules": [],
        "networkConfig": {
            "apc": {
                "assets": {
                    _AP_MAC: {
                        "model": "fwap-F",
                        "sysConfig": {"name": "Lab AP"},
                    },
                    _SWITCH_MAC: {
                        "model": "fwsw-B",
                        "ver": "1.11.0",
                        "sysConfig": {"name": "Lab Switch"},
                    },
                }
            }
        },
        "assets": {
            _AP_MAC: {
                "mac": _AP_MAC,
                "healthy": "Healthy",
                "cpu": 12.5,
                "freeMem": 0.5,
                "wifis": {"wifi0": {"band": "5g", "temp": 41}},
            },
        },
    }
    if include_switch_info:
        payload["switchInfo"] = {
            "info": {
                _SWITCH_MAC: {
                    "mac": _SWITCH_MAC,
                    "healthy": "Healthy",
                    "version": "1.12.0",
                    "model": "fwsw-B",
                    "sysUptime": 86400,
                    "systemStatus": {
                        "firmwareVersion": "1.12.0",
                        "modelName": "fwsw-B",
                        "uptime": 86000,
                        "budgetUtil": 114,
                        "powerDraw": 0,
                        "cpuUtil": _cpu_util(),
                        "memUtil": {"total": 512, "used": 384, "free": 128},
                    },
                    "ports": _switch_ports(),
                }
            },
            "errors": [],
        }
    return payload


def _make_entry() -> MockConfigEntry:
    """Build a config entry for the switch entity tests."""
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
        options={},
    )
    return entry


def _entries_for_prefix(
    hass: HomeAssistant, entry_id: str, domain: str, prefix: str
) -> list[str]:
    """Return unique IDs for one entry, domain, and unique-ID prefix."""
    return [
        entry.unique_id
        for entry in er.async_get(hass).entities.values()
        if entry.domain == domain
        and entry.config_entry_id == entry_id
        and entry.unique_id.startswith(f"{entry_id}_{prefix}")
    ]


def _state_for_unique_suffix(hass: HomeAssistant, domain: str, unique_suffix: str):
    """Return the entity state matching one unique-ID suffix."""
    entity_entry = next(
        entry
        for entry in er.async_get(hass).entities.values()
        if entry.domain == domain and entry.unique_id.endswith(unique_suffix)
    )
    state = hass.states.get(entity_entry.entity_id)
    assert state is not None
    return state


async def test_switch_entities_created_for_switch_not_ap(
    hass: HomeAssistant,
) -> None:
    """Test a 10-port switch gets 23 entities and the AP gets none of them."""
    entry = _make_entry()
    entry.add_to_hass(hass)

    with (
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.async_get_runtime_init_payload",
            new=AsyncMock(return_value=_payload()),
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.build_runtime_snapshot",
            return_value=_snapshot(),
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    sensor_uids = _entries_for_prefix(hass, entry.entry_id, "sensor", "switch_")
    binary_uids = _entries_for_prefix(hass, entry.entry_id, "binary_sensor", "switch_")

    # 2 sensors (CPU, free memory) + 10 port speed sensors.
    assert len(sensor_uids) == 12
    assert f"{entry.entry_id}_switch_{_SWITCH_MAC}_cpu_usage_sensor" in sensor_uids
    assert f"{entry.entry_id}_switch_{_SWITCH_MAC}_free_memory_sensor" in sensor_uids
    for port in range(1, 11):
        assert (
            f"{entry.entry_id}_switch_{_SWITCH_MAC}_port_{port}_speed_sensor"
            in sensor_uids
        )

    # 1 health + 10 port binary sensors: 23 switch entities in total.
    assert len(binary_uids) == 11
    assert f"{entry.entry_id}_switch_{_SWITCH_MAC}_health_binary_sensor" in binary_uids
    for port in range(1, 11):
        assert (
            f"{entry.entry_id}_switch_{_SWITCH_MAC}_port_{port}_binary_sensor"
            in binary_uids
        )
    assert len(sensor_uids) + len(binary_uids) == 23

    # The AP (with live AP data) gets AP entities but no switch entities.
    assert f"{entry.entry_id}_ap_{_AP_MAC}_cpu_usage_sensor" in _entries_for_prefix(
        hass, entry.entry_id, "sensor", "ap_"
    )
    assert (
        _entries_for_prefix(hass, entry.entry_id, "sensor", f"switch_{_AP_MAC}") == []
    )
    assert (
        _entries_for_prefix(hass, entry.entry_id, "binary_sensor", f"switch_{_AP_MAC}")
        == []
    )

    # Unique IDs never collide with the AP or Switch Status entities.
    assert (
        f"{entry.entry_id}_switch_{_SWITCH_MAC}_cpu_usage_sensor"
        != f"{entry.entry_id}_ap_{_SWITCH_MAC}_cpu_usage_sensor"
    )
    assert (
        f"{entry.entry_id}_switch_{_SWITCH_MAC}_health_binary_sensor"
        != f"{entry.entry_id}_ap_{_SWITCH_MAC}_health_binary_sensor"
    )
    assert (
        f"{entry.entry_id}_switch_{_SWITCH_MAC}_health_binary_sensor"
        != f"{entry.entry_id}_ap_{_SWITCH_MAC}_system_status_binary_sensor"
    )

    # All switch entities are enabled by default.
    registry = er.async_get(hass)
    for unique_id in (*sensor_uids, *binary_uids):
        entity_id = registry.async_get_entity_id("sensor", DOMAIN, unique_id)
        if entity_id is None:
            entity_id = registry.async_get_entity_id("binary_sensor", DOMAIN, unique_id)
        assert entity_id is not None
        assert registry.async_get(entity_id) is not None
        assert registry.async_get(entity_id).disabled_by is None

    # States: CPU and memory plausible, health off, ports 1-3 on, 4-10 off.
    cpu_state = _state_for_unique_suffix(
        hass, "sensor", f"_switch_{_SWITCH_MAC}_cpu_usage_sensor"
    )
    assert cpu_state.state == "19.0"
    memory_state = _state_for_unique_suffix(
        hass, "sensor", f"_switch_{_SWITCH_MAC}_free_memory_sensor"
    )
    assert memory_state.state == "25.0"
    health_state = _state_for_unique_suffix(
        hass, "binary_sensor", f"_switch_{_SWITCH_MAC}_health_binary_sensor"
    )
    assert health_state.state == STATE_OFF
    for port, speed in (("1", "2500"), ("2", "1000"), ("3", "100")):
        port_state = _state_for_unique_suffix(
            hass, "binary_sensor", f"_switch_{_SWITCH_MAC}_port_{port}_binary_sensor"
        )
        assert port_state.state == STATE_ON
        speed_state = _state_for_unique_suffix(
            hass, "sensor", f"_switch_{_SWITCH_MAC}_port_{port}_speed_sensor"
        )
        assert speed_state.state == speed
    for port in ("4", "10"):
        port_state = _state_for_unique_suffix(
            hass, "binary_sensor", f"_switch_{_SWITCH_MAC}_port_{port}_binary_sensor"
        )
        assert port_state.state == STATE_OFF
        speed_state = _state_for_unique_suffix(
            hass, "sensor", f"_switch_{_SWITCH_MAC}_port_{port}_speed_sensor"
        )
        assert speed_state.state == STATE_UNKNOWN


async def test_late_appearing_switch_gets_entities(hass: HomeAssistant) -> None:
    """Test switch entities appear when switchInfo arrives on a later poll."""
    entry = _make_entry()
    entry.add_to_hass(hass)

    with (
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.async_get_runtime_init_payload",
            new=AsyncMock(
                side_effect=[
                    _payload(include_switch_info=False),
                    _payload(include_switch_info=True),
                ]
            ),
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.build_runtime_snapshot",
            return_value=_snapshot(),
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        assert _entries_for_prefix(hass, entry.entry_id, "sensor", "switch_") == []
        assert (
            _entries_for_prefix(hass, entry.entry_id, "binary_sensor", "switch_") == []
        )

        await entry.runtime_data.coordinator.async_refresh()
        await hass.async_block_till_done()

    assert len(_entries_for_prefix(hass, entry.entry_id, "sensor", "switch_")) == 12
    assert (
        len(_entries_for_prefix(hass, entry.entry_id, "binary_sensor", "switch_")) == 11
    )


async def test_switch_status_live_attributes(hass: HomeAssistant) -> None:
    """Test Switch Status carries live D6 attributes alongside config sources."""
    entry = _make_entry()
    entry.add_to_hass(hass)

    with (
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.async_get_runtime_init_payload",
            new=AsyncMock(return_value=_payload()),
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.build_runtime_snapshot",
            return_value=_snapshot(),
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    status_state = _state_for_unique_suffix(
        hass, "binary_sensor", f"_ap_{_SWITCH_MAC}_system_status_binary_sensor"
    )
    assert status_state.state == STATE_ON
    attributes = status_state.attributes
    assert attributes[ATTR_SWITCH_HEALTH] == "Healthy"
    assert attributes[ATTR_SWITCH_UPTIME] == 86400
    assert attributes[ATTR_SWITCH_AGENT_VERSION] == "1.12.0"
    assert attributes[ATTR_SWITCH_POE_BUDGET_UTIL] == 114
    assert attributes[ATTR_SWITCH_LIVE_FIRMWARE_VERSION] == "1.12.0"
    # firmware_version keeps its config (ver) source.
    assert attributes[ATTR_SWITCH_FIRMWARE_VERSION] == "1.11.0"


async def test_switch_status_live_attributes_absent_without_live_data(
    hass: HomeAssistant,
) -> None:
    """Test the D6 attributes are absent when no live data exists."""
    entry = _make_entry()
    entry.add_to_hass(hass)

    with (
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.async_get_runtime_init_payload",
            new=AsyncMock(return_value=_payload(include_switch_info=False)),
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.build_runtime_snapshot",
            return_value=_snapshot(),
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    status_state = _state_for_unique_suffix(
        hass, "binary_sensor", f"_ap_{_SWITCH_MAC}_system_status_binary_sensor"
    )
    assert status_state.state == STATE_ON
    for attr_key in (
        ATTR_SWITCH_HEALTH,
        ATTR_SWITCH_UPTIME,
        ATTR_SWITCH_AGENT_VERSION,
        ATTR_SWITCH_POE_BUDGET_UTIL,
        ATTR_SWITCH_LIVE_FIRMWARE_VERSION,
    ):
        assert attr_key not in status_state.attributes
    assert status_state.attributes[ATTR_SWITCH_FIRMWARE_VERSION] == "1.11.0"
