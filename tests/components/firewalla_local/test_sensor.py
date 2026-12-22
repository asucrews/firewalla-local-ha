"""Tests for the Firewalla Local sensor platform."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.const import (
    PERCENTAGE,
    REVOLUTIONS_PER_MINUTE,
    STATE_OFF,
    STATE_ON,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
    EntityCategory,
    UnitOfDataRate,
    UnitOfInformation,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_registry import RegistryEntryDisabler
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.firewalla_local.const import (
    ATTR_AP_LOAD_5M,
    ATTR_AP_LOAD_15M,
    ATTR_AP_PORT_LINK_STATE,
    ATTR_BLOCKED_DESTINATIONS_BY_CATEGORY,
    ATTR_BLOCKED_DESTINATIONS_HOST_COUNT,
    ATTR_BLOCKED_INBOUND_REGION_COUNT,
    ATTR_BLOCKED_INBOUND_TOP_REGIONS,
    ATTR_BLOCKED_WINDOW_START,
    ATTR_INTEGRATION,
    ATTR_INTERNET_QUALITY_PING_LATENCY,
    ATTR_INTERNET_QUALITY_PING_LATENCY_MAX,
    ATTR_INTERNET_QUALITY_PING_LATENCY_MEDIAN,
    ATTR_INTERNET_QUALITY_PING_LATENCY_MIN,
    ATTR_INTERNET_QUALITY_PING_PACKET_LOSS,
    ATTR_INTERNET_QUALITY_PING_TARGET,
    ATTR_INTERNET_QUALITY_SAMPLED_AT,
    ATTR_INTERNET_QUALITY_SAMPLED_AT_TIMESTAMP,
    ATTR_INTERNET_QUALITY_WAN_NAME,
    ATTR_INTERNET_QUALITY_WAN_UUID,
    ATTR_NEW_HOSTS,
    ATTR_PURPOSE,
    ATTR_SPEED_TEST_DOWNLOAD_MBYTES,
    ATTR_SPEED_TEST_ISP,
    ATTR_SPEED_TEST_JITTER,
    ATTR_SPEED_TEST_LATENCY,
    ATTR_SPEED_TEST_MANUAL,
    ATTR_SPEED_TEST_PACKET_LOSS,
    ATTR_SPEED_TEST_PUBLIC_IP,
    ATTR_SPEED_TEST_SERVER_COUNTRY,
    ATTR_SPEED_TEST_SERVER_HOST,
    ATTR_SPEED_TEST_SERVER_ID,
    ATTR_SPEED_TEST_SERVER_LOCATION,
    ATTR_SPEED_TEST_SERVER_SPONSOR,
    ATTR_SPEED_TEST_SUCCESS,
    ATTR_SPEED_TEST_TESTED_AT,
    ATTR_SPEED_TEST_TESTED_AT_TIMESTAMP,
    ATTR_SPEED_TEST_UPLOAD,
    ATTR_SPEED_TEST_UPLOAD_MBYTES,
    ATTR_SPEED_TEST_VENDOR,
    ATTR_SPEED_TEST_WAN_NAME,
    ATTR_SPEED_TEST_WAN_UUID,
    ATTR_SYSTEM_BOOT_COMPLETE,
    ATTR_SYSTEM_BOX_IMAGE_CODENAME,
    ATTR_SYSTEM_BOX_IMAGE_VERSION,
    ATTR_SYSTEM_CLOUD_CONNECTED,
    ATTR_SYSTEM_CPU_USAGE_1M,
    ATTR_SYSTEM_CURRENT_WAN_USAGE,
    ATTR_SYSTEM_DDNS,
    ATTR_SYSTEM_DISK_USAGE_PERCENT_BY_MOUNT,
    ATTR_SYSTEM_FIRMWARE_RELEASE_TYPE,
    ATTR_SYSTEM_HOSTS_OFFLINE,
    ATTR_SYSTEM_HOSTS_ONLINE,
    ATTR_SYSTEM_HOSTS_TOTAL,
    ATTR_SYSTEM_MEMORY_FREE_MB,
    ATTR_SYSTEM_MEMORY_USAGE_PERCENT,
    ATTR_SYSTEM_PORT_DUPLEX,
    ATTR_SYSTEM_PORTS,
    ATTR_SYSTEM_RUNTIME_DATA_UPDATED_AT,
    ATTR_SYSTEM_SOFTWARE_VERSION,
    ATTR_SYSTEM_UPTIME,
    ATTR_SYSTEM_UPTIME_SECONDS,
    ATTR_SYSTEM_WAN_IP,
    ATTR_SYSTEM_WAN_IPS,
    ATTR_UPNP_MAPPINGS,
    ATTR_WAN_DATA_PLAN_RESET_DAY,
    ATTR_WATCHED_USER_APP_USAGE_BY_APP,
    ATTR_WATCHED_USER_ASSOCIATED_HOST_COUNT,
    ATTR_WATCHED_USER_ASSOCIATED_HOST_GROUP,
    ATTR_WATCHED_USER_ASSOCIATED_HOSTS,
    ATTR_WATCHED_USER_LAST_ACTIVE,
    ATTR_WATCHED_USER_LAST_ACTIVE_TIMESTAMP,
    ATTR_WATCHED_USER_UNIQUE_USAGE_TODAY,
    ATTR_WEAK_PASSWORDS_HOSTS_SCANNED,
    ATTR_WEAK_PASSWORDS_WEAK_HOSTS,
    CONF_AID,
    CONF_EID,
    CONF_ENABLE_SSID_ENTITIES,
    CONF_GID,
    CONF_HOST,
    CONF_LICENSE,
    CONF_SYMMETRIC_KEY,
    CONF_WATCHED_USERS,
    DOMAIN,
    TRANS_KEY_PURPOSE_INTERNET_QUALITY,
    TRANS_KEY_PURPOSE_SPEED_TEST,
    TRANS_KEY_PURPOSE_SYSTEM_BOOT_STATUS,
    TRANS_KEY_PURPOSE_WATCHED_USER_USAGE,
)
from custom_components.firewalla_local.helpers.device_registry import (
    async_get_entry_device,
)
from custom_components.firewalla_local.models import (
    FirewallaApplianceIdentityInput,
    FirewallaApplianceRuntimeInput,
    FirewallaDiskUsageInput,
    FirewallaHostRuntime,
    FirewallaRuntimeSnapshot,
    FirewallaSpeedTestRecord,
    FirewallaUserAppUsage,
    FirewallaUserRuntime,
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


def _runtime_payload() -> dict[str, object]:
    """Return a minimal raw init payload for coordinator setup tests."""
    return {
        "policyRules": [],
        "networkConfig": {
            "interface": {
                "phy": {
                    "eth0": {
                        "meta": {
                            "name": "WAN-ONE",
                            "type": "wan",
                            "uuid": "wan-1",
                        }
                    },
                    "eth1": {
                        "meta": {
                            "name": "WAN-TWO",
                            "type": "wan",
                            "uuid": "wan-2",
                        }
                    },
                }
            }
        },
        "networkProfiles": {
            "wan-1": {"intf": "eth0", "ipv4": "23.245.207.179"},
            "wan-2": {"intf": "eth1", "ipv4": "23.245.207.180"},
        },
        "monthlyDataUsageOnWans": {
            "wan-1": {
                "download": [[1_743_480_000, 1024]],
                "upload": [[1_743_480_000, 512]],
                "totalDownload": 3072,
                "totalUpload": 1280,
                "monthlyBeginTs": 1_743_292_800,
                "monthlyEndTs": 1_745_971_199,
            },
            "wan-2": {
                "download": [[1_743_480_000, 900]],
                "upload": [[1_743_480_000, 450]],
                "totalDownload": 900,
                "totalUpload": 450,
                "monthlyBeginTs": 1_743_292_800,
                "monthlyEndTs": 1_745_971_199,
            },
        },
        "networkMonitorData": {
            "overall_wan_state:overall_wan_state": {
                "labels": {
                    "wanStatus": {
                        "eth0": {
                            "wan_intf_name": "WAN-ONE",
                            "wan_intf_uuid": "wan-1",
                        },
                        "eth1": {
                            "wan_intf_name": "WAN-TWO",
                            "wan_intf_uuid": "wan-2",
                        },
                    }
                }
            }
        },
    }


def _snapshot_with_monitoring(*, with_speed_test: bool) -> FirewallaRuntimeSnapshot:
    """Return a runtime snapshot with system-monitoring data."""
    return FirewallaRuntimeSnapshot(
        appliance_identity=FirewallaApplianceIdentityInput(
            host="192.168.200.1",
            group_name="Firewalla",
            device_name=None,
            model="gold",
            serial_number="serial-123",
            software_version="1.0.0",
        ),
        appliance_runtime=FirewallaApplianceRuntimeInput(
            booting_complete=bool(with_speed_test),
            dist_codename="bionic",
            cloud_connected=bool(with_speed_test),
            ddns="box.example.firewalla.org" if with_speed_test else None,
            firmware_release_type="alpha" if with_speed_test else None,
            public_ip="23.245.207.179" if with_speed_test else None,
            public_ips={"eth0": "23.245.207.179"} if with_speed_test else None,
            cpu_usage_1m=42.1 if with_speed_test else 22.5,
            memory_usage_ratio=0.7638814708714687 if with_speed_test else 0.25,
            total_memory_mb=3861.65625 if with_speed_test else 1000.0,
            uptime_seconds=22690936 if with_speed_test else None,
            disk_usages=(
                FirewallaDiskUsageInput(
                    mount="/",
                    capacity_ratio=0.29,
                    used_bytes=None,
                    size_bytes=None,
                ),
                FirewallaDiskUsageInput(
                    mount="/boot",
                    capacity_ratio=0.18,
                    used_bytes=None,
                    size_bytes=None,
                ),
                FirewallaDiskUsageInput(
                    mount="/boot/efi",
                    capacity_ratio=0.01,
                    used_bytes=None,
                    size_bytes=None,
                ),
                FirewallaDiskUsageInput(
                    mount="/var/lib/docker",
                    capacity_ratio=0.03,
                    used_bytes=None,
                    size_bytes=None,
                ),
                FirewallaDiskUsageInput(
                    mount="/log",
                    capacity_ratio=0.8,
                    used_bytes=None,
                    size_bytes=None,
                ),
                FirewallaDiskUsageInput(
                    mount="/data",
                    capacity_ratio=0.06,
                    used_bytes=None,
                    size_bytes=None,
                ),
            ),
        ),
        policy_rules=(),
        exception_rule_count=0,
        hosts=(
            FirewallaHostRuntime(
                mac="AA:BB:CC:DD:EE:01",
                host_name="Online device 1",
                ip_address="192.168.200.11",
                group_name=None,
                network_name=None,
                connection_type=None,
                last_active=None,
                download_bytes=None,
                upload_bytes=None,
                stale=False,
            ),
            FirewallaHostRuntime(
                mac="AA:BB:CC:DD:EE:02",
                host_name="Online device 2",
                ip_address="192.168.200.12",
                group_name=None,
                network_name=None,
                connection_type=None,
                last_active=None,
                download_bytes=None,
                upload_bytes=None,
                stale=False,
            ),
            FirewallaHostRuntime(
                mac="AA:BB:CC:DD:EE:03",
                host_name="Offline device",
                ip_address="192.168.200.13",
                group_name=None,
                network_name=None,
                connection_type=None,
                last_active=None,
                download_bytes=None,
                upload_bytes=None,
                stale=True,
            ),
        ),
        speed_tests=(
            (
                FirewallaSpeedTestRecord(
                    tested_at_timestamp=1774293094.481,
                    download_mbps=507.17651748657227,
                    upload_mbps=49.001976013183594,
                    latency_ms=29.107863,
                    jitter_ms=1.703425,
                    packet_loss_percent=-1,
                    download_megabytes=276.21396827697754,
                    upload_megabytes=60.733930587768555,
                    isp="Atlantic Broadband",
                    public_ip="23.245.207.179",
                    server_country="United States",
                    server_host="speedtest-cmh.dish-wireless.com:8080",
                    server_id="53971",
                    server_location="Columbus, OH",
                    server_sponsor="Boost Mobile",
                    manual=True,
                    success=True,
                    vendor="ookla",
                    wan_uuid="wan-1",
                ),
                FirewallaSpeedTestRecord(
                    tested_at_timestamp=1774293000.0,
                    download_mbps=301.5,
                    upload_mbps=35.25,
                    latency_ms=18.75,
                    jitter_ms=0.95,
                    packet_loss_percent=0,
                    download_megabytes=180.0,
                    upload_megabytes=40.0,
                    isp="Atlantic Broadband",
                    public_ip="23.245.207.180",
                    server_country="United States",
                    server_host="speedtest-alt.example.com:8080",
                    server_id="53972",
                    server_location="Cleveland, OH",
                    server_sponsor="Alt Carrier",
                    manual=False,
                    success=True,
                    vendor="ookla",
                    wan_uuid="wan-2",
                ),
            )
            if with_speed_test
            else ()
        ),
    )


async def test_sensor_setup_exposes_system_status_and_wan_speed_test_entities(
    hass: HomeAssistant,
) -> None:
    """Test the sensor platform exposes WAN-scoped speed-test entities."""
    refresh_timestamp = datetime(2026, 4, 2, 12, 0, tzinfo=UTC)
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
    )
    entry.add_to_hass(hass)

    with (
        patch(
            "custom_components.firewalla_local.coordinator.dt_util.utcnow",
            return_value=refresh_timestamp,
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.async_get_runtime_init_payload",
            new=AsyncMock(return_value=_runtime_payload()),
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.build_runtime_snapshot",
            return_value=_snapshot_with_monitoring(with_speed_test=True),
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    registry = er.async_get(hass)
    system_state = _state_for_unique_suffix(
        hass, "binary_sensor", "_system_status_binary_sensor"
    )
    download_state = _state_for_unique_suffix(
        hass, "sensor", "_speed_test_download_wan-1_sensor"
    )
    upload_state = _state_for_unique_suffix(
        hass, "sensor", "_speed_test_upload_wan-1_sensor"
    )
    latency_state = _state_for_unique_suffix(
        hass, "sensor", "_speed_test_latency_wan-1_sensor"
    )
    secondary_download_state = _state_for_unique_suffix(
        hass, "sensor", "_speed_test_download_wan-2_sensor"
    )

    assert system_state is not None
    assert system_state.name == "Firewalla System Status"
    assert system_state.state == STATE_ON
    attribute_keys = list(system_state.attributes)
    assert system_state.attributes[ATTR_PURPOSE] == TRANS_KEY_PURPOSE_SYSTEM_BOOT_STATUS
    assert system_state.attributes[ATTR_INTEGRATION] == DOMAIN
    assert system_state.attributes[ATTR_SYSTEM_BOOT_COMPLETE] is True
    assert attribute_keys.index(
        ATTR_SYSTEM_BOX_IMAGE_VERSION
    ) + 1 == attribute_keys.index(ATTR_SYSTEM_SOFTWARE_VERSION)
    assert system_state.attributes[ATTR_SYSTEM_BOX_IMAGE_CODENAME] == "bionic"
    assert (
        system_state.attributes[ATTR_SYSTEM_BOX_IMAGE_VERSION]
        == "Ubuntu 18.04 LTS (Bionic Beaver)"
    )
    assert system_state.attributes[ATTR_SYSTEM_WAN_IP] == "23.245.207.179"
    assert system_state.attributes[ATTR_SYSTEM_WAN_IPS] == {
        "eth0": "23.245.207.179",
        "eth1": "23.245.207.180",
    }
    assert system_state.attributes[ATTR_SYSTEM_CURRENT_WAN_USAGE] == {
        "WAN-ONE": {"download_bytes": 3072, "upload_bytes": 1280},
        "WAN-TWO": {"download_bytes": 900, "upload_bytes": 450},
    }
    assert system_state.attributes[ATTR_SYSTEM_CPU_USAGE_1M] == 42.1
    assert system_state.attributes[ATTR_SYSTEM_MEMORY_USAGE_PERCENT] == 76.4
    assert system_state.attributes[ATTR_SYSTEM_MEMORY_FREE_MB] == 911.8
    assert (
        system_state.attributes[ATTR_SYSTEM_RUNTIME_DATA_UPDATED_AT]
        == refresh_timestamp.isoformat()
    )
    assert system_state.attributes[ATTR_SYSTEM_UPTIME] == "262d 15h 02m"
    assert system_state.attributes[ATTR_SYSTEM_UPTIME_SECONDS] == 22690936
    assert system_state.attributes[ATTR_SYSTEM_DISK_USAGE_PERCENT_BY_MOUNT] == {
        "/": 29,
        "/boot": 18,
        "/boot/efi": 1,
        "/var/lib/docker": 3,
        "/log": 80,
        "/data": 6,
    }
    assert system_state.attributes[ATTR_SYSTEM_CLOUD_CONNECTED] is True
    assert system_state.attributes[ATTR_SYSTEM_HOSTS_TOTAL] == 3
    assert system_state.attributes[ATTR_SYSTEM_HOSTS_ONLINE] == 2
    assert system_state.attributes[ATTR_SYSTEM_HOSTS_OFFLINE] == 1
    assert system_state.attributes[ATTR_SYSTEM_DDNS] == "box.example.firewalla.org"
    assert system_state.attributes[ATTR_SYSTEM_FIRMWARE_RELEASE_TYPE] == "alpha"
    assert system_state.attributes[ATTR_SYSTEM_SOFTWARE_VERSION] == "1.0.0"

    system_entry = next(
        entry
        for entry in registry.entities.values()
        if entry.unique_id.endswith("_system_status_binary_sensor")
    )
    assert system_entry is not None
    assert system_entry.unique_id.endswith("_system_status_binary_sensor")

    assert download_state is not None
    assert download_state.name == "Firewalla WAN-ONE Speed test download"
    assert float(download_state.state) == pytest.approx(507.17651748657227)
    assert download_state.attributes[ATTR_PURPOSE] == TRANS_KEY_PURPOSE_SPEED_TEST
    assert download_state.attributes[ATTR_INTEGRATION] == DOMAIN
    assert download_state.attributes[ATTR_SPEED_TEST_ISP] == "Atlantic Broadband"
    assert download_state.attributes[ATTR_SPEED_TEST_PUBLIC_IP] == "23.245.207.179"
    assert download_state.attributes[ATTR_SPEED_TEST_UPLOAD] == 49.001976013183594
    assert download_state.attributes[ATTR_SPEED_TEST_LATENCY] == 29.107863
    assert download_state.attributes[ATTR_SPEED_TEST_JITTER] == 1.703425
    assert download_state.attributes[ATTR_SPEED_TEST_PACKET_LOSS] == -1
    assert (
        download_state.attributes[ATTR_SPEED_TEST_DOWNLOAD_MBYTES] == 276.21396827697754
    )
    assert (
        download_state.attributes[ATTR_SPEED_TEST_UPLOAD_MBYTES] == 60.733930587768555
    )
    assert download_state.attributes[ATTR_SPEED_TEST_SERVER_COUNTRY] == "United States"
    assert (
        download_state.attributes[ATTR_SPEED_TEST_SERVER_HOST]
        == "speedtest-cmh.dish-wireless.com:8080"
    )
    assert download_state.attributes[ATTR_SPEED_TEST_SERVER_ID] == "53971"
    assert download_state.attributes[ATTR_SPEED_TEST_SERVER_LOCATION] == "Columbus, OH"
    assert download_state.attributes[ATTR_SPEED_TEST_SERVER_SPONSOR] == "Boost Mobile"
    assert download_state.attributes[ATTR_SPEED_TEST_MANUAL] is True
    assert download_state.attributes[ATTR_SPEED_TEST_SUCCESS] is True
    assert download_state.attributes[ATTR_SPEED_TEST_VENDOR] == "ookla"
    assert download_state.attributes[ATTR_SPEED_TEST_WAN_NAME] == "WAN-ONE"
    assert download_state.attributes[ATTR_SPEED_TEST_WAN_UUID] == "wan-1"
    assert (
        download_state.attributes[ATTR_SPEED_TEST_TESTED_AT]
        == datetime.fromtimestamp(1774293094.481, UTC).isoformat()
    )
    assert (
        download_state.attributes[ATTR_SPEED_TEST_TESTED_AT_TIMESTAMP] == 1774293094.481
    )

    assert upload_state.name == "Firewalla WAN-ONE Speed test upload"
    assert float(upload_state.state) == pytest.approx(49.001976013183594)
    assert upload_state.attributes[ATTR_SPEED_TEST_WAN_NAME] == "WAN-ONE"

    assert latency_state.name == "Firewalla WAN-ONE Speed test latency"
    assert float(latency_state.state) == pytest.approx(29.107863)
    assert latency_state.attributes[ATTR_SPEED_TEST_WAN_UUID] == "wan-1"

    assert secondary_download_state.name == "Firewalla WAN-TWO Speed test download"
    assert float(secondary_download_state.state) == pytest.approx(301.5)
    assert secondary_download_state.attributes[ATTR_SPEED_TEST_WAN_NAME] == "WAN-TWO"
    assert secondary_download_state.attributes[ATTR_SPEED_TEST_WAN_UUID] == "wan-2"

    speed_test_entries = [
        entry
        for entry in registry.entities.values()
        if entry.domain == "sensor" and "_speed_test_" in entry.unique_id
    ]
    assert len(speed_test_entries) == 6
    assert all(
        "latest_speed_test_download" not in entry.unique_id
        for entry in speed_test_entries
    )


async def test_sensor_setup_exposes_wan_internet_quality_entities(
    hass: HomeAssistant,
) -> None:
    """Test the sensor platform exposes WAN-scoped internet-quality entities."""
    refresh_timestamp = datetime(2026, 4, 2, 12, 0, tzinfo=UTC)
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
    )
    entry.add_to_hass(hass)

    with (
        patch(
            "custom_components.firewalla_local.coordinator.dt_util.utcnow",
            return_value=refresh_timestamp,
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.async_get_runtime_init_payload",
            new=AsyncMock(return_value=_runtime_payload()),
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.build_runtime_snapshot",
            return_value=_snapshot_with_monitoring(with_speed_test=True),
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.async_get_internet_quality_payload",
            new=AsyncMock(
                return_value={
                    "metric:monitor:raw:ping:1.1.1.1:wan-1": {
                        "1774293094": {
                            "stat": {
                                "lossrate": 0.0017,
                                "max": 73.7,
                                "mean": 22.2,
                                "median": 21,
                                "min": 19.2,
                            }
                        }
                    },
                    "metric:monitor:raw:ping:1.1.1.1:wan-2": {
                        "1774293000": {
                            "stat": {
                                "lossrate": 0,
                                "max": 45,
                                "mean": 18.75,
                                "median": 18,
                                "min": 15,
                            }
                        }
                    },
                }
            ),
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        await entry.runtime_data.coordinator.async_refresh()
        await hass.async_block_till_done()

    registry = er.async_get(hass)
    latency_state = _state_for_unique_suffix(
        hass, "sensor", "_internet_quality_ping_latency_wan-1_sensor"
    )
    loss_state = _state_for_unique_suffix(
        hass, "sensor", "_internet_quality_ping_packet_loss_wan-1_sensor"
    )
    secondary_latency_state = _state_for_unique_suffix(
        hass, "sensor", "_internet_quality_ping_latency_wan-2_sensor"
    )

    assert latency_state.name == "Firewalla WAN-ONE Ping latency"
    assert float(latency_state.state) == pytest.approx(22.2)
    assert latency_state.attributes[ATTR_PURPOSE] == TRANS_KEY_PURPOSE_INTERNET_QUALITY
    assert latency_state.attributes[ATTR_INTERNET_QUALITY_PING_TARGET] == "1.1.1.1"
    assert latency_state.attributes[ATTR_INTERNET_QUALITY_PING_LATENCY] == 22.2
    assert latency_state.attributes[ATTR_INTERNET_QUALITY_PING_LATENCY_MAX] == 73.7
    assert latency_state.attributes[ATTR_INTERNET_QUALITY_PING_LATENCY_MEDIAN] == 21
    assert latency_state.attributes[ATTR_INTERNET_QUALITY_PING_LATENCY_MIN] == 19.2
    assert latency_state.attributes[ATTR_INTERNET_QUALITY_PING_PACKET_LOSS] == 0.17
    assert latency_state.attributes[ATTR_INTERNET_QUALITY_WAN_NAME] == "WAN-ONE"
    assert latency_state.attributes[ATTR_INTERNET_QUALITY_WAN_UUID] == "wan-1"
    assert latency_state.attributes[ATTR_INTERNET_QUALITY_SAMPLED_AT] == (
        datetime.fromtimestamp(1774293094, UTC).isoformat()
    )
    assert (
        latency_state.attributes[ATTR_INTERNET_QUALITY_SAMPLED_AT_TIMESTAMP]
        == 1774293094
    )

    assert loss_state.name == "Firewalla WAN-ONE Ping packet loss"
    assert float(loss_state.state) == pytest.approx(0.17)
    assert loss_state.attributes[ATTR_INTERNET_QUALITY_WAN_UUID] == "wan-1"

    assert secondary_latency_state.name == "Firewalla WAN-TWO Ping latency"
    assert float(secondary_latency_state.state) == pytest.approx(18.75)
    assert (
        secondary_latency_state.attributes[ATTR_INTERNET_QUALITY_WAN_NAME] == "WAN-TWO"
    )

    quality_entries = [
        entry
        for entry in registry.entities.values()
        if entry.domain == "sensor" and "_internet_quality_" in entry.unique_id
    ]
    assert len(quality_entries) == 4


async def test_sensor_setup_handles_missing_wan_speed_test_history(
    hass: HomeAssistant,
) -> None:
    """Test WAN-scoped speed-test sensors stay present with no data history."""
    refresh_timestamp = datetime(2026, 4, 2, 12, 5, tzinfo=UTC)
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
    )
    entry.add_to_hass(hass)

    with (
        patch(
            "custom_components.firewalla_local.coordinator.dt_util.utcnow",
            return_value=refresh_timestamp,
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.async_get_runtime_init_payload",
            new=AsyncMock(return_value=_runtime_payload()),
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.build_runtime_snapshot",
            return_value=_snapshot_with_monitoring(with_speed_test=False),
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    system_state = _state_for_unique_suffix(
        hass, "binary_sensor", "_system_status_binary_sensor"
    )
    download_state = _state_for_unique_suffix(
        hass, "sensor", "_speed_test_download_wan-1_sensor"
    )
    upload_state = _state_for_unique_suffix(
        hass, "sensor", "_speed_test_upload_wan-1_sensor"
    )
    latency_state = _state_for_unique_suffix(
        hass, "sensor", "_speed_test_latency_wan-1_sensor"
    )

    assert system_state is not None
    assert system_state.state == STATE_ON
    assert system_state.attributes[ATTR_PURPOSE] == TRANS_KEY_PURPOSE_SYSTEM_BOOT_STATUS
    assert system_state.attributes[ATTR_INTEGRATION] == DOMAIN
    assert system_state.attributes[ATTR_SYSTEM_BOOT_COMPLETE] is False
    assert system_state.attributes[ATTR_SYSTEM_BOX_IMAGE_CODENAME] == "bionic"
    assert (
        system_state.attributes[ATTR_SYSTEM_BOX_IMAGE_VERSION]
        == "Ubuntu 18.04 LTS (Bionic Beaver)"
    )
    assert system_state.attributes[ATTR_SYSTEM_WAN_IP] == "23.245.207.179"
    assert system_state.attributes[ATTR_SYSTEM_WAN_IPS] == {
        "eth0": "23.245.207.179",
        "eth1": "23.245.207.180",
    }
    assert system_state.attributes[ATTR_SYSTEM_CURRENT_WAN_USAGE] == {
        "WAN-ONE": {"download_bytes": 3072, "upload_bytes": 1280},
        "WAN-TWO": {"download_bytes": 900, "upload_bytes": 450},
    }
    assert system_state.attributes[ATTR_SYSTEM_CPU_USAGE_1M] == 22.5
    assert system_state.attributes[ATTR_SYSTEM_MEMORY_USAGE_PERCENT] == 25.0
    assert system_state.attributes[ATTR_SYSTEM_MEMORY_FREE_MB] == 750.0
    assert (
        system_state.attributes[ATTR_SYSTEM_RUNTIME_DATA_UPDATED_AT]
        == refresh_timestamp.isoformat()
    )
    assert system_state.attributes[ATTR_SYSTEM_UPTIME] is None
    assert system_state.attributes[ATTR_SYSTEM_UPTIME_SECONDS] is None
    assert system_state.attributes[ATTR_SYSTEM_DISK_USAGE_PERCENT_BY_MOUNT] == {
        "/": 29,
        "/boot": 18,
        "/boot/efi": 1,
        "/var/lib/docker": 3,
        "/log": 80,
        "/data": 6,
    }
    assert system_state.attributes[ATTR_SYSTEM_CLOUD_CONNECTED] is False
    assert system_state.attributes[ATTR_SYSTEM_HOSTS_TOTAL] == 3
    assert system_state.attributes[ATTR_SYSTEM_HOSTS_ONLINE] == 2
    assert system_state.attributes[ATTR_SYSTEM_HOSTS_OFFLINE] == 1
    assert system_state.attributes[ATTR_SYSTEM_DDNS] is None
    assert system_state.attributes[ATTR_SYSTEM_FIRMWARE_RELEASE_TYPE] is None
    assert system_state.attributes[ATTR_SYSTEM_SOFTWARE_VERSION] == "1.0.0"

    assert download_state.state == "unknown"
    assert download_state.name == "Firewalla WAN-ONE Speed test download"
    assert download_state.attributes[ATTR_PURPOSE] == TRANS_KEY_PURPOSE_SPEED_TEST
    assert download_state.attributes[ATTR_INTEGRATION] == DOMAIN
    assert download_state.attributes[ATTR_SPEED_TEST_WAN_NAME] == "WAN-ONE"
    assert download_state.attributes[ATTR_SPEED_TEST_WAN_UUID] == "wan-1"
    assert upload_state.state == "unknown"
    assert latency_state.state == "unknown"


async def test_sensor_setup_exposes_watched_user_usage_sensor(
    hass: HomeAssistant,
) -> None:
    """Test a selected watched user becomes a today-usage sensor."""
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
        options={CONF_WATCHED_USERS: ["21"]},
    )
    entry.add_to_hass(hass)

    snapshot = FirewallaRuntimeSnapshot(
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
        hosts=(
            FirewallaHostRuntime(
                mac="AA:BB:CC:DD:EE:01",
                host_name="Kaden Phone",
                ip_address="192.168.200.25",
                group_name="KADEN's Devices",
                network_name=None,
                connection_type=None,
                last_active=1774287984.272,
                download_bytes=None,
                upload_bytes=None,
                stale=False,
                user_ids=("21",),
            ),
            FirewallaHostRuntime(
                mac="AA:BB:CC:DD:EE:02",
                host_name="Kaden Chromebook",
                ip_address="192.168.200.26",
                group_name="KADEN's Devices",
                network_name=None,
                connection_type=None,
                last_active=1774287000.1,
                download_bytes=None,
                upload_bytes=None,
                stale=False,
                user_ids=("21",),
            ),
        ),
        users=(
            FirewallaUserRuntime(
                user_id="21",
                name="KADEN",
                affiliated_group_id="10",
                affiliated_group_name="KADEN's Devices",
                total_minutes_today=410,
                unique_minutes_today=381,
                app_usage_today=(
                    FirewallaUserAppUsage(
                        app_id="youtube",
                        category="av",
                        total_minutes=47,
                        unique_minutes=44,
                    ),
                    FirewallaUserAppUsage(
                        app_id="roblox",
                        category="games",
                        total_minutes=23,
                        unique_minutes=20,
                    ),
                ),
            ),
        ),
    )

    with (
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

    registry = er.async_get(hass)
    watched_user_entry = next(
        entity_entry
        for entity_entry in er.async_entries_for_config_entry(registry, entry.entry_id)
        if entity_entry.unique_id.endswith("_21_sensor")
    )
    watched_user_state = hass.states.get(watched_user_entry.entity_id)
    assert watched_user_state is not None
    assert watched_user_state.name is not None
    assert "KADEN" in watched_user_state.name
    assert watched_user_state.state == "410"
    assert (
        watched_user_state.attributes[ATTR_PURPOSE]
        == TRANS_KEY_PURPOSE_WATCHED_USER_USAGE
    )
    assert watched_user_state.attributes[ATTR_INTEGRATION] == DOMAIN
    assert (
        watched_user_state.attributes[ATTR_WATCHED_USER_ASSOCIATED_HOST_GROUP]
        == "KADEN"
    )
    assert watched_user_state.attributes[ATTR_WATCHED_USER_ASSOCIATED_HOSTS] == [
        "Kaden Chromebook",
        "Kaden Phone",
    ]
    assert watched_user_state.attributes[ATTR_WATCHED_USER_ASSOCIATED_HOST_COUNT] == 2
    assert watched_user_state.attributes[ATTR_WATCHED_USER_UNIQUE_USAGE_TODAY] == 381
    assert watched_user_state.attributes[ATTR_WATCHED_USER_APP_USAGE_BY_APP] == {
        "youtube": 47,
        "roblox": 23,
    }
    assert (
        watched_user_state.attributes[ATTR_WATCHED_USER_LAST_ACTIVE]
        == datetime.fromtimestamp(1774287984.272, UTC).isoformat()
    )
    assert (
        watched_user_state.attributes[ATTR_WATCHED_USER_LAST_ACTIVE_TIMESTAMP]
        == 1774287984.272
    )


async def test_watched_user_sensor_name_updates_after_user_rename(
    hass: HomeAssistant,
) -> None:
    """Test watched-user friendly names track app-side renames after refresh."""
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
        options={CONF_WATCHED_USERS: ["21"]},
    )
    entry.add_to_hass(hass)

    initial_snapshot = FirewallaRuntimeSnapshot(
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
        hosts=(_box_host(),),
        users=(
            FirewallaUserRuntime(
                user_id="21",
                name="KADEN",
                affiliated_group_id="10",
                affiliated_group_name="KADEN's Devices",
                total_minutes_today=410,
                unique_minutes_today=381,
            ),
        ),
    )
    renamed_snapshot = FirewallaRuntimeSnapshot(
        appliance_identity=initial_snapshot.appliance_identity,
        appliance_runtime=initial_snapshot.appliance_runtime,
        policy_rules=(),
        exception_rule_count=0,
        hosts=(_box_host(),),
        users=(
            FirewallaUserRuntime(
                user_id="21",
                name="KADEN JR",
                affiliated_group_id="10",
                affiliated_group_name="KADEN's Devices",
                total_minutes_today=410,
                unique_minutes_today=381,
            ),
        ),
    )

    with (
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

        registry = er.async_get(hass)
        watched_user_entry = next(
            entity_entry
            for entity_entry in er.async_entries_for_config_entry(
                registry, entry.entry_id
            )
            if entity_entry.unique_id.endswith("_21_sensor")
        )

        initial_state = hass.states.get(watched_user_entry.entity_id)
        assert initial_state is not None
        assert initial_state.name is not None
        assert "KADEN" in initial_state.name

        await entry.runtime_data.coordinator.async_refresh()
        await hass.async_block_till_done()

    renamed_state = hass.states.get(watched_user_entry.entity_id)
    assert renamed_state is not None
    assert renamed_state.name is not None
    assert "KADEN JR" in renamed_state.name


async def test_sensor_setup_derives_watched_user_totals_and_group_associations(
    hass: HomeAssistant,
) -> None:
    """Test watched-user sensors derive missing totals and group-linked hosts."""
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
        options={CONF_WATCHED_USERS: ["23"]},
    )
    entry.add_to_hass(hass)

    snapshot = FirewallaRuntimeSnapshot(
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
        hosts=(
            FirewallaHostRuntime(
                mac="AA:BB:CC:DD:EE:23",
                host_name="Payton iPad",
                ip_address="192.168.200.27",
                group_name="PAYTON's Devices",
                network_name=None,
                connection_type=None,
                last_active=1774288123.5,
                download_bytes=None,
                upload_bytes=None,
                stale=False,
                group_ids=("11",),
            ),
        ),
        users=(
            FirewallaUserRuntime(
                user_id="23",
                name="PAYTON",
                affiliated_group_id="11",
                affiliated_group_name="PAYTON's Devices",
                total_minutes_today=None,
                unique_minutes_today=None,
                app_usage_today=(
                    FirewallaUserAppUsage(
                        app_id="instagram",
                        category="social",
                        total_minutes=42,
                        unique_minutes=40,
                    ),
                    FirewallaUserAppUsage(
                        app_id="facebook",
                        category="social",
                        total_minutes=2,
                        unique_minutes=2,
                    ),
                    FirewallaUserAppUsage(
                        app_id="youtube",
                        category="av",
                        total_minutes=0,
                        unique_minutes=0,
                    ),
                ),
            ),
        ),
    )

    with (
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

    registry = er.async_get(hass)
    watched_user_entry = next(
        entity_entry
        for entity_entry in er.async_entries_for_config_entry(registry, entry.entry_id)
        if entity_entry.unique_id.endswith("_23_sensor")
    )
    watched_user_state = hass.states.get(watched_user_entry.entity_id)

    assert watched_user_state is not None
    assert watched_user_state.state == "44"
    assert (
        watched_user_state.attributes[ATTR_WATCHED_USER_ASSOCIATED_HOST_GROUP]
        == "PAYTON"
    )
    assert watched_user_state.attributes[ATTR_WATCHED_USER_ASSOCIATED_HOSTS] == [
        "Payton iPad"
    ]
    assert watched_user_state.attributes[ATTR_WATCHED_USER_ASSOCIATED_HOST_COUNT] == 1
    assert watched_user_state.attributes[ATTR_WATCHED_USER_UNIQUE_USAGE_TODAY] == 42
    assert watched_user_state.attributes[ATTR_WATCHED_USER_APP_USAGE_BY_APP] == {
        "instagram": 42,
        "facebook": 2,
    }
    assert (
        watched_user_state.attributes[ATTR_WATCHED_USER_LAST_ACTIVE]
        == datetime.fromtimestamp(1774288123.5, UTC).isoformat()
    )


async def test_system_status_device_counts_use_recent_activity_not_stale_only(
    hass: HomeAssistant,
) -> None:
    """Test device summary uses host recency when stale is not informative."""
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
    )
    entry.add_to_hass(hass)

    snapshot = FirewallaRuntimeSnapshot(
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
        hosts=(
            FirewallaHostRuntime(
                mac="AA:BB:CC:DD:EE:01",
                host_name="Recent 1",
                ip_address="192.168.200.11",
                group_name=None,
                network_name=None,
                connection_type=None,
                last_active=10_000.0,
                download_bytes=None,
                upload_bytes=None,
                stale=False,
            ),
            FirewallaHostRuntime(
                mac="AA:BB:CC:DD:EE:02",
                host_name="Recent 2",
                ip_address="192.168.200.12",
                group_name=None,
                network_name=None,
                connection_type=None,
                last_active=9_760.0,
                download_bytes=None,
                upload_bytes=None,
                stale=False,
            ),
            FirewallaHostRuntime(
                mac="AA:BB:CC:DD:EE:03",
                host_name="Older 1",
                ip_address="192.168.200.13",
                group_name=None,
                network_name=None,
                connection_type=None,
                last_active=9_000.0,
                download_bytes=None,
                upload_bytes=None,
                stale=False,
            ),
            FirewallaHostRuntime(
                mac="AA:BB:CC:DD:EE:04",
                host_name="Older 2",
                ip_address="192.168.200.14",
                group_name=None,
                network_name=None,
                connection_type=None,
                last_active=8_000.0,
                download_bytes=None,
                upload_bytes=None,
                stale=False,
            ),
        ),
    )

    with (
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

    system_state = _state_for_unique_suffix(
        hass, "binary_sensor", "_system_status_binary_sensor"
    )

    assert system_state is not None
    assert system_state.attributes[ATTR_SYSTEM_HOSTS_TOTAL] == 4
    assert system_state.attributes[ATTR_SYSTEM_HOSTS_ONLINE] == 2
    assert system_state.attributes[ATTR_SYSTEM_HOSTS_OFFLINE] == 2


def _snapshot_with_hosts(*hosts: FirewallaHostRuntime) -> FirewallaRuntimeSnapshot:
    """Return a minimal runtime snapshot carrying the given hosts."""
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


async def test_ap_sensors_three_band_and_two_band_and_reconcile(
    hass: HomeAssistant,
) -> None:
    """Test per-AP sensors across 3-band and 2-band APs and D12 reconcile."""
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
        options={},
    )
    entry.add_to_hass(hass)

    payload: dict[str, object] = {
        "policyRules": [],
        "networkConfig": {
            "apc": {
                "assets": {
                    "02:00:00:00:01:01": {
                        "model": "fwap-D",
                        "sysConfig": {"name": "Lab AP"},
                    },
                    "02:00:00:00:02:01": {
                        "model": "fwap-C",
                        "sysConfig": {"name": "Office AP"},
                    },
                }
            }
        },
        "assets": {
            "02:00:00:00:01:01": {
                "cpu": 30.04,
                "freeMem": 0.4248,
                "ts": 1700003642,
                "sysUptime": 3600,
                "latencyToController": 1.214,
                "activeUplink": "eth1.32",
                "eths": {
                    "eth1": {"connected": True, "linkSpeed": 2500},
                },
                "channelUtilization": {"2g": 67, "5g": 77, "6g": 100},
                "wifis": {
                    "wifi0": {"band": "2g", "temp": 42},
                    "wifi1": {"band": "5g", "temp": 46},
                    "wifi2": {"band": "6g", "temp": 49},
                },
            },
            "02:00:00:00:02:01": {
                "cpu": 18,
                "freeMem": 0.5,
                "ts": 1700003600,
                "sysUptime": 1800,
                "latencyToController": 4.5,
                "eths": {"eth0": {"connected": False}},
                "channelUtilization": {"2g": 25, "5g": 40},
                "wifis": {
                    "wifi0": {"band": "2g", "temp": 39},
                    "wifi1": {"band": "5g", "temp": 43},
                },
            },
        },
        "hosts": [
            {
                "mac": "02:00:00:00:AA:01",
                "staInfo": {"assetUID": "02:00:00:00:01:01", "band": "6g"},
            },
            {
                "mac": "02:00:00:00:AA:02",
                "staInfo": {"assetUID": "02:00:00:00:01:01", "band": "5g"},
            },
        ],
    }

    with (
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.async_get_runtime_init_payload",
            new=AsyncMock(return_value=payload),
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.build_runtime_snapshot",
            return_value=_snapshot_with_hosts(_box_host()),
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    registry = er.async_get(hass)

    # 3-band AP (Lab AP) enabled sensors
    clients = _state_for_unique_suffix(
        hass, "sensor", "_ap_02:00:00:00:01:01_clients_sensor"
    )
    assert clients.name == "Lab AP Clients"
    assert clients.state == "2"

    util_6g = _state_for_unique_suffix(
        hass, "sensor", "_ap_02:00:00:00:01:01_channel_utilization_6g_sensor"
    )
    assert util_6g.name == "Lab AP Channel utilization 6 GHz"
    assert util_6g.state == "100"
    assert util_6g.attributes["unit_of_measurement"] == PERCENTAGE
    assert util_6g.attributes["state_class"] == "measurement"

    temp_2g = _state_for_unique_suffix(
        hass, "sensor", "_ap_02:00:00:00:01:01_radio_temperature_2g_sensor"
    )
    assert temp_2g.name == "Lab AP Radio temperature 2.4 GHz"
    assert temp_2g.state == "42"
    assert temp_2g.attributes["device_class"] == "temperature"
    assert temp_2g.attributes["unit_of_measurement"] == UnitOfTemperature.CELSIUS

    cpu = _state_for_unique_suffix(
        hass, "sensor", "_ap_02:00:00:00:01:01_cpu_usage_sensor"
    )
    assert cpu.name == "Lab AP CPU usage"
    assert float(cpu.state) == pytest.approx(30.04)
    assert cpu.attributes["unit_of_measurement"] == PERCENTAGE

    free_mem = _state_for_unique_suffix(
        hass, "sensor", "_ap_02:00:00:00:01:01_free_memory_sensor"
    )
    assert free_mem.name == "Lab AP Free memory"
    assert float(free_mem.state) == pytest.approx(42.5)

    uptime = _state_for_unique_suffix(
        hass, "sensor", "_ap_02:00:00:00:01:01_uptime_sensor"
    )
    assert uptime.name == "Lab AP Uptime"
    assert uptime.state == datetime.fromtimestamp(1700000040, UTC).isoformat()
    assert uptime.attributes["device_class"] == "timestamp"

    latency = _state_for_unique_suffix(
        hass, "sensor", "_ap_02:00:00:00:01:01_latency_sensor"
    )
    assert latency.name == "Lab AP Latency to Firewalla"
    assert float(latency.state) == pytest.approx(1.214)
    assert latency.attributes["device_class"] == "duration"
    assert latency.attributes["unit_of_measurement"] == UnitOfTime.MILLISECONDS

    uplink = _state_for_unique_suffix(
        hass, "sensor", "_ap_02:00:00:00:01:01_uplink_speed_sensor"
    )
    assert uplink.name == "Lab AP Uplink speed"
    assert uplink.state == "2500"
    assert uplink.attributes["device_class"] == "data_rate"
    assert (
        uplink.attributes["unit_of_measurement"] == UnitOfDataRate.MEGABITS_PER_SECOND
    )

    # Categories & disabled-by-default check
    clients_entry = registry.async_get(clients.entity_id)
    util_entry = registry.async_get(util_6g.entity_id)
    temp_entry = registry.async_get(temp_2g.entity_id)
    cpu_entry = registry.async_get(cpu.entity_id)
    assert clients_entry is not None and clients_entry.entity_category is None
    assert util_entry is not None and util_entry.entity_category is None
    assert (
        temp_entry is not None
        and temp_entry.entity_category == EntityCategory.DIAGNOSTIC
    )
    assert (
        cpu_entry is not None and cpu_entry.entity_category == EntityCategory.DIAGNOSTIC
    )

    band_clients_6g_entry = next(
        e
        for e in registry.entities.values()
        if e.unique_id.endswith("_ap_02:00:00:00:01:01_clients_6g_sensor")
    )
    assert band_clients_6g_entry.disabled_by == RegistryEntryDisabler.INTEGRATION
    assert band_clients_6g_entry.entity_category is None

    # Enable per-band clients sensor and reload to verify its value
    registry.async_update_entity(band_clients_6g_entry.entity_id, disabled_by=None)
    with (
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.async_get_runtime_init_payload",
            new=AsyncMock(return_value=payload),
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.build_runtime_snapshot",
            return_value=_snapshot_with_hosts(_box_host()),
        ),
    ):
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()

    band_clients_6g_state = hass.states.get(band_clients_6g_entry.entity_id)
    assert band_clients_6g_state is not None
    assert band_clients_6g_state.state == "1"

    # 2-band AP (Office AP) has no 6 GHz entities at all
    assert not any(
        e.unique_id.startswith(f"{entry.entry_id}_ap_02:00:00:00:02:01_")
        and "_6g_" in e.unique_id
        for e in registry.entities.values()
    )
    office_clients = _state_for_unique_suffix(
        hass, "sensor", "_ap_02:00:00:00:02:01_clients_sensor"
    )
    assert office_clients.state == "0"

    # D12 reconcile: keep Lab AP, remove Office AP
    await entry.runtime_data.integration_manager.async_reconcile_ap_entities(
        ("02:00:00:00:01:01",)
    )
    assert registry.async_get(clients.entity_id) is not None
    assert registry.async_get(cpu.entity_id) is not None
    assert registry.async_get(util_6g.entity_id) is not None
    assert registry.async_get(band_clients_6g_entry.entity_id) is not None
    assert registry.async_get(office_clients.entity_id) is None


async def test_ap_sensors_missing_live_data_and_missing_values(
    hass: HomeAssistant,
) -> None:
    """Test D14 Clients availability and unavailable/unknown for missing live data."""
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
        options={},
    )
    entry.add_to_hass(hass)

    # Case 1: AP present with no live assets, staInfo unmatched -> Clients available
    # (unknown), live sensors unavailable, no per-band sensors.
    payload: dict[str, object] = {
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
                        "sysConfig": {"name": "Partial AP"},
                    },
                }
            }
        },
        "assets": {
            "02:00:00:00:01:02": {
                "wifis": {"wifi0": {"band": "2g"}},
            }
        },
        "hosts": [
            {
                "mac": "02:00:00:00:AA:01",
                "staInfo": {"assetUID": "unmatched-uid", "band": "2g"},
            }
        ],
    }

    with (
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.async_get_runtime_init_payload",
            new=AsyncMock(return_value=payload),
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.build_runtime_snapshot",
            return_value=_snapshot_with_hosts(_box_host()),
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    lab_clients = _state_for_unique_suffix(
        hass, "sensor", "_ap_02:00:00:00:01:01_clients_sensor"
    )
    assert lab_clients.state == STATE_UNKNOWN
    lab_cpu = _state_for_unique_suffix(
        hass, "sensor", "_ap_02:00:00:00:01:01_cpu_usage_sensor"
    )
    assert lab_cpu.state == STATE_UNAVAILABLE

    partial_cpu = _state_for_unique_suffix(
        hass, "sensor", "_ap_02:00:00:00:01:02_cpu_usage_sensor"
    )
    assert partial_cpu.state == STATE_UNKNOWN
    partial_temp = _state_for_unique_suffix(
        hass, "sensor", "_ap_02:00:00:00:01:02_radio_temperature_2g_sensor"
    )
    assert partial_temp.state == STATE_UNKNOWN


async def test_ap_sensors_absent_when_no_aps(hass: HomeAssistant) -> None:
    """Test no AP sensors are created when apc.assets is empty."""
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
        options={},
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

    assert [
        e
        for e in er.async_get(hass).entities.values()
        if e.domain == "sensor" and "_ap_" in e.unique_id
    ] == []


async def test_ssid_sensors_disabled_by_default_summed_and_reconciled(
    hass: HomeAssistant,
) -> None:
    """Test per-SSID per-band sensors: gate, active-band default, sums, reconcile."""
    payload: dict[str, object] = {
        "policyRules": [],
        "networkConfig": {
            "apc": {
                "assets": {
                    "02:00:00:00:01:01": {
                        "model": "fwap-D",
                        "sysConfig": {"name": "AP1"},
                    },
                    "02:00:00:00:02:01": {
                        "model": "fwap-D",
                        "sysConfig": {"name": "AP2"},
                    },
                },
                "profile": {
                    "ssid-uuid-1": {"ssid": "TestNet", "band": "2.4g+5g+6g"},
                    "ssid-uuid-2": {"ssid": "TestGuest", "band": "2.4g"},
                },
            }
        },
        "assets": {
            "02:00:00:00:01:01": {
                "aps": {
                    "ath0": {
                        "ssid": "TestNet",
                        "band": "2g",
                        "txBytes": 1200,
                        "rxBytes": 800,
                    },
                    "ath2": {
                        "ssid": "TestNet",
                        "band": "6g",
                        "txBytes": 5000,
                        "rxBytes": 7000,
                    },
                }
            },
            "02:00:00:00:02:01": {
                "aps": {
                    "ath0": {
                        "ssid": "TestNet",
                        "band": "2g",
                        "txBytes": 300,
                        "rxBytes": 400,
                    },
                    "ath1": {
                        "ssid": "TestGuest",
                        "band": "2g",
                        "txBytes": 50,
                        "rxBytes": 90,
                    },
                }
            },
        },
        "hosts": [
            {
                "mac": "02:00:00:00:AA:01",
                "staInfo": {"assetUID": "02:00:00:00:01:01", "ssid": "TestNet"},
            },
            {
                "mac": "02:00:00:00:AA:02",
                "staInfo": {"assetUID": "02:00:00:00:02:01", "ssid": "TestNet"},
            },
        ],
    }

    # Gate off: no SSID sensors created.
    disabled_entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="license-disabled",
        title="Firewalla Disabled",
        data={
            CONF_LICENSE: "license-disabled",
            CONF_HOST: "192.168.200.2",
            CONF_GID: "gid-2",
            CONF_EID: "eid-2",
            CONF_AID: "aid-2",
            CONF_SYMMETRIC_KEY: "symmetric-key",
        },
        options={CONF_ENABLE_SSID_ENTITIES: False},
    )
    disabled_entry.add_to_hass(hass)
    with (
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.async_get_runtime_init_payload",
            new=AsyncMock(return_value=payload),
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.build_runtime_snapshot",
            return_value=_snapshot_with_hosts(_box_host()),
        ),
    ):
        assert await hass.config_entries.async_setup(disabled_entry.entry_id)
        await hass.async_block_till_done()

    registry = er.async_get(hass)
    assert not any(
        e.unique_id.startswith(f"{disabled_entry.entry_id}_ssid_")
        for e in registry.entities.values()
    )

    # Gate on: pre-seed retired aggregate traffic sensors to confirm reconciler removal.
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
        options={CONF_ENABLE_SSID_ENTITIES: True},
    )
    entry.add_to_hass(hass)
    retired_entries = [
        registry.async_get_or_create(
            "sensor",
            DOMAIN,
            f"{entry.entry_id}_ssid_{uuid}_{metric}_sensor",
            config_entry=entry,
        )
        for uuid in ("ssid-uuid-1", "ssid-uuid-2")
        for metric in ("tx_bytes", "rx_bytes")
    ]

    with (
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.async_get_runtime_init_payload",
            new=AsyncMock(return_value=payload),
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.build_runtime_snapshot",
            return_value=_snapshot_with_hosts(_box_host()),
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    for retired in retired_entries:
        assert registry.async_get(retired.entity_id) is None

    system_entry = next(
        e
        for e in registry.entities.values()
        if e.unique_id == f"{entry.entry_id}_system_status_binary_sensor"
    )
    clients_entry = next(
        e
        for e in registry.entities.values()
        if e.unique_id == f"{entry.entry_id}_ssid_ssid-uuid-1_clients_sensor"
    )
    guest_clients_entry = next(
        e
        for e in registry.entities.values()
        if e.unique_id == f"{entry.entry_id}_ssid_ssid-uuid-2_clients_sensor"
    )

    def _band_entry(uuid: str, band: str, direction: str) -> er.RegistryEntry:
        return next(
            e
            for e in registry.entities.values()
            if e.unique_id == f"{entry.entry_id}_ssid_{uuid}_{band}_{direction}_sensor"
        )

    tx_2g = _band_entry("ssid-uuid-1", "2g", "tx_bytes")
    rx_2g = _band_entry("ssid-uuid-1", "2g", "rx_bytes")
    tx_5g = _band_entry("ssid-uuid-1", "5g", "tx_bytes")
    rx_5g = _band_entry("ssid-uuid-1", "5g", "rx_bytes")
    tx_6g = _band_entry("ssid-uuid-1", "6g", "tx_bytes")
    rx_6g = _band_entry("ssid-uuid-1", "6g", "rx_bytes")
    guest_tx_2g = _band_entry("ssid-uuid-2", "2g", "tx_bytes")
    guest_rx_2g = _band_entry("ssid-uuid-2", "2g", "rx_bytes")
    guest_tx_5g = _band_entry("ssid-uuid-2", "5g", "tx_bytes")
    guest_rx_6g = _band_entry("ssid-uuid-2", "6g", "rx_bytes")

    # Clients stay disabled by default; traffic bands are enabled only where live.
    for disabled_default in (
        clients_entry,
        guest_clients_entry,
        tx_5g,
        rx_5g,
        guest_tx_5g,
        guest_rx_6g,
    ):
        assert disabled_default.disabled_by == RegistryEntryDisabler.INTEGRATION
        assert disabled_default.entity_category is None
        assert disabled_default.device_id == system_entry.device_id

    for enabled_default in (
        tx_2g,
        rx_2g,
        tx_6g,
        rx_6g,
        guest_tx_2g,
        guest_rx_2g,
    ):
        assert enabled_default.disabled_by is None
        assert enabled_default.entity_category is None
        assert enabled_default.device_id == system_entry.device_id

    tx_2g_state = hass.states.get(tx_2g.entity_id)
    rx_2g_state = hass.states.get(rx_2g.entity_id)
    tx_6g_state = hass.states.get(tx_6g.entity_id)
    rx_6g_state = hass.states.get(rx_6g.entity_id)
    assert tx_2g_state is not None
    assert tx_2g_state.name == "Firewalla TestNet transmitted 2.4 GHz"
    assert tx_2g_state.state == "1500"
    assert tx_2g_state.attributes["device_class"] == "data_size"
    assert tx_2g_state.attributes["unit_of_measurement"] == UnitOfInformation.BYTES
    assert tx_2g_state.attributes["state_class"] == "total_increasing"

    assert rx_2g_state is not None
    assert rx_2g_state.name == "Firewalla TestNet received 2.4 GHz"
    assert rx_2g_state.state == "1200"

    assert tx_6g_state is not None
    assert tx_6g_state.name == "Firewalla TestNet transmitted 6 GHz"
    assert tx_6g_state.state == "5000"

    assert rx_6g_state is not None
    assert rx_6g_state.name == "Firewalla TestNet received 6 GHz"
    assert rx_6g_state.state == "7000"

    # Enable TestNet clients and unused 5g sensors and reload to verify values.
    for ssid_entry in (clients_entry, tx_5g, rx_5g):
        registry.async_update_entity(ssid_entry.entity_id, disabled_by=None)

    with (
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.async_get_runtime_init_payload",
            new=AsyncMock(return_value=payload),
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.build_runtime_snapshot",
            return_value=_snapshot_with_hosts(_box_host()),
        ),
    ):
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()

    clients_state = hass.states.get(clients_entry.entity_id)
    tx_5g_state = hass.states.get(tx_5g.entity_id)
    rx_5g_state = hass.states.get(rx_5g.entity_id)
    assert clients_state is not None
    assert clients_state.name == "Firewalla TestNet clients"
    assert clients_state.state == "2"
    assert clients_state.attributes["state_class"] == "measurement"

    assert tx_5g_state is not None
    assert tx_5g_state.name == "Firewalla TestNet transmitted 5 GHz"
    assert tx_5g_state.state == STATE_UNKNOWN
    assert rx_5g_state is not None
    assert rx_5g_state.name == "Firewalla TestNet received 5 GHz"
    assert rx_5g_state.state == STATE_UNKNOWN

    # Single-band counter drop only affects that band's sensor.
    updated_payload = {
        **payload,
        "assets": {
            **payload["assets"],  # type: ignore[dict-item]
            "02:00:00:00:01:01": {
                "aps": {
                    "ath0": {
                        "ssid": "TestNet",
                        "band": "2g",
                        "txBytes": 50,
                        "rxBytes": 25,
                    },
                    "ath2": {
                        "ssid": "TestNet",
                        "band": "6g",
                        "txBytes": 5000,
                        "rxBytes": 7000,
                    },
                }
            },
        },
    }
    with (
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.async_get_runtime_init_payload",
            new=AsyncMock(return_value=updated_payload),
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.build_runtime_snapshot",
            return_value=_snapshot_with_hosts(_box_host()),
        ),
    ):
        await entry.runtime_data.coordinator.async_refresh()
        await hass.async_block_till_done()

    assert hass.states.get(tx_2g.entity_id).state == "350"
    assert hass.states.get(rx_2g.entity_id).state == "425"
    assert hass.states.get(tx_6g.entity_id).state == "5000"
    assert hass.states.get(rx_6g.entity_id).state == "7000"

    # D12 reconcile: keep ssid-uuid-1 per-band entities, drop uuid-2 and retired IDs.
    reseeded_old_tx = registry.async_get_or_create(
        "sensor",
        DOMAIN,
        f"{entry.entry_id}_ssid_ssid-uuid-1_tx_bytes_sensor",
        config_entry=entry,
    )
    await entry.runtime_data.integration_manager.async_reconcile_ssid_entities(
        ("ssid-uuid-1",)
    )
    assert registry.async_get(reseeded_old_tx.entity_id) is None
    assert registry.async_get(clients_entry.entity_id) is not None
    assert registry.async_get(tx_2g.entity_id) is not None
    assert registry.async_get(rx_6g.entity_id) is not None
    assert registry.async_get("binary_sensor.firewalla_ssid_testnet_status") is not None
    assert registry.async_get("switch.firewalla_ssid_testnet") is not None
    assert registry.async_get(guest_clients_entry.entity_id) is None
    assert registry.async_get(guest_tx_2g.entity_id) is None
    assert registry.async_get("binary_sensor.firewalla_ssid_testguest_status") is None
    assert registry.async_get("switch.firewalla_ssid_testguest") is None

    # Reconciling empty tuple removes all SSID entities.
    await entry.runtime_data.integration_manager.async_reconcile_ssid_entities(())
    assert registry.async_get(clients_entry.entity_id) is None
    assert registry.async_get(tx_2g.entity_id) is None
    assert registry.async_get(rx_6g.entity_id) is None


async def test_ap_sensors_skip_switches_and_reconcile_stale_switch_entities(
    hass: HomeAssistant,
) -> None:
    """Test AP + switches only create AP sensors for APs and clean switch sensors."""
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
        options={},
    )
    entry.add_to_hass(hass)

    # Pre-populate registry with stale 2.6.0 switch AP-only sensors and status.
    registry = er.async_get(hass)
    stale_switch_sensor = registry.async_get_or_create(
        "sensor",
        DOMAIN,
        f"{entry.entry_id}_ap_02:00:00:00:02:01_cpu_usage_sensor",
        config_entry=entry,
    )
    stale_switch_clients = registry.async_get_or_create(
        "sensor",
        DOMAIN,
        f"{entry.entry_id}_ap_02:00:00:00:02:01_clients_sensor",
        config_entry=entry,
    )
    kept_switch_status = registry.async_get_or_create(
        "binary_sensor",
        DOMAIN,
        f"{entry.entry_id}_ap_02:00:00:00:02:01_system_status_binary_sensor",
        config_entry=entry,
    )

    payload: dict[str, object] = {
        "policyRules": [],
        "networkConfig": {
            "apc": {
                "assets": {
                    "02:00:00:00:01:01": {
                        "model": "fwap-F",
                        "sysConfig": {"name": "Lab AP"},
                    },
                    "02:00:00:00:02:01": {
                        "model": "fwsw-B",
                        "sysConfig": {"name": "Core Switch"},
                    },
                    "02:00:00:00:03:01": {
                        "model": "fwsw-B",
                        "sysConfig": {"name": "Desk Switch"},
                    },
                    "02:00:00:00:04:01": {
                        "sysConfig": {"name": "Modelless Live"},
                    },
                    "02:00:00:00:05:01": {
                        "sysConfig": {"name": "Modelless Offline"},
                    },
                }
            }
        },
        "assets": {
            "02:00:00:00:01:01": {
                "cpu": 12.5,
                "wifis": {"wifi0": {"band": "5g", "temp": 41}},
            },
            # Even if a switch has a live entry, D2 still excludes it.
            "02:00:00:00:03:01": {
                "cpu": 9.0,
                "wifis": {"wifi0": {"band": "5g", "temp": 35}},
            },
            "02:00:00:00:04:01": {
                "cpu": 21.0,
            },
        },
    }

    with (
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.async_get_runtime_init_payload",
            new=AsyncMock(return_value=payload),
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.build_runtime_snapshot",
            return_value=_snapshot_with_hosts(_box_host()),
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    # Stale switch AP-only sensors were removed during setup reconcile; status stayed.
    assert registry.async_get(stale_switch_sensor.entity_id) is None
    assert registry.async_get(stale_switch_clients.entity_id) is None
    assert registry.async_get(kept_switch_status.entity_id) is not None

    # AP (fwap-F) and model-less-with-live got AP sensors.
    ap_sensor_uids = {
        e.unique_id
        for e in er.async_entries_for_config_entry(registry, entry.entry_id)
        if e.domain == "sensor" and "_ap_" in e.unique_id
    }
    assert f"{entry.entry_id}_ap_02:00:00:00:01:01_clients_sensor" in ap_sensor_uids
    assert f"{entry.entry_id}_ap_02:00:00:00:01:01_cpu_usage_sensor" in ap_sensor_uids
    assert f"{entry.entry_id}_ap_02:00:00:00:04:01_clients_sensor" in ap_sensor_uids
    assert f"{entry.entry_id}_ap_02:00:00:00:04:01_cpu_usage_sensor" in ap_sensor_uids

    # Switches (fwsw-B) and model-less-without-live got NO AP sensors.
    for non_ap_id in (
        "02:00:00:00:02:01",
        "02:00:00:00:03:01",
        "02:00:00:00:05:01",
    ):
        assert not any(
            uid.startswith(f"{entry.entry_id}_ap_{non_ap_id}_")
            for uid in ap_sensor_uids
        )


async def test_ap_uplink_mac_sensor_entity_id_match_nomatch_and_reconcile(
    hass: HomeAssistant,
) -> None:
    """Test D2 AP Uplink MAC sensor: entity ID suffix, values, switches, reconcile."""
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
    entry.add_to_hass(hass)

    payload: dict[str, object] = {
        "policyRules": [],
        "networkConfig": {
            "apc": {
                "assets": {
                    "02:00:00:00:01:01": {
                        "model": "fwap-D",
                        "sysConfig": {"name": "Lab AP"},
                    },
                    "02:00:00:00:01:02": {
                        "model": "fwap-C",
                        "sysConfig": {"name": "Office AP"},
                    },
                    "02:00:00:00:02:01": {
                        "model": "fwsw-B",
                        "sysConfig": {"name": "Core Switch"},
                    },
                }
            }
        },
        "assets": {
            "02:00:00:00:01:01": {
                "activeUplink": "eth1.48",
                "lldp": {
                    "entries": [
                        {"port": "eth1", "chassis_id": "02:00:00:00:00:01"},
                    ]
                },
            },
            "02:00:00:00:01:02": {
                "activeUplink": "eth1.48",
                "lldp": {
                    "entries": [{"port": "eth0", "chassis_id": "02:00:00:00:00:02"}]
                },
            },
        },
    }

    with (
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.async_get_runtime_init_payload",
            new=AsyncMock(return_value=payload),
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient.build_runtime_snapshot",
            return_value=_snapshot_with_hosts(_box_host()),
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    registry = er.async_get(hass)
    lab_uplink = _state_for_unique_suffix(
        hass, "sensor", "_ap_02:00:00:00:01:01_uplink_mac_sensor"
    )
    assert lab_uplink.entity_id.endswith("_uplink_mac")
    assert lab_uplink.name == "Lab AP Uplink MAC"
    assert lab_uplink.state == "02:00:00:00:00:01"
    lab_entry = registry.async_get(lab_uplink.entity_id)
    assert lab_entry is not None
    assert lab_entry.disabled_by is None
    assert lab_entry.entity_category == EntityCategory.DIAGNOSTIC

    office_uplink = _state_for_unique_suffix(
        hass, "sensor", "_ap_02:00:00:00:01:02_uplink_mac_sensor"
    )
    assert office_uplink.entity_id.endswith("_uplink_mac")
    assert office_uplink.state == STATE_UNKNOWN

    # Switches must not get an Uplink MAC sensor.
    assert (
        registry.async_get_entity_id(
            "sensor",
            DOMAIN,
            f"{entry.entry_id}_ap_02:00:00:00:02:01_uplink_mac_sensor",
        )
        is None
    )

    # Reconcile keeps Lab AP's uplink MAC sensor and drops removed APs.
    await entry.runtime_data.integration_manager.async_reconcile_ap_entities(
        ("02:00:00:00:01:01",)
    )
    assert registry.async_get(lab_uplink.entity_id) is not None
    assert registry.async_get(office_uplink.entity_id) is None


async def test_gold_health_sensors_and_no_fan_when_negative(
    hass: HomeAssistant,
) -> None:
    """Test D4 Gold health sensors, diagnostic disks, absent fan, and reconcilers."""
    refresh_timestamp = datetime(2026, 4, 2, 12, 0, 12, tzinfo=UTC)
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
    )
    entry.add_to_hass(hass)

    payload: dict[str, object] = {
        "policyRules": [],
        "hosts": [{"mac": "02:00:00:00:00:01", "name": "Firewalla"}],
        "osUptime": 22690936,
        "fanSpeed": "-1",
        "sysMetrics": {
            "cpuUsage1": [
                {"user": 20, "sys": 15, "iowait": 5},
                {"user": 22, "sys": 18, "iowait": 4},
            ],
            "memUsage": 0.76388,
            "totalMem": 3861.65625,
            "diskInfo": [
                {"mount": "/", "capacity": 0.29},
                {"mount": "/boot", "capacity": 0.18},
                {"mount": "/boot/efi", "capacity": 0.01},
                {"mount": "/var/lib/docker", "capacity": 0.03},
                {"mount": "/log", "capacity": 0.8},
                {"mount": "/data", "capacity": 0.06},
                {"mount": "/home", "capacity": 0.62},
            ],
        },
    }

    with (
        patch(
            "custom_components.firewalla_local.coordinator.dt_util.utcnow",
            return_value=refresh_timestamp,
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient."
            "async_get_runtime_init_payload",
            new=AsyncMock(return_value=payload),
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    registry = er.async_get(hass)

    cpu_state = _state_for_unique_suffix(hass, "sensor", "_system_cpu_usage_sensor")
    assert cpu_state.name == "Firewalla CPU usage"
    assert float(cpu_state.state) == pytest.approx(42.0)
    assert cpu_state.attributes["unit_of_measurement"] == PERCENTAGE
    assert cpu_state.attributes["state_class"] == "measurement"
    assert registry.async_get(cpu_state.entity_id).entity_category is None  # type: ignore[union-attr]

    mem_state = _state_for_unique_suffix(hass, "sensor", "_system_memory_usage_sensor")
    assert mem_state.name == "Firewalla Memory usage"
    assert float(mem_state.state) == pytest.approx(76.4)
    assert mem_state.attributes["unit_of_measurement"] == PERCENTAGE
    assert mem_state.attributes["state_class"] == "measurement"
    assert registry.async_get(mem_state.entity_id).entity_category is None  # type: ignore[union-attr]

    uptime_state = _state_for_unique_suffix(hass, "sensor", "_system_uptime_sensor")
    assert uptime_state.name == "Firewalla Uptime"
    expected_boot = datetime.fromtimestamp(
        round((refresh_timestamp.timestamp() - 22690936) / 60) * 60, tz=UTC
    )
    assert uptime_state.state == expected_boot.isoformat()
    assert uptime_state.attributes["device_class"] == "timestamp"
    assert registry.async_get(uptime_state.entity_id).entity_category is None  # type: ignore[union-attr]

    expected_mounts = {
        "root": ("/", "29"),
        "boot": ("/boot", "18"),
        "boot_efi": ("/boot/efi", "1"),
        "var_lib_docker": ("/var/lib/docker", "3"),
        "log": ("/log", "80"),
        "data": ("/data", "6"),
    }
    disk_entity_ids: list[str] = []
    for slug, (mount, expected_pct) in expected_mounts.items():
        disk_state = _state_for_unique_suffix(
            hass, "sensor", f"_system_disk_usage_{slug}_sensor"
        )
        assert disk_state.name == f"Firewalla Disk usage {mount}"
        assert disk_state.state == expected_pct
        assert disk_state.attributes["unit_of_measurement"] == PERCENTAGE
        assert disk_state.attributes["state_class"] == "measurement"
        disk_entry = registry.async_get(disk_state.entity_id)
        assert disk_entry is not None
        assert disk_entry.entity_category == EntityCategory.DIAGNOSTIC
        disk_entity_ids.append(disk_state.entity_id)

    # /home is excluded from primary mounts, matching System Status.
    assert (
        registry.async_get_entity_id(
            "sensor", DOMAIN, f"{entry.entry_id}_system_disk_usage_home_sensor"
        )
        is None
    )

    # fanSpeed "-1" creates no fan sensor.
    assert (
        registry.async_get_entity_id(
            "sensor", DOMAIN, f"{entry.entry_id}_system_fan_speed_sensor"
        )
        is None
    )

    # Existing System Status attributes remain intact.
    system_state = _state_for_unique_suffix(
        hass, "binary_sensor", "_system_status_binary_sensor"
    )
    assert system_state.attributes[ATTR_SYSTEM_CPU_USAGE_1M] == 42.0
    assert system_state.attributes[ATTR_SYSTEM_MEMORY_USAGE_PERCENT] == 76.4
    assert system_state.attributes[ATTR_SYSTEM_UPTIME_SECONDS] == 22690936

    # Reconcilers must keep all Gold health sensors.
    im = entry.runtime_data.integration_manager
    await im.async_reconcile_ap_entities(())
    await im.async_reconcile_speed_test_sensor_entities(())
    await im.async_reconcile_ssid_entities(())
    await im.async_reconcile_network_entities(())
    for entity_id in [
        cpu_state.entity_id,
        mem_state.entity_id,
        uptime_state.entity_id,
        *disk_entity_ids,
    ]:
        assert registry.async_get(entity_id) is not None


async def test_gold_fan_speed_sensor_setup_and_defensive_parsing(
    hass: HomeAssistant,
) -> None:
    """Test D4 Fan speed sensor: created when >= 0, skipped on bool/garbage."""
    # Entry 1: fanSpeed is boolean True -> must NOT be treated as 1 rpm.
    entry_bad = MockConfigEntry(
        domain=DOMAIN,
        unique_id="license-bad-fan",
        title="Firewalla Bad Fan",
        data={
            CONF_LICENSE: "license-bad-fan",
            CONF_HOST: "192.0.2.10",
            CONF_GID: "gid-bad",
            CONF_EID: "eid-bad",
            CONF_AID: "aid-bad",
            CONF_SYMMETRIC_KEY: "symmetric-key",
        },
    )
    entry_bad.add_to_hass(hass)
    with patch(
        "custom_components.firewalla_local.api.client.FirewallaApiClient."
        "async_get_runtime_init_payload",
        new=AsyncMock(
            return_value={
                "policyRules": [],
                "hosts": [{"mac": "02:00:00:00:00:01", "name": "Firewalla"}],
                "fanSpeed": True,
            }
        ),
    ):
        assert await hass.config_entries.async_setup(entry_bad.entry_id)
        await hass.async_block_till_done()

    registry = er.async_get(hass)
    assert (
        registry.async_get_entity_id(
            "sensor", DOMAIN, f"{entry_bad.entry_id}_system_fan_speed_sensor"
        )
        is None
    )
    await hass.config_entries.async_unload(entry_bad.entry_id)
    await hass.config_entries.async_remove(entry_bad.entry_id)

    # Entry 2: fanSpeed "2400" at setup -> sensor created, updates defensively.
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="license-fan",
        title="Firewalla Fan",
        data={
            CONF_LICENSE: "license-fan",
            CONF_HOST: "192.0.2.11",
            CONF_GID: "gid-fan",
            CONF_EID: "eid-fan",
            CONF_AID: "aid-fan",
            CONF_SYMMETRIC_KEY: "symmetric-key",
        },
    )
    entry.add_to_hass(hass)

    def _fan_payload(fan_value: object) -> dict[str, object]:
        return {
            "policyRules": [],
            "hosts": [{"mac": "02:00:00:00:00:01", "name": "Firewalla"}],
            "fanSpeed": fan_value,
        }

    with patch(
        "custom_components.firewalla_local.api.client.FirewallaApiClient."
        "async_get_runtime_init_payload",
        new=AsyncMock(
            side_effect=[
                _fan_payload("2400"),
                _fan_payload("-1"),
                _fan_payload(True),
                _fan_payload("0"),
            ]
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        fan_state = _state_for_unique_suffix(hass, "sensor", "_system_fan_speed_sensor")
        assert fan_state.name == "Firewalla Fan speed"
        assert fan_state.state == "2400"
        assert fan_state.attributes["unit_of_measurement"] == REVOLUTIONS_PER_MINUTE
        assert fan_state.attributes["state_class"] == "measurement"

        await entry.runtime_data.coordinator.async_refresh()
        await hass.async_block_till_done()
        assert hass.states.get(fan_state.entity_id).state == STATE_UNKNOWN  # type: ignore[union-attr]

        await entry.runtime_data.coordinator.async_refresh()
        await hass.async_block_till_done()
        assert hass.states.get(fan_state.entity_id).state == STATE_UNKNOWN  # type: ignore[union-attr]

        await entry.runtime_data.coordinator.async_refresh()
        await hass.async_block_till_done()
        assert hass.states.get(fan_state.entity_id).state == "0"  # type: ignore[union-attr]


async def test_gold_port_entities_defensive_parsing_and_reconcile(
    hass: HomeAssistant,
) -> None:
    """Test D5 Gold port binary/sensor entities, sorted order, and reconcilers."""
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
    )
    entry.add_to_hass(hass)

    # Deliberately insert eth2 before eth0 to verify port sorting.
    payload: dict[str, object] = {
        "policyRules": [],
        "hosts": [{"mac": "02:00:00:00:00:01", "name": "Firewalla"}],
        "nicStates": {
            "eth2": {
                "carrier": True,
                "speed": True,
                "duplex": "",
                "linkDown": True,
                "rxError": "bad",
                "txError": False,
                "crcError": -1,
            },
            "eth0": {
                "carrier": "1",
                "speed": "2500",
                "duplex": "full",
                "address": "02:00:00:00:00:10",
                "linkDown": 2,
                "rxError": 1,
                "txError": 3,
                "crcError": 4,
            },
            "eth1": {
                "carrier": "0",
                "speed": "-1",
                "duplex": "unknown",
                "linkDown": 0,
                "rxError": 0,
                "txError": 0,
                "crcError": 0,
            },
        },
    }

    with patch(
        "custom_components.firewalla_local.api.client.FirewallaApiClient."
        "async_get_runtime_init_payload",
        new=AsyncMock(return_value=payload),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    assert list(entry.runtime_data.integration_manager.get_system_ports()) == [
        "eth0",
        "eth1",
        "eth2",
    ]

    registry = er.async_get(hass)

    # eth0: carrier "1", speed 2500, link_drops 2, errors 8
    eth0_link = _state_for_unique_suffix(
        hass, "binary_sensor", "_port_eth0_binary_sensor"
    )
    assert eth0_link.name == "Firewalla Port eth0"
    assert eth0_link.state == STATE_ON
    assert eth0_link.attributes["device_class"] == "connectivity"
    assert eth0_link.attributes[ATTR_SYSTEM_PORT_DUPLEX] == "full"
    assert registry.async_get(eth0_link.entity_id).entity_category is None  # type: ignore[union-attr]

    eth0_speed = _state_for_unique_suffix(hass, "sensor", "_port_eth0_speed_sensor")
    assert eth0_speed.name == "Firewalla Port eth0 speed"
    assert eth0_speed.state == "2500"
    assert eth0_speed.attributes["device_class"] == "data_rate"
    assert (
        eth0_speed.attributes["unit_of_measurement"]
        == UnitOfDataRate.MEGABITS_PER_SECOND
    )
    assert eth0_speed.attributes["state_class"] == "measurement"
    assert registry.async_get(eth0_speed.entity_id).entity_category is None  # type: ignore[union-attr]

    eth0_drops = _state_for_unique_suffix(
        hass, "sensor", "_port_eth0_link_drops_sensor"
    )
    assert eth0_drops.name == "Firewalla Port eth0 link drops"
    assert eth0_drops.state == "2"
    assert eth0_drops.attributes["state_class"] == "total_increasing"
    assert (
        registry.async_get(eth0_drops.entity_id).entity_category  # type: ignore[union-attr]
        == EntityCategory.DIAGNOSTIC
    )

    eth0_errors = _state_for_unique_suffix(hass, "sensor", "_port_eth0_errors_sensor")
    assert eth0_errors.name == "Firewalla Port eth0 errors"
    assert eth0_errors.state == "8"
    assert eth0_errors.attributes["state_class"] == "total_increasing"
    assert (
        registry.async_get(eth0_errors.entity_id).entity_category  # type: ignore[union-attr]
        == EntityCategory.DIAGNOSTIC
    )

    # eth1: carrier "0", speed "-1" -> unknown, 0 drops / 0 errors
    eth1_link = _state_for_unique_suffix(
        hass, "binary_sensor", "_port_eth1_binary_sensor"
    )
    assert eth1_link.state == STATE_OFF
    assert eth1_link.attributes[ATTR_SYSTEM_PORT_DUPLEX] == "unknown"
    eth1_speed = _state_for_unique_suffix(hass, "sensor", "_port_eth1_speed_sensor")
    assert eth1_speed.state == STATE_UNKNOWN
    eth1_drops = _state_for_unique_suffix(
        hass, "sensor", "_port_eth1_link_drops_sensor"
    )
    assert eth1_drops.state == "0"
    eth1_errors = _state_for_unique_suffix(hass, "sensor", "_port_eth1_errors_sensor")
    assert eth1_errors.state == "0"

    # eth2: booleans/garbage do NOT parse as True/1
    eth2_link = _state_for_unique_suffix(
        hass, "binary_sensor", "_port_eth2_binary_sensor"
    )
    assert eth2_link.state == STATE_OFF
    assert eth2_link.attributes[ATTR_SYSTEM_PORT_DUPLEX] is None
    eth2_speed = _state_for_unique_suffix(hass, "sensor", "_port_eth2_speed_sensor")
    assert eth2_speed.state == STATE_UNKNOWN
    eth2_drops = _state_for_unique_suffix(
        hass, "sensor", "_port_eth2_link_drops_sensor"
    )
    assert eth2_drops.state == STATE_UNKNOWN
    eth2_errors = _state_for_unique_suffix(hass, "sensor", "_port_eth2_errors_sensor")
    assert eth2_errors.state == STATE_UNKNOWN

    # System Status ports attribute remains intact.
    system_state = _state_for_unique_suffix(
        hass, "binary_sensor", "_system_status_binary_sensor"
    )
    assert system_state.attributes[ATTR_SYSTEM_PORTS]["eth0"] == {
        "link": "up",
        "speed_mbps": 2500,
        "mac": "02:00:00:00:00:10",
    }

    # Reconcilers keep all Gold port entities.
    im = entry.runtime_data.integration_manager
    await im.async_reconcile_ap_entities(())
    await im.async_reconcile_speed_test_sensor_entities(())
    await im.async_reconcile_ssid_entities(())
    await im.async_reconcile_network_entities(())
    for entity_id in (
        eth0_link.entity_id,
        eth0_speed.entity_id,
        eth0_drops.entity_id,
        eth0_errors.entity_id,
    ):
        assert registry.async_get(entity_id) is not None

    # Refresh with eth2 removed -> eth2 entities become unavailable.
    with patch(
        "custom_components.firewalla_local.api.client.FirewallaApiClient."
        "async_get_runtime_init_payload",
        new=AsyncMock(
            return_value={
                "policyRules": [],
                "hosts": [{"mac": "02:00:00:00:00:01", "name": "Firewalla"}],
                "nicStates": {"eth0": payload["nicStates"]["eth0"]},  # type: ignore[index]
            }
        ),
    ):
        await entry.runtime_data.coordinator.async_refresh()
        await hass.async_block_till_done()

    assert hass.states.get(eth2_link.entity_id).state == STATE_UNAVAILABLE  # type: ignore[union-attr]
    assert hass.states.get(eth2_speed.entity_id).state == STATE_UNAVAILABLE  # type: ignore[union-attr]


async def test_ap_ports_and_extras_entities_switches_and_reconcile(
    hass: HomeAssistant,
) -> None:
    """Test D6 AP Ethernet ports, D7 AP extras, switch exclusion, and reconcile."""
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
    )
    entry.add_to_hass(hass)

    payload: dict[str, object] = {
        "policyRules": [],
        "hosts": [{"mac": "02:00:00:00:00:01", "name": "Firewalla"}],
        "networkConfig": {
            "apc": {
                "assets": {
                    "02:00:00:00:01:01": {
                        "model": "fwap-D",
                        "sysConfig": {"name": "Lab AP"},
                    },
                    "02:00:00:00:01:02": {
                        "model": "fwap-C",
                        "sysConfig": {"name": "Office AP"},
                    },
                    "02:00:00:00:02:01": {
                        "model": "fwsw-B",
                        "sysConfig": {"name": "Core Switch"},
                    },
                }
            }
        },
        "assets": {
            "02:00:00:00:01:01": {
                "eths": {
                    "eth1": {
                        "connected": True,
                        "linkSpeed": 2500,
                        "txBytes": 2048,
                        "rxBytes": 4096,
                        "linkState": "forwarding",
                    },
                    "eth0": {
                        "connected": False,
                        "txBytes": 100,
                        "rxBytes": 200,
                        "linkState": "disabled",
                    },
                },
                "ecmConnCount": 37,
                "loadAvg": "2.22 2.19 2.10",
                "freeOverlayfs": 0.8057,
            },
            "02:00:00:00:01:02": {
                "eths": {
                    "eth0": {
                        "connected": True,
                        "linkSpeed": 1000,
                        "txBytes": 50,
                        "rxBytes": 60,
                        "linkState": "forwarding",
                    }
                },
                "ecmConnCount": True,
                "loadAvg": "bad",
                "freeOverlayfs": -0.5,
            },
            # Switches must never receive AP port or AP extra entities.
            "02:00:00:00:02:01": {
                "eths": {"eth0": {"connected": True, "linkSpeed": 1000}},
                "ecmConnCount": 5,
                "loadAvg": "1.0 1.0 1.0",
                "freeOverlayfs": 0.5,
            },
        },
    }

    with patch(
        "custom_components.firewalla_local.api.client.FirewallaApiClient."
        "async_get_runtime_init_payload",
        new=AsyncMock(return_value=payload),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    registry = er.async_get(hass)

    # Lab AP port eth0 (disconnected, no linkSpeed -> unknown)
    eth0_link = _state_for_unique_suffix(
        hass, "binary_sensor", "_ap_02:00:00:00:01:01_port_eth0_binary_sensor"
    )
    assert eth0_link.name == "Lab AP Port eth0"
    assert eth0_link.state == STATE_OFF
    assert eth0_link.attributes["device_class"] == "connectivity"
    assert eth0_link.attributes[ATTR_AP_PORT_LINK_STATE] == "disabled"
    assert registry.async_get(eth0_link.entity_id).entity_category is None  # type: ignore[union-attr]

    eth0_speed = _state_for_unique_suffix(
        hass, "sensor", "_ap_02:00:00:00:01:01_port_eth0_speed_sensor"
    )
    assert eth0_speed.name == "Lab AP Port eth0 speed"
    assert eth0_speed.state == STATE_UNKNOWN

    # Lab AP port eth1 (connected, 2500 Mbit/s, tx/rx bytes)
    eth1_link = _state_for_unique_suffix(
        hass, "binary_sensor", "_ap_02:00:00:00:01:01_port_eth1_binary_sensor"
    )
    assert eth1_link.state == STATE_ON
    assert eth1_link.attributes[ATTR_AP_PORT_LINK_STATE] == "forwarding"

    eth1_speed = _state_for_unique_suffix(
        hass, "sensor", "_ap_02:00:00:00:01:01_port_eth1_speed_sensor"
    )
    assert eth1_speed.name == "Lab AP Port eth1 speed"
    assert eth1_speed.state == "2500"
    assert eth1_speed.attributes["device_class"] == "data_rate"
    assert (
        eth1_speed.attributes["unit_of_measurement"]
        == UnitOfDataRate.MEGABITS_PER_SECOND
    )
    assert eth1_speed.attributes["state_class"] == "measurement"

    eth1_tx = _state_for_unique_suffix(
        hass, "sensor", "_ap_02:00:00:00:01:01_port_eth1_tx_bytes_sensor"
    )
    assert eth1_tx.name == "Lab AP Port eth1 transmitted"
    assert eth1_tx.state == "2048"
    assert eth1_tx.attributes["device_class"] == "data_size"
    assert eth1_tx.attributes["unit_of_measurement"] == UnitOfInformation.BYTES
    assert eth1_tx.attributes["state_class"] == "total_increasing"

    eth1_rx = _state_for_unique_suffix(
        hass, "sensor", "_ap_02:00:00:00:01:01_port_eth1_rx_bytes_sensor"
    )
    assert eth1_rx.name == "Lab AP Port eth1 received"
    assert eth1_rx.state == "4096"
    assert eth1_rx.attributes["device_class"] == "data_size"
    assert eth1_rx.attributes["unit_of_measurement"] == UnitOfInformation.BYTES
    assert eth1_rx.attributes["state_class"] == "total_increasing"

    # Lab AP extras
    ecm = _state_for_unique_suffix(
        hass, "sensor", "_ap_02:00:00:00:01:01_active_connections_sensor"
    )
    assert ecm.name == "Lab AP Active connections"
    assert ecm.state == "37"
    assert ecm.attributes["state_class"] == "measurement"
    assert registry.async_get(ecm.entity_id).entity_category is None  # type: ignore[union-attr]

    load = _state_for_unique_suffix(
        hass, "sensor", "_ap_02:00:00:00:01:01_load_average_sensor"
    )
    assert load.name == "Lab AP Load average"
    assert float(load.state) == pytest.approx(2.22)
    assert load.attributes["state_class"] == "measurement"
    assert load.attributes[ATTR_AP_LOAD_5M] == 2.19
    assert load.attributes[ATTR_AP_LOAD_15M] == 2.10
    assert registry.async_get(load.entity_id).entity_category is None  # type: ignore[union-attr]

    storage = _state_for_unique_suffix(
        hass, "sensor", "_ap_02:00:00:00:01:01_free_storage_sensor"
    )
    assert storage.name == "Lab AP Free storage"
    assert float(storage.state) == pytest.approx(80.6)
    assert storage.attributes["unit_of_measurement"] == PERCENTAGE
    assert storage.attributes["state_class"] == "measurement"
    assert (
        registry.async_get(storage.entity_id).entity_category  # type: ignore[union-attr]
        == EntityCategory.DIAGNOSTIC
    )

    # Office AP garbage extras -> STATE_UNKNOWN
    office_ecm = _state_for_unique_suffix(
        hass, "sensor", "_ap_02:00:00:00:01:02_active_connections_sensor"
    )
    office_load = _state_for_unique_suffix(
        hass, "sensor", "_ap_02:00:00:00:01:02_load_average_sensor"
    )
    office_storage = _state_for_unique_suffix(
        hass, "sensor", "_ap_02:00:00:00:01:02_free_storage_sensor"
    )
    assert office_ecm.state == STATE_UNKNOWN
    assert office_load.state == STATE_UNKNOWN
    assert office_load.attributes[ATTR_AP_LOAD_5M] is None
    assert office_load.attributes[ATTR_AP_LOAD_15M] is None
    assert office_storage.state == STATE_UNKNOWN

    # Switch must have NO AP port or extra entities.
    assert not any(
        e.unique_id.startswith(f"{entry.entry_id}_ap_02:00:00:00:02:01_")
        and not e.unique_id.endswith("_system_status_binary_sensor")
        for e in er.async_entries_for_config_entry(registry, entry.entry_id)
    )

    # Reconcile keeps Lab AP's new entities and drops Office AP's.
    await entry.runtime_data.integration_manager.async_reconcile_ap_entities(
        ("02:00:00:00:01:01", "02:00:00:00:02:01")
    )
    for kept_id in (
        eth0_link.entity_id,
        eth0_speed.entity_id,
        eth1_link.entity_id,
        eth1_speed.entity_id,
        eth1_tx.entity_id,
        eth1_rx.entity_id,
        ecm.entity_id,
        load.entity_id,
        storage.entity_id,
    ):
        assert registry.async_get(kept_id) is not None
    assert registry.async_get(office_ecm.entity_id) is None
    assert registry.async_get(office_load.entity_id) is None
    assert registry.async_get(office_storage.entity_id) is None


async def test_wan_monthly_usage_and_data_plan_sensors(hass: HomeAssistant) -> None:
    """Test D1 monthly WAN usage and D2 data plan sensors, edge cases, and reconcile."""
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
    )
    entry.add_to_hass(hass)

    def _wan_payload(
        *,
        usage: dict[str, object],
        data_plan: object,
    ) -> dict[str, object]:
        return {
            "policyRules": [],
            "hosts": [{"mac": "02:00:00:00:00:01", "name": "Firewalla"}],
            "networkConfig": {
                "interface": {
                    "phy": {
                        "eth0": {
                            "meta": {
                                "name": "ISP Primary",
                                "type": "wan",
                                "uuid": "wan-uuid-1",
                            }
                        },
                        "eth1": {
                            "meta": {
                                "name": "ISP Backup",
                                "type": "wan",
                                "uuid": "wan-uuid-2",
                            }
                        },
                        "eth2": {
                            "meta": {
                                "name": "ISP Disabled",
                                "type": "wan",
                                "uuid": "wan-uuid-3",
                            }
                        },
                        "eth3": {
                            "meta": {
                                "name": "ISP Zero",
                                "type": "wan",
                                "uuid": "wan-uuid-4",
                            }
                        },
                    }
                }
            },
            "networkProfiles": {
                "wan-uuid-1": {"intf": "eth0"},
                "wan-uuid-2": {"intf": "eth1"},
                "wan-uuid-3": {"intf": "eth2"},
                "wan-uuid-4": {"intf": "eth3"},
            },
            "monthlyDataUsageOnWans": usage,
            "dataUsagePlan": data_plan,
        }

    initial_payload = _wan_payload(
        usage={
            "wan-uuid-1": {
                "totalDownload": 750_000_000_000,
                "totalUpload": 250_000_000_000,
            },
            "wan-uuid-2": {
                "totalDownload": 1_500_000_000_000,
                "totalUpload": 750_000_000_000,
            },
            "wan-uuid-3": {
                "totalDownload": "4096",
                "totalUpload": True,
            },
        },
        data_plan={
            "total": 999_999_999,
            "date": 15,
            "wanConfs": {
                "wan-uuid-1": {
                    "enable": True,
                    "total": 1_000_000_000_000,
                    "date": 1,
                },
                "wan-uuid-2": {
                    "enable": True,
                    "total": 2_000_000_000_000,
                    "date": "12",
                },
                "wan-uuid-3": {
                    "enable": False,
                    "total": 500_000_000_000,
                    "date": 5,
                },
                "wan-uuid-4": {
                    "enable": True,
                    "total": 0,
                    "date": 1,
                },
            },
        },
    )

    # Refresh 1: wan-uuid-1 exceeds 100% cap, wan-uuid-2 loses usage & plan disabled,
    # wan-uuid-3 loses usage entry completely, garbage reset_day / bool-as-int.
    refreshed_payload = _wan_payload(
        usage={
            "wan-uuid-1": {
                "totalDownload": 900_000_000_000,
                "totalUpload": 334_567_890_123,
            },
            "wan-uuid-3": {
                "totalDownload": True,
                "totalUpload": "not-a-number",
            },
        },
        data_plan={
            "wanConfs": {
                "wan-uuid-1": {
                    "enable": True,
                    "total": 1_000_000_000_000,
                    "date": True,
                },
                "wan-uuid-2": {
                    "enable": False,
                    "total": 2_000_000_000_000,
                    "date": 12,
                },
            }
        },
    )

    with patch(
        "custom_components.firewalla_local.api.client.FirewallaApiClient."
        "async_get_runtime_init_payload",
        new=AsyncMock(side_effect=[initial_payload, refreshed_payload]),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        registry = er.async_get(hass)

        # D1 usage sensors for wan-uuid-1
        dl_1 = _state_for_unique_suffix(
            hass, "sensor", "_wan_wan-uuid-1_usage_download_sensor"
        )
        assert dl_1.name == "Firewalla ISP Primary downloaded this month"
        assert dl_1.state == "750000000000"
        assert dl_1.attributes["device_class"] == "data_size"
        assert dl_1.attributes["unit_of_measurement"] == UnitOfInformation.BYTES
        assert dl_1.attributes["state_class"] == "total_increasing"
        assert registry.async_get(dl_1.entity_id).entity_category is None  # type: ignore[union-attr]

        ul_1 = _state_for_unique_suffix(
            hass, "sensor", "_wan_wan-uuid-1_usage_upload_sensor"
        )
        assert ul_1.name == "Firewalla ISP Primary uploaded this month"
        assert ul_1.state == "250000000000"
        assert ul_1.attributes["device_class"] == "data_size"
        assert ul_1.attributes["unit_of_measurement"] == UnitOfInformation.BYTES
        assert ul_1.attributes["state_class"] == "total_increasing"

        tot_1 = _state_for_unique_suffix(
            hass, "sensor", "_wan_wan-uuid-1_usage_total_sensor"
        )
        assert tot_1.name == "Firewalla ISP Primary data used this month"
        assert tot_1.state == "1000000000000"
        assert tot_1.attributes["device_class"] == "data_size"
        assert tot_1.attributes["unit_of_measurement"] == UnitOfInformation.BYTES
        assert tot_1.attributes["state_class"] == "total_increasing"

        # D1 partial/bool-as-int handling on wan-uuid-3: string "4096" works,
        # bool True -> None.
        dl_3 = _state_for_unique_suffix(
            hass, "sensor", "_wan_wan-uuid-3_usage_download_sensor"
        )
        ul_3 = _state_for_unique_suffix(
            hass, "sensor", "_wan_wan-uuid-3_usage_upload_sensor"
        )
        tot_3 = _state_for_unique_suffix(
            hass, "sensor", "_wan_wan-uuid-3_usage_total_sensor"
        )
        assert dl_3.state == "4096"
        assert ul_3.state == STATE_UNKNOWN
        assert tot_3.state == "4096"

        # D2 data plan sensors for enabled plans with positive total
        plan_1 = _state_for_unique_suffix(
            hass, "sensor", "_wan_wan-uuid-1_data_plan_sensor"
        )
        assert plan_1.name == "Firewalla ISP Primary data plan"
        assert plan_1.state == "1000000000000"
        assert plan_1.attributes["device_class"] == "data_size"
        assert plan_1.attributes["unit_of_measurement"] == UnitOfInformation.BYTES
        assert plan_1.attributes[ATTR_WAN_DATA_PLAN_RESET_DAY] == 1
        assert (
            registry.async_get(plan_1.entity_id).entity_category  # type: ignore[union-attr]
            == EntityCategory.DIAGNOSTIC
        )

        used_1 = _state_for_unique_suffix(
            hass, "sensor", "_wan_wan-uuid-1_data_plan_used_sensor"
        )
        assert used_1.name == "Firewalla ISP Primary data plan used"
        assert float(used_1.state) == pytest.approx(100.0)
        assert used_1.attributes["unit_of_measurement"] == PERCENTAGE
        assert used_1.attributes["state_class"] == "measurement"
        assert registry.async_get(used_1.entity_id).entity_category is None  # type: ignore[union-attr]

        plan_2 = _state_for_unique_suffix(
            hass, "sensor", "_wan_wan-uuid-2_data_plan_sensor"
        )
        used_2 = _state_for_unique_suffix(
            hass, "sensor", "_wan_wan-uuid-2_data_plan_used_sensor"
        )
        assert plan_2.state == "2000000000000"
        assert plan_2.attributes[ATTR_WAN_DATA_PLAN_RESET_DAY] == 12
        # 2.25 TB / 2.0 TB = 112.5% (> 100%)
        assert float(used_2.state) == pytest.approx(112.5)

        # Disabled / zero-total plans create no entities
        for skipped_uuid in ("wan-uuid-3", "wan-uuid-4"):
            assert (
                registry.async_get_entity_id(
                    "sensor",
                    DOMAIN,
                    f"{entry.entry_id}_wan_{skipped_uuid}_data_plan_sensor",
                )
                is None
            )
            assert (
                registry.async_get_entity_id(
                    "sensor",
                    DOMAIN,
                    f"{entry.entry_id}_wan_{skipped_uuid}_data_plan_used_sensor",
                )
                is None
            )

        # Refresh: >100% rounding, missing usage -> unknown, disabled plan -> unknown.
        await entry.runtime_data.coordinator.async_refresh()
        await hass.async_block_till_done()

        assert hass.states.get(used_1.entity_id).state == "123.5"  # type: ignore[union-attr]
        assert (
            hass.states.get(plan_1.entity_id).attributes[ATTR_WAN_DATA_PLAN_RESET_DAY]  # type: ignore[union-attr]
            is None
        )
        assert hass.states.get(plan_2.entity_id).state == STATE_UNKNOWN  # type: ignore[union-attr]
        assert hass.states.get(used_2.entity_id).state == STATE_UNKNOWN  # type: ignore[union-attr]
        assert hass.states.get(dl_3.entity_id).state == STATE_UNKNOWN  # type: ignore[union-attr]
        assert hass.states.get(tot_3.entity_id).state == STATE_UNKNOWN  # type: ignore[union-attr]

        dl_2 = _state_for_unique_suffix(
            hass, "sensor", "_wan_wan-uuid-2_usage_download_sensor"
        )
        assert dl_2.state == STATE_UNKNOWN

        # Reconcilers must keep every new WAN usage and data-plan sensor
        im = entry.runtime_data.integration_manager
        await im.async_reconcile_ap_entities(())
        await im.async_reconcile_speed_test_sensor_entities(())
        await im.async_reconcile_ssid_entities(())
        await im.async_reconcile_network_entities(())

        for kept_id in (
            dl_1.entity_id,
            ul_1.entity_id,
            tot_1.entity_id,
            dl_2.entity_id,
            dl_3.entity_id,
            plan_1.entity_id,
            used_1.entity_id,
            plan_2.entity_id,
            used_2.entity_id,
        ):
            assert registry.async_get(kept_id) is not None


async def test_wan_data_plan_top_level_ignored_and_garbage_shapes(
    hass: HomeAssistant,
) -> None:
    """Test D2 ignores top-level dataUsagePlan fields and garbage wanConfs."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="license-plan-garbage",
        title="Firewalla (192.0.2.2)",
        data={
            CONF_LICENSE: "license-plan-garbage",
            CONF_HOST: "192.0.2.2",
            CONF_GID: "gid-garbage",
            CONF_EID: "eid-garbage",
            CONF_AID: "aid-garbage",
            CONF_SYMMETRIC_KEY: "symmetric-key",
        },
    )
    entry.add_to_hass(hass)

    payload: dict[str, object] = {
        "policyRules": [],
        "hosts": [{"mac": "02:00:00:00:00:01", "name": "Firewalla"}],
        "dataUsagePlan": {
            "enable": True,
            "total": 1_000_000_000_000,
            "date": 1,
            "wanConfs": {
                "wan-bool-total": {"enable": True, "total": True, "date": 1},
                "wan-neg-total": {"enable": True, "total": -100, "date": 1},
                "wan-bad-conf": "not-a-dict",
            },
        },
    }

    with patch(
        "custom_components.firewalla_local.api.client.FirewallaApiClient."
        "async_get_runtime_init_payload",
        new=AsyncMock(return_value=payload),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    registry = er.async_get(hass)
    assert not any(
        "_data_plan" in e.unique_id
        for e in er.async_entries_for_config_entry(registry, entry.entry_id)
    )


async def test_new_hosts_sensors_counts_ordering_cap_and_reconcile(
    hass: HomeAssistant,
) -> None:
    """Test D4 new-hosts sensors: windows, ms/str/bool, ordering, cap, reconcile."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="license-new-hosts",
        title="Firewalla (192.0.2.3)",
        data={
            CONF_LICENSE: "license-new-hosts",
            CONF_HOST: "192.0.2.3",
            CONF_GID: "gid-new-hosts",
            CONF_EID: "eid-new-hosts",
            CONF_AID: "aid-new-hosts",
            CONF_SYMMETRIC_KEY: "symmetric-key",
        },
    )
    entry.add_to_hass(hass)

    reference_at = 1_700_000_000
    hosts: list[dict[str, object]] = [
        # Router host sets activity_basis().reference_at, no firstFound
        {
            "mac": "02:00:00:00:00:01",
            "name": "Firewalla",
            "lastActive": reference_at,
        },
        # Ahead of reference_at (no lower bound -> counts and sorts first)
        {
            "mac": "02:00:00:00:01:01",
            "name": "Future Host",
            "firstFound": reference_at + 120,
        },
        # Millisecond firstFound within 24 h
        {
            "mac": "02:00:00:00:01:02",
            "name": "Millis Host",
            "firstFound": (reference_at - 1_000) * 1000,
        },
        # Numeric string firstFound within 24 h
        {
            "mac": "02:00:00:00:01:03",
            "name": "String Host",
            "firstFound": str(reference_at - 2_000),
        },
        # Unnamed host -> falls back to MAC in hosts attribute
        {
            "mac": "02:00:00:00:01:04",
            "firstFound": reference_at - 3_000,
        },
    ]

    # Add 19 more hosts inside 24 h so 24h total = 23 (> 20 cap)
    for idx in range(19):
        hosts.append(
            {
                "mac": f"02:00:00:00:02:{idx:02x}",
                "name": f"Recent {idx:02d}",
                "firstFound": reference_at - 4_000 - idx,
            }
        )

    # Exact 24 h boundary -> counts in 24 h AND 7 days (24h total = 24)
    hosts.append(
        {
            "mac": "02:00:00:00:03:01",
            "name": "Exact 24h Boundary",
            "firstFound": reference_at - 86_400,
        }
    )
    # Just past 24 h -> 7 days only
    hosts.append(
        {
            "mac": "02:00:00:00:03:02",
            "name": "Week Host",
            "firstFound": reference_at - 86_401,
        }
    )
    # Exact 7 d boundary -> 7 days only
    hosts.append(
        {
            "mac": "02:00:00:00:03:03",
            "name": "Exact 7d Boundary",
            "firstFound": reference_at - 604_800,
        }
    )
    # Past 7 d -> neither
    hosts.append(
        {
            "mac": "02:00:00:00:03:04",
            "name": "Old Host",
            "firstFound": reference_at - 604_801,
        }
    )
    # Garbage / sentinel shapes -> ignored
    hosts.extend(
        [
            {"mac": "02:00:00:00:04:01", "name": "Bool True", "firstFound": True},
            {"mac": "02:00:00:00:04:02", "name": "Bool False", "firstFound": False},
            {"mac": "02:00:00:00:04:03", "name": "Bad String", "firstFound": "nope"},
            {"mac": "02:00:00:00:04:04", "name": "Zero", "firstFound": 0},
            {"mac": "02:00:00:00:04:05", "name": "Negative", "firstFound": -5},
        ]
    )

    payload: dict[str, object] = {
        "policyRules": [],
        "hosts": hosts,
    }

    with patch(
        "custom_components.firewalla_local.api.client.FirewallaApiClient."
        "async_get_runtime_init_payload",
        new=AsyncMock(return_value=payload),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        registry = er.async_get(hass)

        s_24h = _state_for_unique_suffix(hass, "sensor", "_new_hosts_24h_sensor")
        assert s_24h.name == "Firewalla New hosts (24 h)"
        assert s_24h.state == "24"
        assert s_24h.attributes.get("unit_of_measurement") is None
        assert s_24h.attributes.get("device_class") is None
        assert s_24h.attributes["state_class"] == "measurement"
        assert registry.async_get(s_24h.entity_id).entity_category is None  # type: ignore[union-attr]
        hosts_24h = s_24h.attributes[ATTR_NEW_HOSTS]
        assert len(hosts_24h) == 20
        assert hosts_24h[:5] == [
            "Future Host",
            "Millis Host",
            "String Host",
            "02:00:00:00:01:04",
            "Recent 00",
        ]
        assert hosts_24h[-1] == "Recent 15"

        s_7d = _state_for_unique_suffix(hass, "sensor", "_new_hosts_7d_sensor")
        assert s_7d.name == "Firewalla New hosts (7 days)"
        assert s_7d.state == "26"
        assert s_7d.attributes.get("unit_of_measurement") is None
        assert s_7d.attributes.get("device_class") is None
        assert s_7d.attributes["state_class"] == "measurement"
        assert registry.async_get(s_7d.entity_id).entity_category is None  # type: ignore[union-attr]
        hosts_7d = s_7d.attributes[ATTR_NEW_HOSTS]
        assert len(hosts_7d) == 20
        assert hosts_7d == hosts_24h

        # Reconcilers must keep both new-host sensors
        im = entry.runtime_data.integration_manager
        await im.async_reconcile_ap_entities(())
        await im.async_reconcile_speed_test_sensor_entities(())
        await im.async_reconcile_ssid_entities(())
        await im.async_reconcile_network_entities(())
        assert registry.async_get(s_24h.entity_id) is not None
        assert registry.async_get(s_7d.entity_id) is not None


async def test_new_hosts_sensors_unknown_without_reference_activity(
    hass: HomeAssistant,
) -> None:
    """Test D4 reports unknown when activity_basis().reference_at is None."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="license-new-hosts-no-ref",
        title="Firewalla (192.0.2.4)",
        data={
            CONF_LICENSE: "license-new-hosts-no-ref",
            CONF_HOST: "192.0.2.4",
            CONF_GID: "gid-no-ref",
            CONF_EID: "eid-no-ref",
            CONF_AID: "aid-no-ref",
            CONF_SYMMETRIC_KEY: "symmetric-key",
        },
    )
    entry.add_to_hass(hass)

    # No host carries lastActive -> reference_at is None even though firstFound is set.
    no_ref_payload: dict[str, object] = {
        "policyRules": [],
        "hosts": [
            {
                "mac": "02:00:00:00:00:01",
                "name": "Firewalla",
                "firstFound": 1_700_000_000,
            }
        ],
    }
    # Refresh adds lastActive on router, with no hosts having firstFound -> 0 and [].
    with_ref_empty_payload: dict[str, object] = {
        "policyRules": [],
        "hosts": [
            {
                "mac": "02:00:00:00:00:01",
                "name": "Firewalla",
                "lastActive": 1_700_000_000,
            }
        ],
    }

    with patch(
        "custom_components.firewalla_local.api.client.FirewallaApiClient."
        "async_get_runtime_init_payload",
        new=AsyncMock(side_effect=[no_ref_payload, with_ref_empty_payload]),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        s_24h = _state_for_unique_suffix(hass, "sensor", "_new_hosts_24h_sensor")
        s_7d = _state_for_unique_suffix(hass, "sensor", "_new_hosts_7d_sensor")
        assert s_24h.state == STATE_UNKNOWN
        assert s_24h.attributes[ATTR_NEW_HOSTS] is None
        assert s_7d.state == STATE_UNKNOWN
        assert s_7d.attributes[ATTR_NEW_HOSTS] is None

        await entry.runtime_data.coordinator.async_refresh()
        await hass.async_block_till_done()

        s_24h = hass.states.get(s_24h.entity_id)  # type: ignore[assignment]
        s_7d = hass.states.get(s_7d.entity_id)  # type: ignore[assignment]
        assert s_24h.state == "0"
        assert s_24h.attributes[ATTR_NEW_HOSTS] == []
        assert s_7d.state == "0"
        assert s_7d.attributes[ATTR_NEW_HOSTS] == []


async def test_security_sensors_values_caps_and_reconcilers(
    hass: HomeAssistant,
) -> None:
    """Test D3 security sensors: weak passwords, blocks (today), UPnP, reconcilers."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="license-security",
        title="Firewalla (192.0.2.5)",
        data={
            CONF_LICENSE: "license-security",
            CONF_HOST: "192.0.2.5",
            CONF_GID: "gid-security",
            CONF_EID: "eid-security",
            CONF_AID: "aid-security",
            CONF_SYMMETRIC_KEY: "symmetric-key",
        },
    )
    entry.add_to_hass(hass)

    hosts: list[dict[str, object]] = [
        {"mac": "02:00:00:00:00:01", "name": "Firewalla", "ip": "192.0.2.1"},
        {"mac": "02:00:00:00:01:01", "name": "NAS Box", "ip": "192.0.2.10"},
        {"mac": "02:00:00:00:01:02", "name": "Printer", "ip": "192.0.2.11"},
    ]
    for idx in range(20):
        hosts.append(
            {
                "mac": f"02:00:00:00:02:{idx:02x}",
                "name": f"Device {idx:02d}",
                "ip": f"192.0.2.{20 + idx}",
            }
        )

    weak_results: list[dict[str, object]] = [
        # Resolved via IP
        {"host": "192.0.2.10", "result": [{"port": 22}], "ts": 1_700_001_000},
        # Resolved via MAC (case-insensitive)
        {"host": "02:00:00:00:01:02", "result": [{"port": 80}], "ts": 1_700_001_001},
        # Unmatched raw host identifier
        {"host": "198.51.100.99", "result": [{"port": 23}], "ts": 1_700_001_002},
        # Empty result -> scanned but not weak
        {"host": "192.0.2.1", "result": [], "ts": 1_700_001_003},
    ]
    # Add 19 more weak hosts so total weak = 22 (> 20 cap) and scanned = 23
    for idx in range(19):
        weak_results.append(
            {
                "host": f"192.0.2.{20 + idx}",
                "result": [{"port": 21}],
                "ts": 1_700_001_010 + idx,
            }
        )

    upnp_entries: list[dict[str, object]] = [
        # Disabled entry -> ignored
        {
            "protocol": "tcp",
            "enabled": False,
            "description": "Disabled rule",
            "public": {"port": 9999},
            "private": {"host": "192.0.2.99", "port": 9999},
        }
    ]
    # Add 22 enabled UPnP entries (> 20 cap)
    for idx in range(22):
        upnp_entries.append(
            {
                "protocol": "udp" if idx % 2 else "tcp",
                "enabled": True,
                "description": f"Service {idx:02d}",
                "public": {"port": 50000 + idx},
                "private": {"host": f"192.0.2.{50 + idx}", "port": 8000 + idx},
            }
        )

    payload: dict[str, object] = {
        "policyRules": [],
        "hosts": hosts,
        "weakPasswordScanResult": {
            "lastCompletedScanTs": 1_700_002_000,
            "tasks": {
                "task-old": {
                    "state": "complete",
                    "ts": 1_700_000_000,
                    "ets": 1_700_000_100,
                    "results": [{"host": "192.0.2.1", "result": [{"port": 22}]}],
                },
                "task-newest": {
                    "state": "complete",
                    "ts": 1_700_001_000,
                    "ets": 1_700_002_000,
                    "results": weak_results,
                },
                "task-running": {
                    "state": "running",
                    "ts": 1_700_003_000,
                    "ets": 1_700_003_500,
                    "results": [],
                },
            },
        },
        "recentBlockStatsAggr": [
            {
                "ts": 1_700_000_000,
                "du": 86400,
                "blockStats": [{"key": "old", "destCnt": 999, "deviceCnt": 99}],
            },
            {
                "ts": 1_700_086_400,
                "du": 86400,
                "blockStats": [
                    {"key": "ad", "destCnt": "12", "deviceCnt": 4},
                    {"key": "intel", "destCnt": 5, "deviceCnt": "7"},
                    {"key": "bad_bool", "destCnt": True, "deviceCnt": True},
                ],
            },
        ],
        "dailyInboundBlockStats": [
            {
                "ts": 1_700_000_000,
                "countryCnt": 1,
                "records": [{"country": "ZZ", "cnt": 999}],
            },
            {
                "ts": 1_700_086_400,
                "countryCnt": "6",
                "records": [
                    {"country": "US", "cnt": 10},
                    {"country": "DE", "cnt": "25"},
                    {"country": "FR", "cnt": 5},
                    {"country": "JP", "cnt": 30},
                    {"country": "GB", "cnt": 15},
                    {"country": "CA", "cnt": 2},
                    {"country": "XX", "cnt": True},
                ],
            },
        ],
        "scan": {"upnp": upnp_entries},
    }

    with patch(
        "custom_components.firewalla_local.api.client.FirewallaApiClient."
        "async_get_runtime_init_payload",
        new=AsyncMock(return_value=payload),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        registry = er.async_get(hass)

        # D3a: Weak passwords
        s_weak = _state_for_unique_suffix(hass, "sensor", "_weak_passwords_sensor")
        assert s_weak.name == "Firewalla Weak passwords"
        assert s_weak.state == "22"
        assert s_weak.attributes.get("unit_of_measurement") is None
        assert s_weak.attributes.get("device_class") is None
        assert s_weak.attributes["state_class"] == "measurement"
        assert registry.async_get(s_weak.entity_id).entity_category is None  # type: ignore[union-attr]
        assert s_weak.attributes[ATTR_WEAK_PASSWORDS_HOSTS_SCANNED] == 23
        weak_hosts = s_weak.attributes[ATTR_WEAK_PASSWORDS_WEAK_HOSTS]
        assert len(weak_hosts) == 20
        assert weak_hosts[:4] == ["NAS Box", "Printer", "198.51.100.99", "Device 00"]

        # D3b: Last weak-password scan
        s_scan = _state_for_unique_suffix(
            hass, "sensor", "_last_weak_password_scan_sensor"
        )
        assert s_scan.name == "Firewalla Last weak-password scan"
        assert s_scan.state == datetime.fromtimestamp(1_700_002_000, tz=UTC).isoformat()
        assert s_scan.attributes["device_class"] == "timestamp"
        assert s_scan.attributes.get("state_class") is None
        assert (
            registry.async_get(s_scan.entity_id).entity_category  # type: ignore[union-attr]
            == EntityCategory.DIAGNOSTIC
        )

        # D3c: Blocked destinations today
        s_dest = _state_for_unique_suffix(
            hass, "sensor", "_blocked_destinations_today_sensor"
        )
        assert s_dest.name == "Firewalla Blocked destinations today"
        assert s_dest.state == "17"
        assert s_dest.attributes.get("unit_of_measurement") is None
        assert s_dest.attributes.get("device_class") is None
        assert s_dest.attributes["state_class"] == "measurement"
        assert registry.async_get(s_dest.entity_id).entity_category is None  # type: ignore[union-attr]
        assert s_dest.attributes[ATTR_BLOCKED_DESTINATIONS_HOST_COUNT] == 7
        assert s_dest.attributes[ATTR_BLOCKED_DESTINATIONS_BY_CATEGORY] == {
            "ad": {"destinations": 12, "host_count": 4},
            "intel": {"destinations": 5, "host_count": 7},
            "bad_bool": {"destinations": 0, "host_count": None},
        }
        assert (
            s_dest.attributes[ATTR_BLOCKED_WINDOW_START]
            == datetime.fromtimestamp(1_700_086_400, tz=UTC).isoformat()
        )

        # D3d: Blocked inbound today
        s_inbound = _state_for_unique_suffix(
            hass, "sensor", "_blocked_inbound_today_sensor"
        )
        assert s_inbound.name == "Firewalla Blocked inbound today"
        assert s_inbound.state == "87"
        assert s_inbound.attributes.get("unit_of_measurement") is None
        assert s_inbound.attributes.get("device_class") is None
        assert s_inbound.attributes["state_class"] == "measurement"
        assert registry.async_get(s_inbound.entity_id).entity_category is None  # type: ignore[union-attr]
        assert s_inbound.attributes[ATTR_BLOCKED_INBOUND_REGION_COUNT] == 6
        assert s_inbound.attributes[ATTR_BLOCKED_INBOUND_TOP_REGIONS] == [
            {"region": "JP", "count": 30},
            {"region": "DE", "count": 25},
            {"region": "GB", "count": 15},
            {"region": "US", "count": 10},
            {"region": "FR", "count": 5},
        ]
        assert (
            s_inbound.attributes[ATTR_BLOCKED_WINDOW_START]
            == datetime.fromtimestamp(1_700_086_400, tz=UTC).isoformat()
        )

        # D3e: UPnP mappings
        s_upnp = _state_for_unique_suffix(hass, "sensor", "_upnp_mappings_sensor")
        assert s_upnp.name == "Firewalla UPnP mappings"
        assert s_upnp.state == "22"
        assert s_upnp.attributes.get("unit_of_measurement") is None
        assert s_upnp.attributes.get("device_class") is None
        assert s_upnp.attributes["state_class"] == "measurement"
        assert registry.async_get(s_upnp.entity_id).entity_category is None  # type: ignore[union-attr]
        mappings = s_upnp.attributes[ATTR_UPNP_MAPPINGS]
        assert len(mappings) == 20
        assert mappings[0] == {
            "protocol": "tcp",
            "public_port": 50000,
            "private_ip": "192.0.2.50",
            "private_port": 8000,
            "description": "Service 00",
        }

        # Reconcilers must keep all 5 D3 security sensors
        im = entry.runtime_data.integration_manager
        await im.async_reconcile_ap_entities(())
        await im.async_reconcile_speed_test_sensor_entities(())
        await im.async_reconcile_ssid_entities(())
        await im.async_reconcile_network_entities(())
        for entity_state in (s_weak, s_scan, s_dest, s_inbound, s_upnp):
            assert registry.async_get(entity_state.entity_id) is not None


async def test_security_sensors_missing_and_garbage_shapes(
    hass: HomeAssistant,
) -> None:
    """Test D3 security sensors handle missing/garbage shapes and empty updates."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="license-security-garbage",
        title="Firewalla (192.0.2.6)",
        data={
            CONF_LICENSE: "license-security-garbage",
            CONF_HOST: "192.0.2.6",
            CONF_GID: "gid-sec-garbage",
            CONF_EID: "eid-sec-garbage",
            CONF_AID: "aid-sec-garbage",
            CONF_SYMMETRIC_KEY: "symmetric-key",
        },
    )
    entry.add_to_hass(hass)

    garbage_payload: dict[str, object] = {
        "policyRules": [],
        "hosts": [{"mac": "02:00:00:00:00:01", "name": "Firewalla"}],
        "weakPasswordScanResult": {
            "lastCompletedScanTs": True,
            "tasks": {
                "task-1": {"state": "running", "ets": 1_700_000_000, "results": []},
                "task-2": {"state": "complete", "ets": 1_700_000_100, "results": "bad"},
            },
        },
        "recentBlockStatsAggr": [
            {"ts": True, "blockStats": []},
            {"ts": 1_700_000_000, "blockStats": "bad"},
        ],
        "dailyInboundBlockStats": [{"ts": 1_700_000_000, "records": "bad"}],
        "scan": {"upnp": "not-a-list"},
    }

    empty_valid_payload: dict[str, object] = {
        "policyRules": [],
        "hosts": [{"mac": "02:00:00:00:00:01", "name": "Firewalla"}],
        "weakPasswordScanResult": {
            "lastCompletedScanTs": 1_700_005_000_000,
            "tasks": {
                "task-ok": {"state": "complete", "results": []},
            },
        },
        "recentBlockStatsAggr": [{"ts": 1_700_086_400_000, "blockStats": []}],
        "dailyInboundBlockStats": [
            {"ts": 1_700_086_400_000, "countryCnt": 0, "records": []}
        ],
        "scan": {"upnp": []},
    }

    with patch(
        "custom_components.firewalla_local.api.client.FirewallaApiClient."
        "async_get_runtime_init_payload",
        new=AsyncMock(side_effect=[garbage_payload, empty_valid_payload]),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        s_weak = _state_for_unique_suffix(hass, "sensor", "_weak_passwords_sensor")
        s_scan = _state_for_unique_suffix(
            hass, "sensor", "_last_weak_password_scan_sensor"
        )
        s_dest = _state_for_unique_suffix(
            hass, "sensor", "_blocked_destinations_today_sensor"
        )
        s_inbound = _state_for_unique_suffix(
            hass, "sensor", "_blocked_inbound_today_sensor"
        )
        s_upnp = _state_for_unique_suffix(hass, "sensor", "_upnp_mappings_sensor")

        for state_obj in (s_weak, s_scan, s_dest, s_inbound, s_upnp):
            assert state_obj.state == STATE_UNKNOWN

        assert s_weak.attributes[ATTR_WEAK_PASSWORDS_HOSTS_SCANNED] is None
        assert s_weak.attributes[ATTR_WEAK_PASSWORDS_WEAK_HOSTS] is None
        assert s_dest.attributes[ATTR_BLOCKED_DESTINATIONS_HOST_COUNT] is None
        assert s_dest.attributes[ATTR_BLOCKED_DESTINATIONS_BY_CATEGORY] is None
        assert s_dest.attributes[ATTR_BLOCKED_WINDOW_START] is None
        assert s_inbound.attributes[ATTR_BLOCKED_INBOUND_REGION_COUNT] is None
        assert s_inbound.attributes[ATTR_BLOCKED_INBOUND_TOP_REGIONS] is None
        assert s_inbound.attributes[ATTR_BLOCKED_WINDOW_START] is None
        assert s_upnp.attributes[ATTR_UPNP_MAPPINGS] is None

        await entry.runtime_data.coordinator.async_refresh()
        await hass.async_block_till_done()

        s_weak = hass.states.get(s_weak.entity_id)  # type: ignore[assignment]
        s_scan = hass.states.get(s_scan.entity_id)  # type: ignore[assignment]
        s_dest = hass.states.get(s_dest.entity_id)  # type: ignore[assignment]
        s_inbound = hass.states.get(s_inbound.entity_id)  # type: ignore[assignment]
        s_upnp = hass.states.get(s_upnp.entity_id)  # type: ignore[assignment]

        assert s_weak.state == "0"
        assert s_weak.attributes[ATTR_WEAK_PASSWORDS_HOSTS_SCANNED] == 0
        assert s_weak.attributes[ATTR_WEAK_PASSWORDS_WEAK_HOSTS] == []
        assert s_scan.state == datetime.fromtimestamp(1_700_005_000, tz=UTC).isoformat()
        assert s_dest.state == "0"
        assert s_dest.attributes[ATTR_BLOCKED_DESTINATIONS_HOST_COUNT] == 0
        assert s_dest.attributes[ATTR_BLOCKED_DESTINATIONS_BY_CATEGORY] == {}
        assert (
            s_dest.attributes[ATTR_BLOCKED_WINDOW_START]
            == datetime.fromtimestamp(1_700_086_400, tz=UTC).isoformat()
        )
        assert s_inbound.state == "0"
        assert s_inbound.attributes[ATTR_BLOCKED_INBOUND_REGION_COUNT] == 0
        assert s_inbound.attributes[ATTR_BLOCKED_INBOUND_TOP_REGIONS] == []
        assert s_upnp.state == "0"
        assert s_upnp.attributes[ATTR_UPNP_MAPPINGS] == []


async def test_ap_diagnostic_timestamp_sensors_and_reconcile(
    hass: HomeAssistant,
) -> None:
    """Test D6: AP diagnostic timestamps (sec/ms, garbage, AP-only, reconcile)."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="license-ap-timestamps",
        title="Firewalla (192.0.2.7)",
        data={
            CONF_LICENSE: "license-ap-timestamps",
            CONF_HOST: "192.0.2.7",
            CONF_GID: "gid-ap-ts",
            CONF_EID: "eid-ap-ts",
            CONF_AID: "aid-ap-ts",
            CONF_SYMMETRIC_KEY: "symmetric-key",
        },
    )
    entry.add_to_hass(hass)

    payload: dict[str, object] = {
        "policyRules": [],
        "hosts": [{"mac": "02:00:00:00:00:01", "name": "Firewalla"}],
        "networkConfig": {
            "apc": {
                "assets": {
                    "02:00:00:00:01:01": {
                        "model": "fwap-D",
                        "sysConfig": {"name": "Lab AP"},
                    },
                    "02:00:00:00:01:02": {
                        "model": "fwap-C",
                        "sysConfig": {"name": "Office AP"},
                    },
                    "02:00:00:00:02:01": {
                        "model": "fwsw-B",
                        "sysConfig": {"name": "Desk Switch"},
                    },
                }
            }
        },
        "assets": {
            "02:00:00:00:01:01": {
                "imageLastUpdateTs": 1_700_000_000,
                "lastConfigApplyTs": 1_700_010_000_000,
            },
            "02:00:00:00:01:02": {
                "imageLastUpdateTs": True,
                "lastConfigApplyTs": "bad",
            },
            "02:00:00:00:02:01": {
                "imageLastUpdateTs": 1_700_000_000,
                "lastConfigApplyTs": 1_700_010_000,
            },
        },
    }

    with patch(
        "custom_components.firewalla_local.api.client.FirewallaApiClient."
        "async_get_runtime_init_payload",
        new=AsyncMock(return_value=payload),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        registry = er.async_get(hass)

        s_fw_1 = _state_for_unique_suffix(
            hass, "sensor", "_ap_02:00:00:00:01:01_last_firmware_update_sensor"
        )
        assert s_fw_1.name == "Lab AP Last firmware update"
        assert s_fw_1.state == datetime.fromtimestamp(1_700_000_000, tz=UTC).isoformat()
        assert s_fw_1.attributes["device_class"] == "timestamp"
        assert s_fw_1.attributes.get("state_class") is None
        assert (
            registry.async_get(s_fw_1.entity_id).entity_category  # type: ignore[union-attr]
            == EntityCategory.DIAGNOSTIC
        )

        s_cfg_1 = _state_for_unique_suffix(
            hass, "sensor", "_ap_02:00:00:00:01:01_last_config_applied_sensor"
        )
        assert s_cfg_1.name == "Lab AP Last config applied"
        assert (
            s_cfg_1.state == datetime.fromtimestamp(1_700_010_000, tz=UTC).isoformat()
        )
        assert s_cfg_1.attributes["device_class"] == "timestamp"
        assert (
            registry.async_get(s_cfg_1.entity_id).entity_category  # type: ignore[union-attr]
            == EntityCategory.DIAGNOSTIC
        )

        # Garbage values -> unknown
        s_fw_2 = _state_for_unique_suffix(
            hass, "sensor", "_ap_02:00:00:00:01:02_last_firmware_update_sensor"
        )
        s_cfg_2 = _state_for_unique_suffix(
            hass, "sensor", "_ap_02:00:00:00:01:02_last_config_applied_sensor"
        )
        assert s_fw_2.state == STATE_UNKNOWN
        assert s_cfg_2.state == STATE_UNKNOWN

        # Switches must not receive AP timestamp sensors
        assert not any(
            "_ap_02:00:00:00:02:01_last_" in e.unique_id
            for e in er.async_entries_for_config_entry(registry, entry.entry_id)
        )

        # Reconciler keeps AP timestamp sensors for APs and removes for removed APs
        im = entry.runtime_data.integration_manager
        await im.async_reconcile_ap_entities(
            ("02:00:00:00:01:01", "02:00:00:00:01:02", "02:00:00:00:02:01")
        )
        assert registry.async_get(s_fw_1.entity_id) is not None
        assert registry.async_get(s_cfg_1.entity_id) is not None
        await im.async_reconcile_ap_entities(("02:00:00:00:01:01",))
        assert registry.async_get(s_fw_1.entity_id) is not None
        assert registry.async_get(s_fw_2.entity_id) is None


async def test_gold_uptime_holds_minute_jitter_and_updates_on_real_reboot(
    hass: HomeAssistant,
) -> None:
    """Test D4: Gold Uptime holds within +/-60s jitter and updates on real reboot."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="license-uptime",
        title="Firewalla Uptime",
        data={
            CONF_LICENSE: "license-uptime",
            CONF_HOST: "192.0.2.20",
            CONF_GID: "gid-up",
            CONF_EID: "eid-up",
            CONF_AID: "aid-up",
            CONF_SYMMETRIC_KEY: "symmetric-key",
        },
    )
    entry.add_to_hass(hass)

    # Exact minute boundary: 1_700_000_040 (28333334 * 60)
    base_boot = 1_700_000_040
    # Poll 1: boot_epoch = base_boot + 29 -> rounds to base_boot
    # Poll 2: boot_epoch = base_boot + 31 -> +60s (held at base_boot)
    # Poll 3: boot_epoch = base_boot - 31 -> -60s (held at base_boot)
    # Poll 4: boot_epoch = base_boot + 360 -> real reboot (> 60s), updates!
    current_time = [datetime.fromtimestamp(base_boot + 1000 + 29, tz=UTC)]
    payloads = [
        {
            "policyRules": [],
            "hosts": [{"mac": "02:00:00:00:00:01", "name": "Firewalla"}],
            "osUptime": 1000,
        },
        {
            "policyRules": [],
            "hosts": [{"mac": "02:00:00:00:00:01", "name": "Firewalla"}],
            "osUptime": 1060,
        },
        {
            "policyRules": [],
            "hosts": [{"mac": "02:00:00:00:00:01", "name": "Firewalla"}],
            "osUptime": 1120,
        },
        {
            "policyRules": [],
            "hosts": [{"mac": "02:00:00:00:00:01", "name": "Firewalla"}],
            "osUptime": 1140,
        },
    ]

    with (
        patch(
            "custom_components.firewalla_local.coordinator.dt_util.utcnow",
            side_effect=lambda: current_time[0],
        ),
        patch(
            "custom_components.firewalla_local.api.client.FirewallaApiClient."
            "async_get_runtime_init_payload",
            new=AsyncMock(side_effect=payloads),
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        uptime_state = _state_for_unique_suffix(hass, "sensor", "_system_uptime_sensor")
        expected_initial = datetime.fromtimestamp(base_boot, tz=UTC).isoformat()
        assert uptime_state.state == expected_initial

        # +60s jitter -> held
        current_time[0] = datetime.fromtimestamp(base_boot + 1060 + 31, tz=UTC)
        await entry.runtime_data.coordinator.async_refresh()
        await hass.async_block_till_done()
        assert hass.states.get(uptime_state.entity_id).state == expected_initial  # type: ignore[union-attr]

        # -60s jitter -> held
        current_time[0] = datetime.fromtimestamp(base_boot + 1120 - 31, tz=UTC)
        await entry.runtime_data.coordinator.async_refresh()
        await hass.async_block_till_done()
        assert hass.states.get(uptime_state.entity_id).state == expected_initial  # type: ignore[union-attr]

        # +360s real reboot -> updates
        current_time[0] = datetime.fromtimestamp(base_boot + 1500, tz=UTC)
        await entry.runtime_data.coordinator.async_refresh()
        await hass.async_block_till_done()
        expected_reboot = datetime.fromtimestamp(base_boot + 360, tz=UTC).isoformat()
        assert hass.states.get(uptime_state.entity_id).state == expected_reboot  # type: ignore[union-attr]


def test_mount_object_id_slug_preserves_live_slugs_and_avoids_collisions() -> None:
    """Test D5: live mount slugs stay identical and collision cases stay distinct."""
    from custom_components.firewalla_local.sensor import _mount_object_id_slug

    assert _mount_object_id_slug("/") == "root"
    assert _mount_object_id_slug("/boot") == "boot"
    assert _mount_object_id_slug("/boot/efi") == "boot_efi"
    assert _mount_object_id_slug("/var/lib/docker") == "var_lib_docker"
    assert _mount_object_id_slug("/log") == "log"
    assert _mount_object_id_slug("/data") == "data"

    assert _mount_object_id_slug("/a_b") == "a__b"
    assert _mount_object_id_slug("/a/b") == "a_b"
    assert _mount_object_id_slug("/root") == "root__mount"
    assert _mount_object_id_slug("/root__mount") == "root____mount"

    mounts = [
        "/",
        "/boot",
        "/boot/efi",
        "/var/lib/docker",
        "/log",
        "/data",
        "/a_b",
        "/a/b",
        "/root",
        "/root__mount",
    ]
    slugs = [_mount_object_id_slug(m) for m in mounts]
    assert len(slugs) == len(set(slugs))


async def test_gold_port_errors_none_when_any_counter_missing_or_invalid(
    hass: HomeAssistant,
) -> None:
    """Test D6: port errors requires all three counters to be non-negative ints."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="license-port-err",
        title="Firewalla Port Errors",
        data={
            CONF_LICENSE: "license-port-err",
            CONF_HOST: "192.0.2.21",
            CONF_GID: "gid-pe",
            CONF_EID: "eid-pe",
            CONF_AID: "aid-pe",
            CONF_SYMMETRIC_KEY: "symmetric-key",
        },
    )
    entry.add_to_hass(hass)

    payload: dict[str, object] = {
        "policyRules": [],
        "hosts": [{"mac": "02:00:00:00:00:01", "name": "Firewalla"}],
        "nicStates": {
            "eth0": {"carrier": "1", "rxError": 0, "txError": 2, "crcError": 3},
            "eth1": {"carrier": "1", "rxError": 5, "txError": 0},
            "eth2": {"carrier": "1", "rxError": 0, "txError": "bad", "crcError": 0},
            "eth3": {"carrier": "1", "rxError": 0, "txError": True, "crcError": 0},
            "eth4": {"carrier": "1", "rxError": 0, "txError": 0, "crcError": -1},
        },
    }

    with patch(
        "custom_components.firewalla_local.api.client.FirewallaApiClient."
        "async_get_runtime_init_payload",
        new=AsyncMock(return_value=payload),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    assert (
        _state_for_unique_suffix(hass, "sensor", "_port_eth0_errors_sensor").state
        == "5"
    )
    for port in ("eth1", "eth2", "eth3", "eth4"):
        assert (
            _state_for_unique_suffix(
                hass, "sensor", f"_port_{port}_errors_sensor"
            ).state
            == STATE_UNKNOWN
        )


async def test_dynamic_add_mounts_gold_ports_and_ap_ports_without_duplicates(
    hass: HomeAssistant,
) -> None:
    """Test D7: mounts, Gold ports, and AP ports add on refresh without duplicates."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="license-d7",
        title="Firewalla D7",
        data={
            CONF_LICENSE: "license-d7",
            CONF_HOST: "192.0.2.22",
            CONF_GID: "gid-d7",
            CONF_EID: "eid-d7",
            CONF_AID: "aid-d7",
            CONF_SYMMETRIC_KEY: "symmetric-key",
        },
    )
    entry.add_to_hass(hass)

    def _payload(*, extra: bool) -> dict[str, object]:
        disk_info: list[dict[str, object]] = [{"mount": "/", "capacity": 0.30}]
        nic_states: dict[str, object] = {
            "eth0": {
                "carrier": "1",
                "speed": "1000",
                "rxError": 0,
                "txError": 0,
                "crcError": 0,
            }
        }
        ap_eths: dict[str, object] = {
            "eth0": {
                "connected": True,
                "linkSpeed": 2500,
                "txBytes": 100,
                "rxBytes": 200,
            }
        }
        if extra:
            disk_info.append({"mount": "/data", "capacity": 0.42})
            nic_states["eth1"] = {
                "carrier": "1",
                "speed": "2500",
                "rxError": 1,
                "txError": 2,
                "crcError": 0,
            }
            ap_eths["eth1"] = {
                "connected": True,
                "linkSpeed": 1000,
                "txBytes": 300,
                "rxBytes": 400,
            }
        return {
            "policyRules": [],
            "hosts": [{"mac": "02:00:00:00:00:01", "name": "Firewalla"}],
            "sysMetrics": {"diskInfo": disk_info},
            "nicStates": nic_states,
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
            "assets": {
                "02:00:00:00:01:01": {
                    "eths": ap_eths,
                }
            },
        }

    payload_initial = _payload(extra=False)
    payload_expanded = _payload(extra=True)

    with patch(
        "custom_components.firewalla_local.api.client.FirewallaApiClient."
        "async_get_runtime_init_payload",
        new=AsyncMock(
            side_effect=[
                payload_initial,
                payload_expanded,
                payload_expanded,
                payload_initial,
                payload_expanded,
                payload_expanded,
            ]
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        registry = er.async_get(hass)
        # Initial: only /, eth0, and AP eth0 exist.
        assert (
            registry.async_get_entity_id(
                "sensor", DOMAIN, f"{entry.entry_id}_system_disk_usage_data_sensor"
            )
            is None
        )
        assert (
            registry.async_get_entity_id(
                "sensor", DOMAIN, f"{entry.entry_id}_port_eth1_speed_sensor"
            )
            is None
        )
        assert (
            registry.async_get_entity_id(
                "binary_sensor", DOMAIN, f"{entry.entry_id}_port_eth1_binary_sensor"
            )
            is None
        )
        assert (
            registry.async_get_entity_id(
                "sensor",
                DOMAIN,
                f"{entry.entry_id}_ap_02:00:00:00:01:01_port_eth1_speed_sensor",
            )
            is None
        )
        assert (
            registry.async_get_entity_id(
                "binary_sensor",
                DOMAIN,
                f"{entry.entry_id}_ap_02:00:00:00:01:01_port_eth1_binary_sensor",
            )
            is None
        )

        # Refresh 2: /data, Gold eth1, and AP eth1 appear without reload.
        await entry.runtime_data.coordinator.async_refresh()
        await hass.async_block_till_done()

        expected_new_uids = [
            ("sensor", f"{entry.entry_id}_system_disk_usage_data_sensor", "42"),
            ("sensor", f"{entry.entry_id}_port_eth1_speed_sensor", "2500"),
            ("sensor", f"{entry.entry_id}_port_eth1_errors_sensor", "3"),
            ("binary_sensor", f"{entry.entry_id}_port_eth1_binary_sensor", STATE_ON),
            (
                "sensor",
                f"{entry.entry_id}_ap_02:00:00:00:01:01_port_eth1_speed_sensor",
                "1000",
            ),
            (
                "sensor",
                f"{entry.entry_id}_ap_02:00:00:00:01:01_port_eth1_tx_bytes_sensor",
                "300",
            ),
            (
                "sensor",
                f"{entry.entry_id}_ap_02:00:00:00:01:01_port_eth1_rx_bytes_sensor",
                "400",
            ),
            (
                "binary_sensor",
                f"{entry.entry_id}_ap_02:00:00:00:01:01_port_eth1_binary_sensor",
                STATE_ON,
            ),
        ]
        for domain, uid, expected_state in expected_new_uids:
            entity_id = registry.async_get_entity_id(domain, DOMAIN, uid)
            assert entity_id is not None, f"missing {uid}"
            state = hass.states.get(entity_id)
            assert state is not None
            assert state.state == expected_state

        count_after_add = len(
            er.async_entries_for_config_entry(registry, entry.entry_id)
        )

        # Refresh 3 (steady) + Refresh 4 (gone) + Refresh 5 (back) -> never duplicates.
        for _ in range(3):
            await entry.runtime_data.coordinator.async_refresh()
            await hass.async_block_till_done()
            assert (
                len(er.async_entries_for_config_entry(registry, entry.entry_id))
                == count_after_add
            )

        # Reload (Refresh 6) -> still no duplicates and states remain populated.
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
        assert (
            len(er.async_entries_for_config_entry(registry, entry.entry_id))
            == count_after_add
        )
        for domain, uid, expected_state in expected_new_uids:
            entity_id = registry.async_get_entity_id(domain, DOMAIN, uid)
            assert entity_id is not None
            state = hass.states.get(entity_id)
            assert state is not None and state.state == expected_state

        # Unload removes coordinator listeners.
        coordinator = entry.runtime_data.coordinator
        assert await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()
        assert not coordinator._listeners


async def test_dynamic_add_ap_and_switch_entities_and_devices_without_duplicates(
    hass: HomeAssistant,
) -> None:
    """Verify D5: APs and switches added after setup get devices and all entities."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="license-d5",
        title="Firewalla D5",
        data={
            CONF_LICENSE: "license-d5",
            CONF_HOST: "192.0.2.23",
            CONF_GID: "gid-d5",
            CONF_EID: "eid-d5",
            CONF_AID: "aid-d5",
            CONF_SYMMETRIC_KEY: "symmetric-key",
        },
    )
    entry.add_to_hass(hass)

    ap1_id = "02:00:00:00:01:01"
    ap2_id = "02:00:00:00:01:02"
    sw1_id = "02:00:00:00:02:01"

    def _payload(*, include_new_ap_and_switch: bool) -> dict[str, object]:
        apc_assets: dict[str, object] = {
            ap1_id: {
                "model": "fwap-D",
                "sysConfig": {"name": "Initial AP"},
            }
        }
        live_assets: dict[str, object] = {
            ap1_id: {
                "sysUptime": 1000,
                "cpu": 10.0,
                "eths": {
                    "eth0": {
                        "connected": True,
                        "linkSpeed": 2500,
                        "txBytes": 100,
                        "rxBytes": 200,
                    }
                },
            }
        }
        if include_new_ap_and_switch:
            apc_assets[ap2_id] = {
                "model": "fwap-D",
                "sysConfig": {"name": "Office AP"},
            }
            apc_assets[sw1_id] = {
                "model": "fwsw-B",
                "sysConfig": {"name": "Core Switch"},
            }
            live_assets[ap2_id] = {
                "healthy": "Healthy",
                "ts": 1774103580,
                "sysUptime": 3600,
                "cpu": 24.5,
                "freeMem": 0.5,
                "latencyToController": 2.0,
                "ecmConnCount": 42,
                "loadAvg": [0.25, 0.30, 0.28],
                "freeOverlayfs": 65,
                "imageLastUpdateTs": 1774000000,
                "lastConfigApplyTs": 1774100000,
                "channelUtilization": {"2g": 18, "5g": 12},
                "wifis": {
                    "wifi0": {"band": "2g", "temp": 45},
                    "wifi1": {"band": "5g", "temp": 49},
                },
                "eths": {
                    "eth0": {
                        "connected": True,
                        "linkSpeed": 2500,
                        "txBytes": 500,
                        "rxBytes": 900,
                    }
                },
            }
            live_assets[sw1_id] = {
                "healthy": "Healthy",
            }
        return {
            "policyRules": [],
            "hosts": [{"mac": "02:00:00:00:00:01", "name": "Firewalla"}],
            "networkConfig": {"apc": {"assets": apc_assets}},
            "assets": live_assets,
        }

    payload_initial = _payload(include_new_ap_and_switch=False)
    payload_expanded = _payload(include_new_ap_and_switch=True)

    with patch(
        "custom_components.firewalla_local.api.client.FirewallaApiClient."
        "async_get_runtime_init_payload",
        new=AsyncMock(
            side_effect=[
                payload_initial,
                payload_expanded,
                payload_expanded,
                payload_initial,
                payload_expanded,
                payload_expanded,
            ]
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        device_registry = dr.async_get(hass)
        entity_registry = er.async_get(hass)

        assert (
            async_get_entry_device(
                device_registry,
                (DOMAIN, f"license-d5_ap_{ap2_id}"),
                entry.entry_id,
            )
            is None
        )
        assert (
            async_get_entry_device(
                device_registry,
                (DOMAIN, f"license-d5_ap_{sw1_id}"),
                entry.entry_id,
            )
            is None
        )
        assert (
            entity_registry.async_get_entity_id(
                "binary_sensor",
                DOMAIN,
                f"{entry.entry_id}_ap_{ap2_id}_system_status_binary_sensor",
            )
            is None
        )
        assert (
            entity_registry.async_get_entity_id(
                "sensor",
                DOMAIN,
                f"{entry.entry_id}_ap_{ap2_id}_uptime_sensor",
            )
            is None
        )
        assert (
            entity_registry.async_get_entity_id(
                "binary_sensor",
                DOMAIN,
                f"{entry.entry_id}_ap_{sw1_id}_system_status_binary_sensor",
            )
            is None
        )

        # Refresh 2: Office AP and Core Switch appear without reload.
        await entry.runtime_data.coordinator.async_refresh()
        await hass.async_block_till_done()

        ap2_device = async_get_entry_device(
            device_registry,
            (DOMAIN, f"license-d5_ap_{ap2_id}"),
            entry.entry_id,
        )
        sw1_device = async_get_entry_device(
            device_registry,
            (DOMAIN, f"license-d5_ap_{sw1_id}"),
            entry.entry_id,
        )
        assert ap2_device is not None
        assert sw1_device is not None

        ap2_sensor_suffixes = [
            "clients",
            "cpu_usage",
            "free_memory",
            "uptime",
            "latency",
            "uplink_mac",
            "uplink_speed",
            "active_connections",
            "load_average",
            "free_storage",
            "last_firmware_update",
            "last_config_applied",
            "clients_2g",
            "channel_utilization_2g",
            "radio_temperature_2g",
            "clients_5g",
            "channel_utilization_5g",
            "radio_temperature_5g",
            "port_eth0_speed",
            "port_eth0_tx_bytes",
            "port_eth0_rx_bytes",
        ]
        ap2_binary_suffixes = [
            "system_status",
            "health",
            "port_eth0",
        ]

        expected_ap2_entities = [
            *(
                ("sensor", f"{entry.entry_id}_ap_{ap2_id}_{suffix}_sensor")
                for suffix in ap2_sensor_suffixes
            ),
            *(
                (
                    "binary_sensor",
                    f"{entry.entry_id}_ap_{ap2_id}_{suffix}_binary_sensor",
                )
                for suffix in ap2_binary_suffixes
            ),
        ]
        for domain, uid in expected_ap2_entities:
            entity_id = registry_id = entity_registry.async_get_entity_id(
                domain, DOMAIN, uid
            )
            assert registry_id is not None, f"missing {uid}"
            reg_entry = entity_registry.async_get(entity_id)
            assert reg_entry is not None
            assert reg_entry.device_id == ap2_device.id

        sw1_status_id = entity_registry.async_get_entity_id(
            "binary_sensor",
            DOMAIN,
            f"{entry.entry_id}_ap_{sw1_id}_system_status_binary_sensor",
        )
        assert sw1_status_id is not None
        sw1_status_entry = entity_registry.async_get(sw1_status_id)
        assert sw1_status_entry is not None
        assert sw1_status_entry.device_id == sw1_device.id
        # Switch gets status only, not AP health or AP sensors.
        assert (
            entity_registry.async_get_entity_id(
                "binary_sensor",
                DOMAIN,
                f"{entry.entry_id}_ap_{sw1_id}_health_binary_sensor",
            )
            is None
        )
        assert (
            entity_registry.async_get_entity_id(
                "sensor",
                DOMAIN,
                f"{entry.entry_id}_ap_{sw1_id}_uptime_sensor",
            )
            is None
        )

        # Spot-check live states on newly added AP status, health, uptime, and switch.
        ap2_status_id = entity_registry.async_get_entity_id(
            "binary_sensor",
            DOMAIN,
            f"{entry.entry_id}_ap_{ap2_id}_system_status_binary_sensor",
        )
        ap2_health_id = entity_registry.async_get_entity_id(
            "binary_sensor",
            DOMAIN,
            f"{entry.entry_id}_ap_{ap2_id}_health_binary_sensor",
        )
        ap2_uptime_id = entity_registry.async_get_entity_id(
            "sensor",
            DOMAIN,
            f"{entry.entry_id}_ap_{ap2_id}_uptime_sensor",
        )
        expected_uptime_state = datetime.fromtimestamp(1774099980, tz=UTC).isoformat()
        assert ap2_status_id and hass.states.get(ap2_status_id).state == STATE_ON
        assert ap2_health_id and hass.states.get(ap2_health_id).state == STATE_OFF
        assert (
            ap2_uptime_id
            and hass.states.get(ap2_uptime_id).state == expected_uptime_state
        )
        assert hass.states.get(sw1_status_id).state == STATE_ON

        count_after_add = len(
            er.async_entries_for_config_entry(entity_registry, entry.entry_id)
        )

        # Refresh 3 (steady) + Refresh 4 (transient drop) + Refresh 5 (back):
        # no duplicates and AP2 device keeps its id across transient drop.
        for _ in range(3):
            await entry.runtime_data.coordinator.async_refresh()
            await hass.async_block_till_done()
            assert (
                len(er.async_entries_for_config_entry(entity_registry, entry.entry_id))
                == count_after_add
            )
        assert (
            async_get_entry_device(
                device_registry,
                (DOMAIN, f"license-d5_ap_{ap2_id}"),
                entry.entry_id,
            ).id
            == ap2_device.id
        )

        # Reload (Refresh 6) keeps exact entity count and live states.
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
        assert (
            len(er.async_entries_for_config_entry(entity_registry, entry.entry_id))
            == count_after_add
        )
        assert hass.states.get(ap2_status_id).state == STATE_ON
        assert hass.states.get(ap2_uptime_id).state == expected_uptime_state
        assert hass.states.get(sw1_status_id).state == STATE_ON

        # Unload releases coordinator listeners.
        coordinator = entry.runtime_data.coordinator
        assert await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()
        assert not coordinator._listeners
