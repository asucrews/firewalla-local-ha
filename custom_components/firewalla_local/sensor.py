"""Sensor platform for Firewalla Local system-monitoring surfaces."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Final

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    REVOLUTIONS_PER_MINUTE,
    EntityCategory,
    UnitOfDataRate,
    UnitOfInformation,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import (
    ATTR_ALARM_ACTIVE_COUNT,
    ATTR_ALARM_ARCHIVED_COUNT,
    ATTR_ALARM_CATEGORY_COUNTS,
    ATTR_ALARM_CATEGORY_COUNTS_COMPLETE,
    ATTR_ALARM_PENDING_COUNT,
    ATTR_AP_LOAD_5M,
    ATTR_AP_LOAD_15M,
    ATTR_BLOCKED_DESTINATIONS_BY_CATEGORY,
    ATTR_BLOCKED_DESTINATIONS_HOST_COUNT,
    ATTR_BLOCKED_INBOUND_REGION_COUNT,
    ATTR_BLOCKED_INBOUND_TOP_REGIONS,
    ATTR_BLOCKED_WINDOW_START,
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
    ENTITY_SUFFIX_SENSOR,
    MANUFACTURER,
    TRANS_KEY_ENTITY_SENSOR_ALARM_COUNT,
    TRANS_KEY_ENTITY_SENSOR_AP_ACTIVE_CONNECTIONS,
    TRANS_KEY_ENTITY_SENSOR_AP_CHANNEL_UTILIZATION,
    TRANS_KEY_ENTITY_SENSOR_AP_CLIENTS,
    TRANS_KEY_ENTITY_SENSOR_AP_CLIENTS_BAND,
    TRANS_KEY_ENTITY_SENSOR_AP_CPU_USAGE,
    TRANS_KEY_ENTITY_SENSOR_AP_FREE_MEMORY,
    TRANS_KEY_ENTITY_SENSOR_AP_FREE_STORAGE,
    TRANS_KEY_ENTITY_SENSOR_AP_LAST_CONFIG_APPLIED,
    TRANS_KEY_ENTITY_SENSOR_AP_LAST_FIRMWARE_UPDATE,
    TRANS_KEY_ENTITY_SENSOR_AP_LATENCY,
    TRANS_KEY_ENTITY_SENSOR_AP_LOAD_AVERAGE,
    TRANS_KEY_ENTITY_SENSOR_AP_PORT_RX_BYTES,
    TRANS_KEY_ENTITY_SENSOR_AP_PORT_SPEED,
    TRANS_KEY_ENTITY_SENSOR_AP_PORT_TX_BYTES,
    TRANS_KEY_ENTITY_SENSOR_AP_RADIO_TEMPERATURE,
    TRANS_KEY_ENTITY_SENSOR_AP_UPLINK_MAC,
    TRANS_KEY_ENTITY_SENSOR_AP_UPLINK_SPEED,
    TRANS_KEY_ENTITY_SENSOR_AP_UPTIME,
    TRANS_KEY_ENTITY_SENSOR_BLOCKED_DESTINATIONS_TODAY,
    TRANS_KEY_ENTITY_SENSOR_BLOCKED_INBOUND_TODAY,
    TRANS_KEY_ENTITY_SENSOR_LAST_WEAK_PASSWORD_SCAN,
    TRANS_KEY_ENTITY_SENSOR_NEW_HOSTS_7D,
    TRANS_KEY_ENTITY_SENSOR_NEW_HOSTS_24H,
    TRANS_KEY_ENTITY_SENSOR_SSID_BAND_RX_BYTES,
    TRANS_KEY_ENTITY_SENSOR_SSID_BAND_TX_BYTES,
    TRANS_KEY_ENTITY_SENSOR_SSID_CLIENTS,
    TRANS_KEY_ENTITY_SENSOR_SWITCH_CPU_USAGE,
    TRANS_KEY_ENTITY_SENSOR_SWITCH_FREE_MEMORY,
    TRANS_KEY_ENTITY_SENSOR_SWITCH_PORT_SPEED,
    TRANS_KEY_ENTITY_SENSOR_SYSTEM_CPU_USAGE,
    TRANS_KEY_ENTITY_SENSOR_SYSTEM_DISK_USAGE,
    TRANS_KEY_ENTITY_SENSOR_SYSTEM_FAN_SPEED,
    TRANS_KEY_ENTITY_SENSOR_SYSTEM_MEMORY_USAGE,
    TRANS_KEY_ENTITY_SENSOR_SYSTEM_PORT_ERRORS,
    TRANS_KEY_ENTITY_SENSOR_SYSTEM_PORT_LINK_DROPS,
    TRANS_KEY_ENTITY_SENSOR_SYSTEM_PORT_SPEED,
    TRANS_KEY_ENTITY_SENSOR_SYSTEM_UPTIME,
    TRANS_KEY_ENTITY_SENSOR_UPNP_MAPPINGS,
    TRANS_KEY_ENTITY_SENSOR_WAN_DATA_PLAN,
    TRANS_KEY_ENTITY_SENSOR_WAN_DATA_PLAN_USED,
    TRANS_KEY_ENTITY_SENSOR_WAN_INTERNET_QUALITY_LATENCY,
    TRANS_KEY_ENTITY_SENSOR_WAN_INTERNET_QUALITY_PACKET_LOSS,
    TRANS_KEY_ENTITY_SENSOR_WAN_SPEED_TEST_DOWNLOAD,
    TRANS_KEY_ENTITY_SENSOR_WAN_SPEED_TEST_LATENCY,
    TRANS_KEY_ENTITY_SENSOR_WAN_SPEED_TEST_UPLOAD,
    TRANS_KEY_ENTITY_SENSOR_WAN_USAGE_DOWNLOAD,
    TRANS_KEY_ENTITY_SENSOR_WAN_USAGE_TOTAL,
    TRANS_KEY_ENTITY_SENSOR_WAN_USAGE_UPLOAD,
    TRANS_KEY_ENTITY_SENSOR_WATCHED_USER_TODAY_USAGE,
    TRANS_KEY_ENTITY_SENSOR_WEAK_PASSWORDS,
    TRANS_KEY_PURPOSE_ALARM_ACTIVITY,
    TRANS_KEY_PURPOSE_AP_ACTIVE_CONNECTIONS,
    TRANS_KEY_PURPOSE_AP_CHANNEL_UTILIZATION,
    TRANS_KEY_PURPOSE_AP_CLIENTS,
    TRANS_KEY_PURPOSE_AP_CPU_USAGE,
    TRANS_KEY_PURPOSE_AP_FREE_MEMORY,
    TRANS_KEY_PURPOSE_AP_FREE_STORAGE,
    TRANS_KEY_PURPOSE_AP_LAST_CONFIG_APPLIED,
    TRANS_KEY_PURPOSE_AP_LAST_FIRMWARE_UPDATE,
    TRANS_KEY_PURPOSE_AP_LATENCY,
    TRANS_KEY_PURPOSE_AP_LOAD_AVERAGE,
    TRANS_KEY_PURPOSE_AP_PORT_SPEED,
    TRANS_KEY_PURPOSE_AP_PORT_TRAFFIC,
    TRANS_KEY_PURPOSE_AP_RADIO_TEMPERATURE,
    TRANS_KEY_PURPOSE_AP_UPLINK_MAC,
    TRANS_KEY_PURPOSE_AP_UPLINK_SPEED,
    TRANS_KEY_PURPOSE_AP_UPTIME,
    TRANS_KEY_PURPOSE_BLOCKED_DESTINATIONS_TODAY,
    TRANS_KEY_PURPOSE_BLOCKED_INBOUND_TODAY,
    TRANS_KEY_PURPOSE_INTERNET_QUALITY,
    TRANS_KEY_PURPOSE_LAST_WEAK_PASSWORD_SCAN,
    TRANS_KEY_PURPOSE_NEW_HOSTS,
    TRANS_KEY_PURPOSE_SPEED_TEST,
    TRANS_KEY_PURPOSE_SSID_CLIENTS,
    TRANS_KEY_PURPOSE_SSID_TRAFFIC,
    TRANS_KEY_PURPOSE_SWITCH_CPU_USAGE,
    TRANS_KEY_PURPOSE_SWITCH_FREE_MEMORY,
    TRANS_KEY_PURPOSE_SWITCH_PORT_SPEED,
    TRANS_KEY_PURPOSE_SYSTEM_CPU_USAGE,
    TRANS_KEY_PURPOSE_SYSTEM_DISK_USAGE,
    TRANS_KEY_PURPOSE_SYSTEM_FAN_SPEED,
    TRANS_KEY_PURPOSE_SYSTEM_MEMORY_USAGE,
    TRANS_KEY_PURPOSE_SYSTEM_PORT_ERRORS,
    TRANS_KEY_PURPOSE_SYSTEM_PORT_LINK_DROPS,
    TRANS_KEY_PURPOSE_SYSTEM_PORT_SPEED,
    TRANS_KEY_PURPOSE_SYSTEM_UPTIME,
    TRANS_KEY_PURPOSE_UPNP_MAPPINGS,
    TRANS_KEY_PURPOSE_WAN_DATA_PLAN,
    TRANS_KEY_PURPOSE_WAN_DATA_PLAN_USED,
    TRANS_KEY_PURPOSE_WAN_USAGE,
    TRANS_KEY_PURPOSE_WATCHED_USER_USAGE,
    TRANS_KEY_PURPOSE_WEAK_PASSWORDS,
    TRANS_PLACEHOLDER_BAND,
    TRANS_PLACEHOLDER_MOUNT,
    TRANS_PLACEHOLDER_PORT,
    TRANS_PLACEHOLDER_SSID_NAME,
    TRANS_PLACEHOLDER_WAN_NAME,
)
from .coordinator import FirewallaConfigEntry, get_enabled_ssid_entities
from .entity import FirewallaEntity
from .managers.wireless_manager import (
    FirewallaAccessPoint,
    FirewallaAccessPointLive,
    FirewallaAccessPointPortLive,
    FirewallaSsidProfile,
    FirewallaSwitchLive,
    FirewallaSwitchPortLive,
)
from .models import (
    FirewallaInternetQualitySample,
    FirewallaSpeedTestResult,
    FirewallaSystemPortState,
    FirewallaWanDataPlan,
    FirewallaWanUsageSummary,
    FirewallaWatchedUser,
)
from .utils.host_activity import (
    NEW_HOST_7D_WINDOW_SECONDS,
    NEW_HOST_24H_WINDOW_SECONDS,
)
from .utils.values import iso_instant

PARALLEL_UPDATES = 0

_BAND_DISPLAY_LABELS: Final = {
    "2g": "2.4 GHz",
    "5g": "5 GHz",
    "6g": "6 GHz",
}
_SSID_TRAFFIC_BANDS: Final = ("2g", "5g", "6g")


def _format_band_label(band: str) -> str:
    """Return the user-facing frequency label for one wireless band key."""
    return _BAND_DISPLAY_LABELS.get(band, band)


async def async_setup_entry(
    _hass: HomeAssistant,
    entry: FirewallaConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Firewalla Local sensors from a config entry."""
    del _hass

    speed_test_entities: list[SensorEntity] = []
    for wan in entry.runtime_data.integration_manager.get_available_wans():
        speed_test_entities.extend(
            (
                FirewallaWanSpeedTestDownloadSensor(entry, wan.uuid),
                FirewallaWanSpeedTestUploadSensor(entry, wan.uuid),
                FirewallaWanSpeedTestLatencySensor(entry, wan.uuid),
                FirewallaWanInternetQualityLatencySensor(entry, wan.uuid),
                FirewallaWanInternetQualityPacketLossSensor(entry, wan.uuid),
            )
        )

    wan_usage_entities: list[SensorEntity] = []
    for (
        usage_summary
    ) in entry.runtime_data.integration_manager.get_current_wan_usage_summaries():
        wan_usage_entities.extend(
            (
                FirewallaWanUsageDownloadSensor(entry, usage_summary.wan_uuid),
                FirewallaWanUsageUploadSensor(entry, usage_summary.wan_uuid),
                FirewallaWanUsageTotalSensor(entry, usage_summary.wan_uuid),
            )
        )

    wan_data_plan_entities: list[SensorEntity] = []
    for data_plan in entry.runtime_data.integration_manager.get_wan_data_plans():
        wan_data_plan_entities.extend(
            (
                FirewallaWanDataPlanSensor(entry, data_plan.wan_uuid),
                FirewallaWanDataPlanUsedSensor(entry, data_plan.wan_uuid),
            )
        )

    integration_manager = entry.runtime_data.integration_manager
    wireless_manager = entry.runtime_data.wireless_manager

    added_disk_mounts: set[str] = set()
    added_system_ports: set[str] = set()
    added_aps: set[str] = set()
    added_ap_bands: set[tuple[str, str]] = set()
    added_ap_ports: set[tuple[str, str]] = set()
    added_switches: set[str] = set()
    added_switch_ports: set[tuple[str, str]] = set()

    def _collect_new_disk_mount_sensors() -> list[SensorEntity]:
        new_entities: list[SensorEntity] = []
        system_status = integration_manager.system_status
        if system_status is not None and system_status.disk_usage_percent_by_mount:
            for mount in system_status.disk_usage_percent_by_mount:
                if mount in added_disk_mounts:
                    continue
                added_disk_mounts.add(mount)
                new_entities.append(FirewallaSystemDiskUsageSensor(entry, mount))
        return new_entities

    def _collect_new_system_port_sensors() -> list[SensorEntity]:
        new_entities: list[SensorEntity] = []
        for port_name in integration_manager.get_system_ports():
            if port_name in added_system_ports:
                continue
            added_system_ports.add(port_name)
            new_entities.extend(
                (
                    FirewallaSystemPortSpeedSensor(entry, port_name),
                    FirewallaSystemPortLinkDropsSensor(entry, port_name),
                    FirewallaSystemPortErrorsSensor(entry, port_name),
                )
            )
        return new_entities

    def _collect_new_ap_sensors() -> list[SensorEntity]:
        new_entities: list[SensorEntity] = []
        for ap in wireless_manager.get_access_points():
            if not wireless_manager.is_access_point(ap.asset_id):
                continue
            if ap.asset_id not in added_aps:
                added_aps.add(ap.asset_id)
                new_entities.extend(
                    (
                        FirewallaAccessPointClientsSensor(entry, ap.asset_id),
                        FirewallaAccessPointCpuUsageSensor(entry, ap.asset_id),
                        FirewallaAccessPointFreeMemorySensor(entry, ap.asset_id),
                        FirewallaAccessPointUptimeSensor(entry, ap.asset_id),
                        FirewallaAccessPointLatencySensor(entry, ap.asset_id),
                        FirewallaAccessPointUplinkMacSensor(entry, ap.asset_id),
                        FirewallaAccessPointUplinkSpeedSensor(entry, ap.asset_id),
                        FirewallaAccessPointActiveConnectionsSensor(entry, ap.asset_id),
                        FirewallaAccessPointLoadAverageSensor(entry, ap.asset_id),
                        FirewallaAccessPointFreeStorageSensor(entry, ap.asset_id),
                        FirewallaAccessPointLastFirmwareUpdateSensor(
                            entry, ap.asset_id
                        ),
                        FirewallaAccessPointLastConfigAppliedSensor(entry, ap.asset_id),
                    )
                )
            if (live := wireless_manager.get_access_point_live(ap.asset_id)) is None:
                continue
            for band in live.bands:
                band_key = (ap.asset_id, band)
                if band_key in added_ap_bands:
                    continue
                added_ap_bands.add(band_key)
                new_entities.extend(
                    (
                        FirewallaAccessPointBandClientsSensor(entry, ap.asset_id, band),
                        FirewallaAccessPointChannelUtilizationSensor(
                            entry, ap.asset_id, band
                        ),
                        FirewallaAccessPointRadioTemperatureSensor(
                            entry, ap.asset_id, band
                        ),
                    )
                )
            for port_name in live.ports:
                port_key = (ap.asset_id, port_name)
                if port_key in added_ap_ports:
                    continue
                added_ap_ports.add(port_key)
                new_entities.extend(
                    (
                        FirewallaAccessPointPortSpeedSensor(
                            entry, ap.asset_id, port_name
                        ),
                        FirewallaAccessPointPortTransmittedSensor(
                            entry, ap.asset_id, port_name
                        ),
                        FirewallaAccessPointPortReceivedSensor(
                            entry, ap.asset_id, port_name
                        ),
                    )
                )
        return new_entities

    def _collect_new_switch_sensors() -> list[SensorEntity]:
        new_entities: list[SensorEntity] = []
        for ap in wireless_manager.get_access_points():
            if not wireless_manager.is_switch(ap.asset_id):
                continue
            if (live := wireless_manager.get_switch_live(ap.asset_id)) is None:
                continue
            if ap.asset_id not in added_switches:
                added_switches.add(ap.asset_id)
                new_entities.extend(
                    (
                        FirewallaSwitchCpuUsageSensor(entry, ap.asset_id),
                        FirewallaSwitchFreeMemorySensor(entry, ap.asset_id),
                    )
                )
            for port_name in live.ports:
                port_key = (ap.asset_id, port_name)
                if port_key in added_switch_ports:
                    continue
                added_switch_ports.add(port_key)
                new_entities.append(
                    FirewallaSwitchPortSpeedSensor(entry, ap.asset_id, port_name)
                )
        return new_entities

    ap_entities = _collect_new_ap_sensors()
    switch_entities = _collect_new_switch_sensors()

    ssid_entities: list[SensorEntity] = []
    if get_enabled_ssid_entities(entry.options):
        for profile in wireless_manager.get_ssid_profiles():
            ssid_entities.append(
                FirewallaSsidClientsSensor(entry, profile.profile_uuid)
            )
            for band in _SSID_TRAFFIC_BANDS:
                ssid_entities.extend(
                    (
                        FirewallaSsidBandTransmittedSensor(
                            entry, profile.profile_uuid, band
                        ),
                        FirewallaSsidBandReceivedSensor(
                            entry, profile.profile_uuid, band
                        ),
                    )
                )

    system_health_entities: list[SensorEntity] = [
        FirewallaSystemCpuUsageSensor(entry),
        FirewallaSystemMemoryUsageSensor(entry),
        FirewallaSystemUptimeSensor(entry),
        *_collect_new_disk_mount_sensors(),
    ]
    system_status = integration_manager.system_status
    if (
        system_status is not None
        and system_status.fan_speed_rpm is not None
        and system_status.fan_speed_rpm >= 0
    ):
        system_health_entities.append(FirewallaSystemFanSpeedSensor(entry))

    system_port_entities = _collect_new_system_port_sensors()

    async_add_entities(
        [
            FirewallaAlarmCountSensor(entry),
            FirewallaNewHosts24hSensor(entry),
            FirewallaNewHosts7dSensor(entry),
            FirewallaWeakPasswordsSensor(entry),
            FirewallaLastWeakPasswordScanSensor(entry),
            FirewallaBlockedDestinationsTodaySensor(entry),
            FirewallaBlockedInboundTodaySensor(entry),
            FirewallaUpnpMappingsSensor(entry),
            *system_health_entities,
            *system_port_entities,
            *speed_test_entities,
            *wan_usage_entities,
            *wan_data_plan_entities,
            *ap_entities,
            *switch_entities,
            *ssid_entities,
            *[
                FirewallaWatchedUserTodayUsageSensor(entry, user_id)
                for user_id in (
                    entry.runtime_data.user_manager.configured_watched_user_ids
                )
            ],
        ]
    )

    @callback
    def _async_add_dynamic_sensors() -> None:
        new_entities: list[SensorEntity] = [
            *_collect_new_disk_mount_sensors(),
            *_collect_new_system_port_sensors(),
            *_collect_new_ap_sensors(),
            *_collect_new_switch_sensors(),
        ]
        if new_entities:
            async_add_entities(new_entities)

    entry.async_on_unload(
        entry.runtime_data.coordinator.async_add_listener(_async_add_dynamic_sensors)
    )


class FirewallaAlarmCountSensor(FirewallaEntity, SensorEntity):
    """Expose Firewalla's authoritative active-alarm count."""

    _attr_translation_key = TRANS_KEY_ENTITY_SENSOR_ALARM_COUNT
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, entry: FirewallaConfigEntry) -> None:
        """Initialize the alarm-count sensor."""
        super().__init__(entry, entry.runtime_data.coordinator)
        self._attr_native_unit_of_measurement = None
        self._attr_unique_id = self.integration_manager.build_entity_unique_id(
            object_id="alarm_count",
            suffix=ENTITY_SUFFIX_SENSOR,
        )

    @property
    def native_value(self) -> int:
        """Return the active alarm count from the latest init payload."""
        return self.alarm_manager.active_count

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        """Return bounded count summaries for active alarms."""
        return {
            **self.build_state_attributes(TRANS_KEY_PURPOSE_ALARM_ACTIVITY),
            ATTR_ALARM_ACTIVE_COUNT: self.alarm_manager.active_count,
            ATTR_ALARM_ARCHIVED_COUNT: self.alarm_manager.archived_count,
            ATTR_ALARM_PENDING_COUNT: self.alarm_manager.pending_count,
            ATTR_ALARM_CATEGORY_COUNTS: self.alarm_manager.active_by_category,
            ATTR_ALARM_CATEGORY_COUNTS_COMPLETE: (
                self.alarm_manager.active_category_counts_complete
            ),
        }


def _mount_object_id_slug(mount: str) -> str:
    """Return a stable unique-ID slug for one filesystem mount point."""
    if mount == "/":
        return "root"
    slug = mount.strip("/").replace("_", "__").replace("/", "_")
    if slug == "root":
        return "root__mount"
    return slug


class _FirewallaNewHostsSensor(FirewallaEntity, SensorEntity):
    """Shared base for newly discovered host count sensors."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(
        self,
        entry: FirewallaConfigEntry,
        *,
        window_seconds: int,
        object_id: str,
        translation_key: str,
    ) -> None:
        """Initialize one new-hosts sensor."""
        super().__init__(entry, entry.runtime_data.coordinator)
        self._window_seconds = window_seconds
        self._attr_translation_key = translation_key
        self._attr_unique_id = self.integration_manager.build_entity_unique_id(
            object_id=object_id,
            suffix=ENTITY_SUFFIX_SENSOR,
        )

    @property
    def native_value(self) -> int | None:
        """Return count of hosts first found within the configured window."""
        result = self.host_manager.new_hosts_in_window(self._window_seconds)
        return result[0] if result is not None else None

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        """Return bounded list of newest host names in the window."""
        result = self.host_manager.new_hosts_in_window(self._window_seconds)
        return {
            **self.build_state_attributes(TRANS_KEY_PURPOSE_NEW_HOSTS),
            ATTR_NEW_HOSTS: list(result[1]) if result is not None else None,
        }


class FirewallaNewHosts24hSensor(_FirewallaNewHostsSensor):
    """Expose count of hosts first found within 24 hours of activity reference."""

    def __init__(self, entry: FirewallaConfigEntry) -> None:
        """Initialize the 24-hour new-hosts sensor."""
        super().__init__(
            entry,
            window_seconds=NEW_HOST_24H_WINDOW_SECONDS,
            object_id="new_hosts_24h",
            translation_key=TRANS_KEY_ENTITY_SENSOR_NEW_HOSTS_24H,
        )


class FirewallaNewHosts7dSensor(_FirewallaNewHostsSensor):
    """Expose count of hosts first found within 7 days of activity reference."""

    def __init__(self, entry: FirewallaConfigEntry) -> None:
        """Initialize the 7-day new-hosts sensor."""
        super().__init__(
            entry,
            window_seconds=NEW_HOST_7D_WINDOW_SECONDS,
            object_id="new_hosts_7d",
            translation_key=TRANS_KEY_ENTITY_SENSOR_NEW_HOSTS_7D,
        )


class FirewallaWeakPasswordsSensor(FirewallaEntity, SensorEntity):
    """Expose count of hosts with weak passwords in the latest completed scan."""

    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_translation_key = TRANS_KEY_ENTITY_SENSOR_WEAK_PASSWORDS

    def __init__(self, entry: FirewallaConfigEntry) -> None:
        """Initialize the weak-passwords sensor."""
        super().__init__(entry, entry.runtime_data.coordinator)
        self._attr_unique_id = self.integration_manager.build_entity_unique_id(
            object_id="weak_passwords",
            suffix=ENTITY_SUFFIX_SENSOR,
        )

    @property
    def native_value(self) -> int | None:
        """Return count of weak-password hosts in the newest completed scan task."""
        summary = self.integration_manager.get_weak_password_scan_summary()
        return summary.weak_count if summary is not None else None

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        """Return scanned host count and capped list of weak host names."""
        summary = self.integration_manager.get_weak_password_scan_summary()
        return {
            **self.build_state_attributes(TRANS_KEY_PURPOSE_WEAK_PASSWORDS),
            ATTR_WEAK_PASSWORDS_HOSTS_SCANNED: (
                summary.hosts_scanned if summary is not None else None
            ),
            ATTR_WEAK_PASSWORDS_WEAK_HOSTS: (
                list(summary.weak_hosts) if summary is not None else None
            ),
        }


class FirewallaLastWeakPasswordScanSensor(FirewallaEntity, SensorEntity):
    """Expose completion timestamp of the last weak-password scan."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_translation_key = TRANS_KEY_ENTITY_SENSOR_LAST_WEAK_PASSWORD_SCAN

    def __init__(self, entry: FirewallaConfigEntry) -> None:
        """Initialize the last-weak-password-scan diagnostic timestamp sensor."""
        super().__init__(entry, entry.runtime_data.coordinator)
        self._attr_unique_id = self.integration_manager.build_entity_unique_id(
            object_id="last_weak_password_scan",
            suffix=ENTITY_SUFFIX_SENSOR,
        )

    @property
    def native_value(self) -> datetime | None:
        """Return UTC completion timestamp of the last weak-password scan."""
        return self.integration_manager.get_last_weak_password_scan_at()

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        """Return bounded metadata attributes."""
        return self.build_state_attributes(TRANS_KEY_PURPOSE_LAST_WEAK_PASSWORD_SCAN)


class FirewallaBlockedDestinationsTodaySensor(FirewallaEntity, SensorEntity):
    """Expose blocked outbound destinations today since midnight (box time)."""

    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_translation_key = TRANS_KEY_ENTITY_SENSOR_BLOCKED_DESTINATIONS_TODAY

    def __init__(self, entry: FirewallaConfigEntry) -> None:
        """Initialize the blocked-destinations today sensor."""
        super().__init__(entry, entry.runtime_data.coordinator)
        self._attr_unique_id = self.integration_manager.build_entity_unique_id(
            object_id="blocked_destinations_today",
            suffix=ENTITY_SUFFIX_SENSOR,
        )

    @property
    def native_value(self) -> int | None:
        """Return total blocked destinations in today's rollup."""
        summary = self.integration_manager.get_blocked_destinations_today_summary()
        return summary.total_destinations if summary is not None else None

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        """Return host count, category breakdown, and window start."""
        summary = self.integration_manager.get_blocked_destinations_today_summary()
        return {
            **self.build_state_attributes(TRANS_KEY_PURPOSE_BLOCKED_DESTINATIONS_TODAY),
            ATTR_BLOCKED_DESTINATIONS_HOST_COUNT: (
                summary.host_count if summary is not None else None
            ),
            ATTR_BLOCKED_DESTINATIONS_BY_CATEGORY: (
                {
                    key: {
                        "destinations": category.destinations,
                        "host_count": category.host_count,
                    }
                    for key, category in summary.by_category.items()
                }
                if summary is not None
                else None
            ),
            ATTR_BLOCKED_WINDOW_START: (
                summary.window_start if summary is not None else None
            ),
        }


class FirewallaBlockedInboundTodaySensor(FirewallaEntity, SensorEntity):
    """Expose blocked inbound attempts today since midnight (box time)."""

    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_translation_key = TRANS_KEY_ENTITY_SENSOR_BLOCKED_INBOUND_TODAY

    def __init__(self, entry: FirewallaConfigEntry) -> None:
        """Initialize the blocked-inbound today sensor."""
        super().__init__(entry, entry.runtime_data.coordinator)
        self._attr_unique_id = self.integration_manager.build_entity_unique_id(
            object_id="blocked_inbound_today",
            suffix=ENTITY_SUFFIX_SENSOR,
        )

    @property
    def native_value(self) -> int | None:
        """Return total blocked inbound attempts in today's rollup."""
        summary = self.integration_manager.get_blocked_inbound_today_summary()
        return summary.total_count if summary is not None else None

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        """Return region count, top 5 regions, and window start."""
        summary = self.integration_manager.get_blocked_inbound_today_summary()
        return {
            **self.build_state_attributes(TRANS_KEY_PURPOSE_BLOCKED_INBOUND_TODAY),
            ATTR_BLOCKED_INBOUND_REGION_COUNT: (
                summary.region_count if summary is not None else None
            ),
            ATTR_BLOCKED_INBOUND_TOP_REGIONS: (
                [
                    {"region": item.region, "count": item.count}
                    for item in summary.top_regions
                ]
                if summary is not None
                else None
            ),
            ATTR_BLOCKED_WINDOW_START: (
                summary.window_start if summary is not None else None
            ),
        }


class FirewallaUpnpMappingsSensor(FirewallaEntity, SensorEntity):
    """Expose count of enabled UPnP port mappings."""

    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_translation_key = TRANS_KEY_ENTITY_SENSOR_UPNP_MAPPINGS

    def __init__(self, entry: FirewallaConfigEntry) -> None:
        """Initialize the UPnP mappings sensor."""
        super().__init__(entry, entry.runtime_data.coordinator)
        self._attr_unique_id = self.integration_manager.build_entity_unique_id(
            object_id="upnp_mappings",
            suffix=ENTITY_SUFFIX_SENSOR,
        )

    @property
    def native_value(self) -> int | None:
        """Return count of enabled UPnP mappings."""
        summary = self.integration_manager.get_upnp_mappings_summary()
        return summary.enabled_count if summary is not None else None

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        """Return capped list of enabled UPnP mapping dicts."""
        summary = self.integration_manager.get_upnp_mappings_summary()
        return {
            **self.build_state_attributes(TRANS_KEY_PURPOSE_UPNP_MAPPINGS),
            ATTR_UPNP_MAPPINGS: (
                [
                    {
                        "protocol": mapping.protocol,
                        "public_port": mapping.public_port,
                        "private_ip": mapping.private_ip,
                        "private_port": mapping.private_port,
                        "description": mapping.description,
                    }
                    for mapping in summary.mappings
                ]
                if summary is not None
                else None
            ),
        }


class _FirewallaSystemHealthSensor(FirewallaEntity, SensorEntity):
    """Shared base for router-level system-health sensors."""

    def __init__(
        self,
        entry: FirewallaConfigEntry,
        *,
        object_id: str,
        translation_key: str,
        purpose_key: str,
    ) -> None:
        """Initialize one router system-health sensor."""
        super().__init__(entry, entry.runtime_data.coordinator)
        self._purpose_key = purpose_key
        self._attr_translation_key = translation_key
        self._attr_unique_id = self.integration_manager.build_entity_unique_id(
            object_id=object_id,
            suffix=ENTITY_SUFFIX_SENSOR,
        )

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        """Return bounded metadata attributes."""
        return self.build_state_attributes(self._purpose_key)


class FirewallaSystemCpuUsageSensor(_FirewallaSystemHealthSensor):
    """Expose 1-minute average CPU usage percentage for the Firewalla box."""

    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, entry: FirewallaConfigEntry) -> None:
        """Initialize the router CPU usage sensor."""
        super().__init__(
            entry,
            object_id="system_cpu_usage",
            translation_key=TRANS_KEY_ENTITY_SENSOR_SYSTEM_CPU_USAGE,
            purpose_key=TRANS_KEY_PURPOSE_SYSTEM_CPU_USAGE,
        )

    @property
    def native_value(self) -> float | None:
        """Return the 1-minute average CPU usage percentage."""
        system_status = self.system_status
        return system_status.cpu_usage_1m if system_status is not None else None


class FirewallaSystemMemoryUsageSensor(_FirewallaSystemHealthSensor):
    """Expose memory usage percentage for the Firewalla box."""

    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, entry: FirewallaConfigEntry) -> None:
        """Initialize the router memory usage sensor."""
        super().__init__(
            entry,
            object_id="system_memory_usage",
            translation_key=TRANS_KEY_ENTITY_SENSOR_SYSTEM_MEMORY_USAGE,
            purpose_key=TRANS_KEY_PURPOSE_SYSTEM_MEMORY_USAGE,
        )

    @property
    def native_value(self) -> float | None:
        """Return the memory usage percentage."""
        system_status = self.system_status
        return system_status.memory_usage_percent if system_status is not None else None


class FirewallaSystemUptimeSensor(_FirewallaSystemHealthSensor):
    """Expose boot timestamp for the Firewalla box."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, entry: FirewallaConfigEntry) -> None:
        """Initialize the router uptime timestamp sensor."""
        super().__init__(
            entry,
            object_id="system_uptime",
            translation_key=TRANS_KEY_ENTITY_SENSOR_SYSTEM_UPTIME,
            purpose_key=TRANS_KEY_PURPOSE_SYSTEM_UPTIME,
        )
        self._last_boot_time: datetime | None = None

    @property
    def native_value(self) -> datetime | None:
        """Return the box boot timestamp rounded to the nearest minute."""
        system_status = self.system_status
        updated_at = self.coordinator.last_runtime_data_updated_at
        if (
            system_status is None
            or system_status.uptime_seconds is None
            or system_status.uptime_seconds < 0
            or updated_at is None
        ):
            return None
        boot_epoch = updated_at.timestamp() - system_status.uptime_seconds
        if boot_epoch <= 0:
            return None
        rounded_epoch = round(boot_epoch / 60) * 60
        try:
            candidate = datetime.fromtimestamp(rounded_epoch, tz=UTC)
        except (OverflowError, OSError, ValueError):
            return None
        if (
            self._last_boot_time is not None
            and abs((candidate - self._last_boot_time).total_seconds()) <= 60
        ):
            return self._last_boot_time
        self._last_boot_time = candidate
        return candidate


class FirewallaSystemDiskUsageSensor(_FirewallaSystemHealthSensor):
    """Expose disk usage percentage for one Firewalla box mount point."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, entry: FirewallaConfigEntry, mount: str) -> None:
        """Initialize one router disk usage sensor."""
        self._mount = mount
        super().__init__(
            entry,
            object_id=f"system_disk_usage_{_mount_object_id_slug(mount)}",
            translation_key=TRANS_KEY_ENTITY_SENSOR_SYSTEM_DISK_USAGE,
            purpose_key=TRANS_KEY_PURPOSE_SYSTEM_DISK_USAGE,
        )
        self._attr_translation_placeholders = {TRANS_PLACEHOLDER_MOUNT: mount}

    @property
    def native_value(self) -> int | None:
        """Return the disk usage percentage for this mount point."""
        system_status = self.system_status
        if system_status is None or system_status.disk_usage_percent_by_mount is None:
            return None
        return system_status.disk_usage_percent_by_mount.get(self._mount)


class FirewallaSystemFanSpeedSensor(_FirewallaSystemHealthSensor):
    """Expose cooling fan speed in RPM for the Firewalla box."""

    _attr_native_unit_of_measurement = REVOLUTIONS_PER_MINUTE
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, entry: FirewallaConfigEntry) -> None:
        """Initialize the router fan speed sensor."""
        super().__init__(
            entry,
            object_id="system_fan_speed",
            translation_key=TRANS_KEY_ENTITY_SENSOR_SYSTEM_FAN_SPEED,
            purpose_key=TRANS_KEY_PURPOSE_SYSTEM_FAN_SPEED,
        )

    @property
    def native_value(self) -> int | None:
        """Return the fan speed in RPM, or None when absent/inactive."""
        system_status = self.system_status
        if system_status is None or system_status.fan_speed_rpm is None:
            return None
        return system_status.fan_speed_rpm if system_status.fan_speed_rpm >= 0 else None


class _FirewallaSystemPortSensor(FirewallaEntity, SensorEntity):
    """Shared base for router physical Ethernet port sensors."""

    def __init__(
        self,
        entry: FirewallaConfigEntry,
        port: str,
        *,
        metric: str,
        translation_key: str,
        purpose_key: str,
    ) -> None:
        """Initialize one router physical-port sensor."""
        super().__init__(entry, entry.runtime_data.coordinator)
        self._port = port
        self._purpose_key = purpose_key
        self._attr_translation_key = translation_key
        self._attr_translation_placeholders = {TRANS_PLACEHOLDER_PORT: port}
        self._attr_unique_id = self.integration_manager.build_entity_unique_id(
            object_id=f"port_{port}_{metric}",
            suffix=ENTITY_SUFFIX_SENSOR,
        )

    @property
    def _port_state(self) -> FirewallaSystemPortState | None:
        """Return the current normalized port state."""
        return self.integration_manager.get_system_ports().get(self._port)

    @property
    def available(self) -> bool:
        """Return whether this physical port is present in nicStates."""
        return super().available and self._port_state is not None

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        """Return bounded metadata attributes."""
        return self.build_state_attributes(self._purpose_key)


class FirewallaSystemPortSpeedSensor(_FirewallaSystemPortSensor):
    """Expose negotiated speed in Mbit/s for one router Ethernet port."""

    _attr_device_class = SensorDeviceClass.DATA_RATE
    _attr_native_unit_of_measurement = UnitOfDataRate.MEGABITS_PER_SECOND
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, entry: FirewallaConfigEntry, port: str) -> None:
        """Initialize one router port-speed sensor."""
        super().__init__(
            entry,
            port,
            metric="speed",
            translation_key=TRANS_KEY_ENTITY_SENSOR_SYSTEM_PORT_SPEED,
            purpose_key=TRANS_KEY_PURPOSE_SYSTEM_PORT_SPEED,
        )

    @property
    def native_value(self) -> int | None:
        """Return the port speed in Mbit/s, or None when inactive/unknown."""
        port_state = self._port_state
        return port_state.speed_mbps if port_state is not None else None


class FirewallaSystemPortLinkDropsSensor(_FirewallaSystemPortSensor):
    """Expose cumulative link-drop count for one router Ethernet port."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_state_class = SensorStateClass.TOTAL_INCREASING

    def __init__(self, entry: FirewallaConfigEntry, port: str) -> None:
        """Initialize one router port link-drops sensor."""
        super().__init__(
            entry,
            port,
            metric="link_drops",
            translation_key=TRANS_KEY_ENTITY_SENSOR_SYSTEM_PORT_LINK_DROPS,
            purpose_key=TRANS_KEY_PURPOSE_SYSTEM_PORT_LINK_DROPS,
        )

    @property
    def native_value(self) -> int | None:
        """Return cumulative link drops for this port."""
        port_state = self._port_state
        return port_state.link_drops if port_state is not None else None


class FirewallaSystemPortErrorsSensor(_FirewallaSystemPortSensor):
    """Expose cumulative RX/TX/CRC error total for one router Ethernet port."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_state_class = SensorStateClass.TOTAL_INCREASING

    def __init__(self, entry: FirewallaConfigEntry, port: str) -> None:
        """Initialize one router port-errors sensor."""
        super().__init__(
            entry,
            port,
            metric="errors",
            translation_key=TRANS_KEY_ENTITY_SENSOR_SYSTEM_PORT_ERRORS,
            purpose_key=TRANS_KEY_PURPOSE_SYSTEM_PORT_ERRORS,
        )

    @property
    def native_value(self) -> int | None:
        """Return summed RX, TX, and CRC errors for this port."""
        port_state = self._port_state
        return port_state.errors if port_state is not None else None


class FirewallaWanSpeedTestSensor(FirewallaEntity, SensorEntity):
    """Expose one WAN-scoped speed-test surface."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(
        self,
        entry: FirewallaConfigEntry,
        wan_uuid: str,
        *,
        metric: str,
        translation_key: str,
    ) -> None:
        """Initialize one WAN-scoped speed-test sensor."""
        super().__init__(entry, entry.runtime_data.coordinator)
        self._wan_uuid = wan_uuid
        self._attr_translation_key = translation_key
        self._update_translation_placeholders()
        self._attr_unique_id = self.integration_manager.build_entity_unique_id(
            object_id=f"speed_test_{metric}_{wan_uuid}",
            suffix=ENTITY_SUFFIX_SENSOR,
        )

    @property
    def _speed_test_result(self) -> FirewallaSpeedTestResult | None:
        """Return the latest speed-test result for this WAN."""
        results = self.integration_manager.get_speed_tests(
            wan_uuid=self._wan_uuid,
            limit=1,
        )
        return results[0] if results else None

    def _resolve_wan_name(self) -> str:
        """Return the current user-facing WAN label for this sensor."""
        for wan in self.integration_manager.get_available_wans():
            if wan.uuid == self._wan_uuid:
                return wan.name
        return self._wan_uuid

    def _update_translation_placeholders(self) -> None:
        """Refresh WAN placeholders from the latest runtime inventory."""
        self._attr_translation_placeholders = {
            TRANS_PLACEHOLDER_WAN_NAME: self._resolve_wan_name()
        }
        self.__dict__.pop("name", None)

    def _handle_coordinator_update(self) -> None:
        """Refresh dynamic placeholders before writing updated state."""
        self._update_translation_placeholders()
        super()._handle_coordinator_update()

    @property
    def available(self) -> bool:
        """Return whether the sensor's WAN still exists in the runtime inventory."""
        return super().available and any(
            wan.uuid == self._wan_uuid
            for wan in self.integration_manager.get_available_wans()
        )

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        """Return stable attributes describing the latest WAN speed test."""
        speed_test = self._speed_test_result
        return {
            **self.build_state_attributes(TRANS_KEY_PURPOSE_SPEED_TEST),
            ATTR_SPEED_TEST_TESTED_AT: iso_instant(
                speed_test.tested_at_timestamp if speed_test is not None else None
            ),
            ATTR_SPEED_TEST_TESTED_AT_TIMESTAMP: (
                speed_test.tested_at_timestamp if speed_test is not None else None
            ),
            ATTR_SPEED_TEST_ISP: speed_test.isp if speed_test is not None else None,
            ATTR_SPEED_TEST_PUBLIC_IP: (
                speed_test.public_ip if speed_test is not None else None
            ),
            ATTR_SPEED_TEST_UPLOAD: (
                speed_test.upload_mbps if speed_test is not None else None
            ),
            ATTR_SPEED_TEST_LATENCY: (
                speed_test.latency_ms if speed_test is not None else None
            ),
            ATTR_SPEED_TEST_JITTER: (
                speed_test.jitter_ms if speed_test is not None else None
            ),
            ATTR_SPEED_TEST_PACKET_LOSS: (
                speed_test.packet_loss_percent if speed_test is not None else None
            ),
            ATTR_SPEED_TEST_DOWNLOAD_MBYTES: (
                speed_test.download_megabytes if speed_test is not None else None
            ),
            ATTR_SPEED_TEST_UPLOAD_MBYTES: (
                speed_test.upload_megabytes if speed_test is not None else None
            ),
            ATTR_SPEED_TEST_SERVER_COUNTRY: (
                speed_test.server_country if speed_test is not None else None
            ),
            ATTR_SPEED_TEST_SERVER_HOST: (
                speed_test.server_host if speed_test is not None else None
            ),
            ATTR_SPEED_TEST_SERVER_ID: (
                speed_test.server_id if speed_test is not None else None
            ),
            ATTR_SPEED_TEST_SERVER_LOCATION: (
                speed_test.server_location if speed_test is not None else None
            ),
            ATTR_SPEED_TEST_SERVER_SPONSOR: (
                speed_test.server_sponsor if speed_test is not None else None
            ),
            ATTR_SPEED_TEST_MANUAL: (
                speed_test.manual if speed_test is not None else None
            ),
            ATTR_SPEED_TEST_SUCCESS: (
                speed_test.success if speed_test is not None else None
            ),
            ATTR_SPEED_TEST_VENDOR: (
                speed_test.vendor if speed_test is not None else None
            ),
            ATTR_SPEED_TEST_WAN_NAME: (
                speed_test.wan_name
                if speed_test is not None
                else self._resolve_wan_name()
            ),
            ATTR_SPEED_TEST_WAN_UUID: self._wan_uuid,
        }


class FirewallaWanSpeedTestDownloadSensor(FirewallaWanSpeedTestSensor):
    """Expose the latest WAN-scoped speed-test download result."""

    _attr_device_class = SensorDeviceClass.DATA_RATE
    _attr_native_unit_of_measurement = UnitOfDataRate.MEGABITS_PER_SECOND

    def __init__(self, entry: FirewallaConfigEntry, wan_uuid: str) -> None:
        """Initialize one WAN-scoped download speed-test sensor."""
        super().__init__(
            entry,
            wan_uuid,
            metric="download",
            translation_key=TRANS_KEY_ENTITY_SENSOR_WAN_SPEED_TEST_DOWNLOAD,
        )

    @property
    def native_value(self) -> float | None:
        """Return the latest WAN download speed in Mbps."""
        speed_test = self._speed_test_result
        return speed_test.download_mbps if speed_test is not None else None


class FirewallaWanSpeedTestUploadSensor(FirewallaWanSpeedTestSensor):
    """Expose the latest WAN-scoped speed-test upload result."""

    _attr_device_class = SensorDeviceClass.DATA_RATE
    _attr_native_unit_of_measurement = UnitOfDataRate.MEGABITS_PER_SECOND

    def __init__(self, entry: FirewallaConfigEntry, wan_uuid: str) -> None:
        """Initialize one WAN-scoped upload speed-test sensor."""
        super().__init__(
            entry,
            wan_uuid,
            metric="upload",
            translation_key=TRANS_KEY_ENTITY_SENSOR_WAN_SPEED_TEST_UPLOAD,
        )

    @property
    def native_value(self) -> float | None:
        """Return the latest WAN upload speed in Mbps."""
        speed_test = self._speed_test_result
        return speed_test.upload_mbps if speed_test is not None else None


class FirewallaWanSpeedTestLatencySensor(FirewallaWanSpeedTestSensor):
    """Expose the latest WAN-scoped speed-test latency result."""

    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.MILLISECONDS

    def __init__(self, entry: FirewallaConfigEntry, wan_uuid: str) -> None:
        """Initialize one WAN-scoped latency speed-test sensor."""
        super().__init__(
            entry,
            wan_uuid,
            metric="latency",
            translation_key=TRANS_KEY_ENTITY_SENSOR_WAN_SPEED_TEST_LATENCY,
        )

    @property
    def native_value(self) -> float | None:
        """Return the latest WAN latency in milliseconds."""
        speed_test = self._speed_test_result
        return speed_test.latency_ms if speed_test is not None else None


class FirewallaWanInternetQualitySensor(FirewallaEntity, SensorEntity):
    """Expose one WAN-scoped internet-quality surface."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(
        self,
        entry: FirewallaConfigEntry,
        wan_uuid: str,
        *,
        metric: str,
        translation_key: str,
    ) -> None:
        """Initialize one WAN-scoped internet-quality sensor."""
        super().__init__(entry, entry.runtime_data.coordinator)
        self._wan_uuid = wan_uuid
        self._attr_translation_key = translation_key
        self._update_translation_placeholders()
        self._attr_unique_id = self.integration_manager.build_entity_unique_id(
            object_id=f"internet_quality_{metric}_{wan_uuid}",
            suffix=ENTITY_SUFFIX_SENSOR,
        )

    @property
    def _internet_quality_sample(self) -> FirewallaInternetQualitySample | None:
        """Return the latest internet-quality sample for this WAN."""
        samples = self.integration_manager.get_internet_quality_samples(
            wan_uuid=self._wan_uuid,
            limit=1,
        )
        return samples[0] if samples else None

    def _resolve_wan_name(self) -> str:
        """Return the current user-facing WAN label for this sensor."""
        for wan in self.integration_manager.get_available_wans():
            if wan.uuid == self._wan_uuid:
                return wan.name
        return self._wan_uuid

    def _update_translation_placeholders(self) -> None:
        """Refresh WAN placeholders from the latest runtime inventory."""
        self._attr_translation_placeholders = {
            TRANS_PLACEHOLDER_WAN_NAME: self._resolve_wan_name()
        }
        self.__dict__.pop("name", None)

    def _handle_coordinator_update(self) -> None:
        """Refresh dynamic placeholders before writing updated state."""
        self._update_translation_placeholders()
        super()._handle_coordinator_update()

    @property
    def available(self) -> bool:
        """Return whether the sensor's WAN still exists in the runtime inventory."""
        return super().available and any(
            wan.uuid == self._wan_uuid
            for wan in self.integration_manager.get_available_wans()
        )

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        """Return stable attributes describing the latest internet-quality sample."""
        sample = self._internet_quality_sample
        return {
            **self.build_state_attributes(TRANS_KEY_PURPOSE_INTERNET_QUALITY),
            ATTR_INTERNET_QUALITY_PING_TARGET: (
                sample.target if sample is not None else None
            ),
            ATTR_INTERNET_QUALITY_SAMPLED_AT: iso_instant(
                sample.timestamp if sample is not None else None
            ),
            ATTR_INTERNET_QUALITY_SAMPLED_AT_TIMESTAMP: (
                sample.timestamp if sample is not None else None
            ),
            ATTR_INTERNET_QUALITY_PING_LATENCY: (
                sample.ping_latency_ms if sample is not None else None
            ),
            ATTR_INTERNET_QUALITY_PING_LATENCY_MAX: (
                sample.ping_latency_max_ms if sample is not None else None
            ),
            ATTR_INTERNET_QUALITY_PING_LATENCY_MEDIAN: (
                sample.ping_latency_median_ms if sample is not None else None
            ),
            ATTR_INTERNET_QUALITY_PING_LATENCY_MIN: (
                sample.ping_latency_min_ms if sample is not None else None
            ),
            ATTR_INTERNET_QUALITY_PING_PACKET_LOSS: (
                sample.ping_packet_loss_percent if sample is not None else None
            ),
            ATTR_INTERNET_QUALITY_WAN_NAME: (
                sample.wan_name
                if sample is not None and sample.wan_name is not None
                else self._resolve_wan_name()
            ),
            ATTR_INTERNET_QUALITY_WAN_UUID: self._wan_uuid,
        }


class FirewallaWanInternetQualityLatencySensor(FirewallaWanInternetQualitySensor):
    """Expose the latest WAN-scoped internet-quality ping latency."""

    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.MILLISECONDS

    def __init__(self, entry: FirewallaConfigEntry, wan_uuid: str) -> None:
        """Initialize one WAN-scoped internet-quality latency sensor."""
        super().__init__(
            entry,
            wan_uuid,
            metric="ping_latency",
            translation_key=TRANS_KEY_ENTITY_SENSOR_WAN_INTERNET_QUALITY_LATENCY,
        )

    @property
    def native_value(self) -> float | None:
        """Return the latest WAN ping latency in milliseconds."""
        sample = self._internet_quality_sample
        return sample.ping_latency_ms if sample is not None else None


class FirewallaWanInternetQualityPacketLossSensor(FirewallaWanInternetQualitySensor):
    """Expose the latest WAN-scoped internet-quality ping packet loss."""

    _attr_native_unit_of_measurement = "%"

    def __init__(self, entry: FirewallaConfigEntry, wan_uuid: str) -> None:
        """Initialize one WAN-scoped internet-quality packet-loss sensor."""
        super().__init__(
            entry,
            wan_uuid,
            metric="ping_packet_loss",
            translation_key=TRANS_KEY_ENTITY_SENSOR_WAN_INTERNET_QUALITY_PACKET_LOSS,
        )

    @property
    def native_value(self) -> float | None:
        """Return the latest WAN ping packet loss as a percentage."""
        sample = self._internet_quality_sample
        return sample.ping_packet_loss_percent if sample is not None else None


class _FirewallaWanMonthlySensor(FirewallaEntity, SensorEntity):
    """Shared base for WAN-scoped monthly usage and data-plan sensors."""

    def __init__(
        self,
        entry: FirewallaConfigEntry,
        wan_uuid: str,
        *,
        object_id_suffix: str,
        translation_key: str,
        purpose_key: str,
    ) -> None:
        """Initialize one WAN-scoped monthly usage or data-plan sensor."""
        super().__init__(entry, entry.runtime_data.coordinator)
        self._wan_uuid = wan_uuid
        self._purpose_key = purpose_key
        self._attr_translation_key = translation_key
        self._update_translation_placeholders()
        self._attr_unique_id = self.integration_manager.build_entity_unique_id(
            object_id=f"wan_{wan_uuid}_{object_id_suffix}",
            suffix=ENTITY_SUFFIX_SENSOR,
        )

    @property
    def _usage_summary(self) -> FirewallaWanUsageSummary | None:
        """Return the current-month usage summary for this WAN, if present."""
        summaries = self.integration_manager.get_current_wan_usage_summaries(
            wan_uuid=self._wan_uuid
        )
        return summaries[0] if summaries else None

    @property
    def _data_plan(self) -> FirewallaWanDataPlan | None:
        """Return the enabled data plan for this WAN, if present."""
        return self.integration_manager.get_wan_data_plan(self._wan_uuid)

    def _resolve_wan_name(self) -> str:
        """Return the current user-facing WAN label for this sensor."""
        for wan in self.integration_manager.get_available_wans():
            if wan.uuid == self._wan_uuid:
                return wan.name
        return self._wan_uuid

    def _update_translation_placeholders(self) -> None:
        """Refresh WAN placeholders from the latest runtime inventory."""
        self._attr_translation_placeholders = {
            TRANS_PLACEHOLDER_WAN_NAME: self._resolve_wan_name()
        }
        self.__dict__.pop("name", None)

    def _handle_coordinator_update(self) -> None:
        """Refresh dynamic placeholders before writing updated state."""
        self._update_translation_placeholders()
        super()._handle_coordinator_update()

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        """Return bounded metadata attributes."""
        return self.build_state_attributes(self._purpose_key)


class _FirewallaWanUsageSensor(_FirewallaWanMonthlySensor):
    """Shared base for WAN-scoped monthly data-usage counters."""

    _attr_device_class = SensorDeviceClass.DATA_SIZE
    _attr_native_unit_of_measurement = UnitOfInformation.BYTES
    _attr_state_class = SensorStateClass.TOTAL_INCREASING

    def __init__(
        self,
        entry: FirewallaConfigEntry,
        wan_uuid: str,
        *,
        metric: str,
        translation_key: str,
    ) -> None:
        """Initialize one WAN monthly data-usage sensor."""
        super().__init__(
            entry,
            wan_uuid,
            object_id_suffix=f"usage_{metric}",
            translation_key=translation_key,
            purpose_key=TRANS_KEY_PURPOSE_WAN_USAGE,
        )


class FirewallaWanUsageDownloadSensor(_FirewallaWanUsageSensor):
    """Expose current-month downloaded bytes for one WAN interface."""

    def __init__(self, entry: FirewallaConfigEntry, wan_uuid: str) -> None:
        """Initialize one WAN monthly download usage sensor."""
        super().__init__(
            entry,
            wan_uuid,
            metric="download",
            translation_key=TRANS_KEY_ENTITY_SENSOR_WAN_USAGE_DOWNLOAD,
        )

    @property
    def native_value(self) -> int | None:
        """Return current-month downloaded bytes for this WAN."""
        summary = self._usage_summary
        return summary.download_bytes if summary is not None else None


class FirewallaWanUsageUploadSensor(_FirewallaWanUsageSensor):
    """Expose current-month uploaded bytes for one WAN interface."""

    def __init__(self, entry: FirewallaConfigEntry, wan_uuid: str) -> None:
        """Initialize one WAN monthly upload usage sensor."""
        super().__init__(
            entry,
            wan_uuid,
            metric="upload",
            translation_key=TRANS_KEY_ENTITY_SENSOR_WAN_USAGE_UPLOAD,
        )

    @property
    def native_value(self) -> int | None:
        """Return current-month uploaded bytes for this WAN."""
        summary = self._usage_summary
        return summary.upload_bytes if summary is not None else None


class FirewallaWanUsageTotalSensor(_FirewallaWanUsageSensor):
    """Expose combined current-month data used (download + upload) for one WAN."""

    def __init__(self, entry: FirewallaConfigEntry, wan_uuid: str) -> None:
        """Initialize one WAN monthly total usage sensor."""
        super().__init__(
            entry,
            wan_uuid,
            metric="total",
            translation_key=TRANS_KEY_ENTITY_SENSOR_WAN_USAGE_TOTAL,
        )

    @property
    def native_value(self) -> int | None:
        """Return combined current-month downloaded + uploaded bytes for this WAN."""
        summary = self._usage_summary
        if summary is None or (
            summary.download_bytes is None and summary.upload_bytes is None
        ):
            return None
        return (summary.download_bytes or 0) + (summary.upload_bytes or 0)


class FirewallaWanDataPlanSensor(_FirewallaWanMonthlySensor):
    """Expose configured monthly data-plan cap in bytes for one WAN."""

    _attr_device_class = SensorDeviceClass.DATA_SIZE
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_native_unit_of_measurement = UnitOfInformation.BYTES

    def __init__(self, entry: FirewallaConfigEntry, wan_uuid: str) -> None:
        """Initialize one WAN data-plan limit sensor."""
        super().__init__(
            entry,
            wan_uuid,
            object_id_suffix="data_plan",
            translation_key=TRANS_KEY_ENTITY_SENSOR_WAN_DATA_PLAN,
            purpose_key=TRANS_KEY_PURPOSE_WAN_DATA_PLAN,
        )

    @property
    def native_value(self) -> int | None:
        """Return the configured monthly data-plan limit in bytes."""
        plan = self._data_plan
        return plan.total_bytes if plan is not None else None

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        """Return metadata attributes including the plan reset day of month."""
        plan = self._data_plan
        return {
            **super().extra_state_attributes,
            ATTR_WAN_DATA_PLAN_RESET_DAY: plan.reset_day if plan is not None else None,
        }


class FirewallaWanDataPlanUsedSensor(_FirewallaWanMonthlySensor):
    """Expose percentage of monthly data plan used for one WAN."""

    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, entry: FirewallaConfigEntry, wan_uuid: str) -> None:
        """Initialize one WAN data-plan percentage used sensor."""
        super().__init__(
            entry,
            wan_uuid,
            object_id_suffix="data_plan_used",
            translation_key=TRANS_KEY_ENTITY_SENSOR_WAN_DATA_PLAN_USED,
            purpose_key=TRANS_KEY_PURPOSE_WAN_DATA_PLAN_USED,
        )

    @property
    def native_value(self) -> float | None:
        """Return percentage of monthly data plan used (1 decimal, may exceed 100)."""
        plan = self._data_plan
        summary = self._usage_summary
        if (
            plan is None
            or plan.total_bytes <= 0
            or summary is None
            or (summary.download_bytes is None and summary.upload_bytes is None)
        ):
            return None
        used_bytes = (summary.download_bytes or 0) + (summary.upload_bytes or 0)
        return round((used_bytes / plan.total_bytes) * 100, 1)


class FirewallaWatchedUserTodayUsageSensor(FirewallaEntity, SensorEntity):
    """Expose today's total usage for one selected watched user."""

    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES
    _attr_translation_key = TRANS_KEY_ENTITY_SENSOR_WATCHED_USER_TODAY_USAGE

    def __init__(self, entry: FirewallaConfigEntry, user_id: str) -> None:
        """Initialize one watched-user today-usage sensor."""
        super().__init__(entry, entry.runtime_data.coordinator)
        self._user_id = user_id
        self._update_translation_placeholders()
        self._attr_unique_id = self.integration_manager.build_entity_unique_id(
            object_id=user_id,
            suffix=ENTITY_SUFFIX_SENSOR,
        )

    @property
    def _watched_user(self) -> FirewallaWatchedUser | None:
        """Return the current watched-user view."""
        return self.get_watched_user(self._user_id)

    def _update_translation_placeholders(self) -> None:
        """Refresh name placeholders from the latest watched-user view."""
        watched_user = self._watched_user
        self._attr_translation_placeholders = {
            "user_name": (
                watched_user.name if watched_user is not None else self._user_id
            )
        }
        self.__dict__.pop("name", None)

    def _handle_coordinator_update(self) -> None:
        """Refresh dynamic placeholders before writing updated state."""
        self._update_translation_placeholders()
        super()._handle_coordinator_update()

    @property
    def available(self) -> bool:
        """Return whether the selected watched user is present in the runtime."""
        return super().available and self._watched_user is not None

    @property
    def native_value(self) -> int | None:
        """Return today's total usage minutes for the watched user."""
        watched_user = self._watched_user
        return watched_user.total_minutes_today if watched_user is not None else None

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        """Return bounded watched-user metadata attributes."""
        watched_user = self._watched_user
        return {
            **self.build_state_attributes(TRANS_KEY_PURPOSE_WATCHED_USER_USAGE),
            ATTR_WATCHED_USER_ASSOCIATED_HOST_GROUP: (
                watched_user.affiliated_group_name if watched_user is not None else None
            ),
            ATTR_WATCHED_USER_ASSOCIATED_HOSTS: (
                list(watched_user.associated_host_names)
                if watched_user is not None
                else None
            ),
            ATTR_WATCHED_USER_ASSOCIATED_HOST_COUNT: (
                len(watched_user.associated_host_names)
                if watched_user is not None
                else None
            ),
            ATTR_WATCHED_USER_UNIQUE_USAGE_TODAY: (
                watched_user.unique_minutes_today if watched_user is not None else None
            ),
            ATTR_WATCHED_USER_APP_USAGE_BY_APP: (
                {
                    usage.app_id: usage.total_minutes
                    for usage in watched_user.app_usage_today
                    if usage.total_minutes > 0
                }
                if watched_user is not None
                else None
            ),
            ATTR_WATCHED_USER_LAST_ACTIVE: iso_instant(
                watched_user.last_active if watched_user is not None else None
            ),
            ATTR_WATCHED_USER_LAST_ACTIVE_TIMESTAMP: (
                watched_user.last_active if watched_user is not None else None
            ),
        }


class _FirewallaAccessPointSensor(FirewallaEntity, SensorEntity):
    """Shared base for AP7 access-point sensors."""

    def __init__(
        self,
        entry: FirewallaConfigEntry,
        asset_id: str,
        *,
        object_id_suffix: str,
        translation_key: str,
        purpose_key: str,
    ) -> None:
        """Initialize one access-point sensor."""
        super().__init__(entry, entry.runtime_data.coordinator)
        self._asset_id = asset_id
        self._purpose_key = purpose_key
        self._attr_translation_key = translation_key
        self._attr_unique_id = self.integration_manager.build_entity_unique_id(
            object_id=f"ap_{asset_id}_{object_id_suffix}",
            suffix=ENTITY_SUFFIX_SENSOR,
        )

    @property
    def _ap(self) -> FirewallaAccessPoint | None:
        """Return the configured access-point view for this sensor."""
        return self.wireless_manager.get_access_point(self._asset_id)

    @property
    def _ap_live(self) -> FirewallaAccessPointLive | None:
        """Return the live access-point view for this sensor."""
        return self.wireless_manager.get_access_point_live(self._asset_id)

    @property
    def device_info(self) -> DeviceInfo:
        """Return the access-point device information for this sensor."""
        ap = self._ap
        return DeviceInfo(
            identifiers={
                self.integration_manager.build_ap_device_identifier(self._asset_id)
            },
            manufacturer=MANUFACTURER,
            model=ap.model if ap is not None else None,
            name=ap.name if ap is not None else None,
            serial_number=self._asset_id,
        )

    @property
    def available(self) -> bool:
        """Return whether the access point is present in the runtime payload."""
        return super().available and self._ap is not None

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        """Return bounded metadata attributes."""
        return self.build_state_attributes(self._purpose_key)


class _FirewallaAccessPointLiveSensor(_FirewallaAccessPointSensor):
    """Shared base for AP7 sensors that require live asset data."""

    @property
    def available(self) -> bool:
        """Return whether the AP and its live data are present."""
        return super().available and self._ap_live is not None


class _FirewallaAccessPointBandMixin:
    """Mixin for per-band AP7 sensors."""

    _band: str

    @staticmethod
    def _band_placeholders(band: str) -> dict[str, str]:
        """Return translation placeholders for one band."""
        return {TRANS_PLACEHOLDER_BAND: _format_band_label(band)}


class FirewallaAccessPointClientsSensor(_FirewallaAccessPointSensor):
    """Expose total connected clients for one AP7 access point."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, entry: FirewallaConfigEntry, asset_id: str) -> None:
        """Initialize the AP total clients sensor."""
        super().__init__(
            entry,
            asset_id,
            object_id_suffix="clients",
            translation_key=TRANS_KEY_ENTITY_SENSOR_AP_CLIENTS,
            purpose_key=TRANS_KEY_PURPOSE_AP_CLIENTS,
        )

    @property
    def native_value(self) -> int | None:
        """Return the AP client count, or None when unknown."""
        ap = self._ap
        return ap.client_count if ap is not None else None


class FirewallaAccessPointBandClientsSensor(
    _FirewallaAccessPointSensor, _FirewallaAccessPointBandMixin
):
    """Expose per-band connected clients for one AP7 access point."""

    _attr_entity_registry_enabled_default = False
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, entry: FirewallaConfigEntry, asset_id: str, band: str) -> None:
        """Initialize one AP per-band clients sensor."""
        self._band = band
        super().__init__(
            entry,
            asset_id,
            object_id_suffix=f"clients_{band}",
            translation_key=TRANS_KEY_ENTITY_SENSOR_AP_CLIENTS_BAND,
            purpose_key=TRANS_KEY_PURPOSE_AP_CLIENTS,
        )
        self._attr_translation_placeholders = self._band_placeholders(band)

    @property
    def native_value(self) -> int | None:
        """Return the per-band client count from staInfo, or None when unknown."""
        return self.wireless_manager.get_ap_band_client_count(
            self._asset_id, self._band
        )


class _FirewallaAccessPointBandLiveSensor(
    _FirewallaAccessPointLiveSensor, _FirewallaAccessPointBandMixin
):
    """Shared base for per-band live AP7 sensors."""

    def __init__(
        self,
        entry: FirewallaConfigEntry,
        asset_id: str,
        band: str,
        *,
        metric: str,
        translation_key: str,
        purpose_key: str,
    ) -> None:
        """Initialize one per-band live access-point sensor."""
        self._band = band
        super().__init__(
            entry,
            asset_id,
            object_id_suffix=f"{metric}_{band}",
            translation_key=translation_key,
            purpose_key=purpose_key,
        )
        self._attr_translation_placeholders = self._band_placeholders(band)

    @property
    def available(self) -> bool:
        """Return whether the AP, live data, and band are present."""
        live = self._ap_live
        return super().available and live is not None and self._band in live.bands


class FirewallaAccessPointChannelUtilizationSensor(_FirewallaAccessPointBandLiveSensor):
    """Expose channel utilization percentage for one AP7 band."""

    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, entry: FirewallaConfigEntry, asset_id: str, band: str) -> None:
        """Initialize one AP per-band channel utilization sensor."""
        super().__init__(
            entry,
            asset_id,
            band,
            metric="channel_utilization",
            translation_key=TRANS_KEY_ENTITY_SENSOR_AP_CHANNEL_UTILIZATION,
            purpose_key=TRANS_KEY_PURPOSE_AP_CHANNEL_UTILIZATION,
        )

    @property
    def native_value(self) -> int | None:
        """Return the raw channel utilization percentage for this band."""
        live = self._ap_live
        return live.utilization_by_band.get(self._band) if live is not None else None


class FirewallaAccessPointRadioTemperatureSensor(_FirewallaAccessPointBandLiveSensor):
    """Expose radio temperature for one AP7 band."""

    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, entry: FirewallaConfigEntry, asset_id: str, band: str) -> None:
        """Initialize one AP per-band radio temperature sensor."""
        super().__init__(
            entry,
            asset_id,
            band,
            metric="radio_temperature",
            translation_key=TRANS_KEY_ENTITY_SENSOR_AP_RADIO_TEMPERATURE,
            purpose_key=TRANS_KEY_PURPOSE_AP_RADIO_TEMPERATURE,
        )

    @property
    def native_value(self) -> int | None:
        """Return the radio temperature in Celsius for this band."""
        live = self._ap_live
        return live.temperature_by_band.get(self._band) if live is not None else None


class FirewallaAccessPointCpuUsageSensor(_FirewallaAccessPointLiveSensor):
    """Expose CPU usage percentage for one AP7 access point."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, entry: FirewallaConfigEntry, asset_id: str) -> None:
        """Initialize the AP CPU usage sensor."""
        super().__init__(
            entry,
            asset_id,
            object_id_suffix="cpu_usage",
            translation_key=TRANS_KEY_ENTITY_SENSOR_AP_CPU_USAGE,
            purpose_key=TRANS_KEY_PURPOSE_AP_CPU_USAGE,
        )

    @property
    def native_value(self) -> float | None:
        """Return the AP CPU usage percentage."""
        live = self._ap_live
        return live.cpu_percent if live is not None else None


class FirewallaAccessPointFreeMemorySensor(_FirewallaAccessPointLiveSensor):
    """Expose free memory percentage for one AP7 access point."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, entry: FirewallaConfigEntry, asset_id: str) -> None:
        """Initialize the AP free memory sensor."""
        super().__init__(
            entry,
            asset_id,
            object_id_suffix="free_memory",
            translation_key=TRANS_KEY_ENTITY_SENSOR_AP_FREE_MEMORY,
            purpose_key=TRANS_KEY_PURPOSE_AP_FREE_MEMORY,
        )

    @property
    def native_value(self) -> float | None:
        """Return the AP free memory percentage."""
        live = self._ap_live
        return live.free_memory_percent if live is not None else None


class FirewallaAccessPointUptimeSensor(_FirewallaAccessPointLiveSensor):
    """Expose boot timestamp for one AP7 access point."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, entry: FirewallaConfigEntry, asset_id: str) -> None:
        """Initialize the AP uptime timestamp sensor."""
        super().__init__(
            entry,
            asset_id,
            object_id_suffix="uptime",
            translation_key=TRANS_KEY_ENTITY_SENSOR_AP_UPTIME,
            purpose_key=TRANS_KEY_PURPOSE_AP_UPTIME,
        )

    @property
    def native_value(self) -> datetime | None:
        """Return the AP boot timestamp."""
        live = self._ap_live
        return live.boot_time if live is not None else None


class FirewallaAccessPointLastFirmwareUpdateSensor(_FirewallaAccessPointLiveSensor):
    """Expose last firmware update timestamp for one AP7 access point."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, entry: FirewallaConfigEntry, asset_id: str) -> None:
        """Initialize the AP last-firmware-update timestamp sensor."""
        super().__init__(
            entry,
            asset_id,
            object_id_suffix="last_firmware_update",
            translation_key=TRANS_KEY_ENTITY_SENSOR_AP_LAST_FIRMWARE_UPDATE,
            purpose_key=TRANS_KEY_PURPOSE_AP_LAST_FIRMWARE_UPDATE,
        )

    @property
    def native_value(self) -> datetime | None:
        """Return UTC timestamp of the AP's last firmware update."""
        live = self._ap_live
        return live.last_firmware_update if live is not None else None


class FirewallaAccessPointLastConfigAppliedSensor(_FirewallaAccessPointLiveSensor):
    """Expose last config applied timestamp for one AP7 access point."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, entry: FirewallaConfigEntry, asset_id: str) -> None:
        """Initialize the AP last-config-applied timestamp sensor."""
        super().__init__(
            entry,
            asset_id,
            object_id_suffix="last_config_applied",
            translation_key=TRANS_KEY_ENTITY_SENSOR_AP_LAST_CONFIG_APPLIED,
            purpose_key=TRANS_KEY_PURPOSE_AP_LAST_CONFIG_APPLIED,
        )

    @property
    def native_value(self) -> datetime | None:
        """Return UTC timestamp of the AP's last applied config."""
        live = self._ap_live
        return live.last_config_applied if live is not None else None


class FirewallaAccessPointLatencySensor(_FirewallaAccessPointLiveSensor):
    """Expose latency to the Firewalla box for one AP7 access point."""

    _attr_device_class = SensorDeviceClass.DURATION
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_native_unit_of_measurement = UnitOfTime.MILLISECONDS
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, entry: FirewallaConfigEntry, asset_id: str) -> None:
        """Initialize the AP latency sensor."""
        super().__init__(
            entry,
            asset_id,
            object_id_suffix="latency",
            translation_key=TRANS_KEY_ENTITY_SENSOR_AP_LATENCY,
            purpose_key=TRANS_KEY_PURPOSE_AP_LATENCY,
        )

    @property
    def native_value(self) -> float | None:
        """Return the AP latency to the Firewalla box in milliseconds."""
        live = self._ap_live
        return live.latency_ms if live is not None else None


class FirewallaAccessPointUplinkMacSensor(_FirewallaAccessPointLiveSensor):
    """Expose the LLDP neighbor MAC on the active uplink for one AP7 access point."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, entry: FirewallaConfigEntry, asset_id: str) -> None:
        """Initialize the AP uplink MAC sensor."""
        super().__init__(
            entry,
            asset_id,
            object_id_suffix="uplink_mac",
            translation_key=TRANS_KEY_ENTITY_SENSOR_AP_UPLINK_MAC,
            purpose_key=TRANS_KEY_PURPOSE_AP_UPLINK_MAC,
        )

    @property
    def native_value(self) -> str | None:
        """Return the formatted neighbor MAC on the active uplink, or None."""
        live = self._ap_live
        return live.uplink_mac if live is not None else None


class FirewallaAccessPointUplinkSpeedSensor(_FirewallaAccessPointLiveSensor):
    """Expose connected uplink link speed for one AP7 access point."""

    _attr_device_class = SensorDeviceClass.DATA_RATE
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_native_unit_of_measurement = UnitOfDataRate.MEGABITS_PER_SECOND
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, entry: FirewallaConfigEntry, asset_id: str) -> None:
        """Initialize the AP uplink speed sensor."""
        super().__init__(
            entry,
            asset_id,
            object_id_suffix="uplink_speed",
            translation_key=TRANS_KEY_ENTITY_SENSOR_AP_UPLINK_SPEED,
            purpose_key=TRANS_KEY_PURPOSE_AP_UPLINK_SPEED,
        )

    @property
    def native_value(self) -> int | None:
        """Return the AP uplink speed in Mbps."""
        live = self._ap_live
        return live.uplink_speed_mbps if live is not None else None


class _FirewallaAccessPointPortSensor(_FirewallaAccessPointLiveSensor):
    """Shared base for per-port AP7 Ethernet sensors."""

    def __init__(
        self,
        entry: FirewallaConfigEntry,
        asset_id: str,
        port: str,
        *,
        metric: str,
        translation_key: str,
        purpose_key: str,
    ) -> None:
        """Initialize one AP Ethernet port sensor."""
        self._port = port
        super().__init__(
            entry,
            asset_id,
            object_id_suffix=f"port_{port}_{metric}",
            translation_key=translation_key,
            purpose_key=purpose_key,
        )
        self._attr_translation_placeholders = {TRANS_PLACEHOLDER_PORT: port}

    @property
    def _port_live(self) -> FirewallaAccessPointPortLive | None:
        """Return the current live port view for this AP port."""
        live = self._ap_live
        return live.ports.get(self._port) if live is not None else None

    @property
    def available(self) -> bool:
        """Return whether the AP, live data, and port are present."""
        return super().available and self._port_live is not None


class FirewallaAccessPointPortSpeedSensor(_FirewallaAccessPointPortSensor):
    """Expose negotiated link speed in Mbit/s for one AP7 Ethernet port."""

    _attr_device_class = SensorDeviceClass.DATA_RATE
    _attr_native_unit_of_measurement = UnitOfDataRate.MEGABITS_PER_SECOND
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, entry: FirewallaConfigEntry, asset_id: str, port: str) -> None:
        """Initialize one AP Ethernet port speed sensor."""
        super().__init__(
            entry,
            asset_id,
            port,
            metric="speed",
            translation_key=TRANS_KEY_ENTITY_SENSOR_AP_PORT_SPEED,
            purpose_key=TRANS_KEY_PURPOSE_AP_PORT_SPEED,
        )

    @property
    def native_value(self) -> int | None:
        """Return the port link speed in Mbit/s, or None when absent."""
        port_live = self._port_live
        return port_live.link_speed_mbps if port_live is not None else None


class FirewallaAccessPointPortTransmittedSensor(_FirewallaAccessPointPortSensor):
    """Expose cumulative transmitted bytes for one AP7 Ethernet port."""

    _attr_device_class = SensorDeviceClass.DATA_SIZE
    _attr_native_unit_of_measurement = UnitOfInformation.BYTES
    _attr_state_class = SensorStateClass.TOTAL_INCREASING

    def __init__(self, entry: FirewallaConfigEntry, asset_id: str, port: str) -> None:
        """Initialize one AP Ethernet port transmitted-bytes sensor."""
        super().__init__(
            entry,
            asset_id,
            port,
            metric="tx_bytes",
            translation_key=TRANS_KEY_ENTITY_SENSOR_AP_PORT_TX_BYTES,
            purpose_key=TRANS_KEY_PURPOSE_AP_PORT_TRAFFIC,
        )

    @property
    def native_value(self) -> int | None:
        """Return transmitted bytes for this AP Ethernet port."""
        port_live = self._port_live
        return port_live.tx_bytes if port_live is not None else None


class FirewallaAccessPointPortReceivedSensor(_FirewallaAccessPointPortSensor):
    """Expose cumulative received bytes for one AP7 Ethernet port."""

    _attr_device_class = SensorDeviceClass.DATA_SIZE
    _attr_native_unit_of_measurement = UnitOfInformation.BYTES
    _attr_state_class = SensorStateClass.TOTAL_INCREASING

    def __init__(self, entry: FirewallaConfigEntry, asset_id: str, port: str) -> None:
        """Initialize one AP Ethernet port received-bytes sensor."""
        super().__init__(
            entry,
            asset_id,
            port,
            metric="rx_bytes",
            translation_key=TRANS_KEY_ENTITY_SENSOR_AP_PORT_RX_BYTES,
            purpose_key=TRANS_KEY_PURPOSE_AP_PORT_TRAFFIC,
        )

    @property
    def native_value(self) -> int | None:
        """Return received bytes for this AP Ethernet port."""
        port_live = self._port_live
        return port_live.rx_bytes if port_live is not None else None


class _FirewallaSwitchSensor(FirewallaEntity, SensorEntity):
    """Shared base for Firewalla switch sensors."""

    def __init__(
        self,
        entry: FirewallaConfigEntry,
        asset_id: str,
        *,
        object_id_suffix: str,
        translation_key: str,
        purpose_key: str,
    ) -> None:
        """Initialize one switch sensor."""
        super().__init__(entry, entry.runtime_data.coordinator)
        self._asset_id = asset_id
        self._purpose_key = purpose_key
        self._attr_translation_key = translation_key
        self._attr_unique_id = self.integration_manager.build_entity_unique_id(
            object_id=f"switch_{asset_id}_{object_id_suffix}",
            suffix=ENTITY_SUFFIX_SENSOR,
        )

    @property
    def _ap(self) -> FirewallaAccessPoint | None:
        """Return the configured switch view for this sensor."""
        return self.wireless_manager.get_access_point(self._asset_id)

    @property
    def _switch_live(self) -> FirewallaSwitchLive | None:
        """Return the live switch view for this sensor."""
        return self.wireless_manager.get_switch_live(self._asset_id)

    @property
    def device_info(self) -> DeviceInfo:
        """Return the switch device information for this sensor."""
        ap = self._ap
        return DeviceInfo(
            identifiers={
                self.integration_manager.build_ap_device_identifier(self._asset_id)
            },
            manufacturer=MANUFACTURER,
            model=ap.model if ap is not None else None,
            name=ap.name if ap is not None else None,
            serial_number=self._asset_id,
        )

    @property
    def available(self) -> bool:
        """Return whether the switch is present in the runtime payload."""
        return super().available and self._ap is not None

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        """Return bounded metadata attributes."""
        return self.build_state_attributes(self._purpose_key)


class _FirewallaSwitchLiveSensor(_FirewallaSwitchSensor):
    """Shared base for switch sensors that require live switch data."""

    @property
    def available(self) -> bool:
        """Return whether the switch and its live data are present."""
        return super().available and self._switch_live is not None


class FirewallaSwitchCpuUsageSensor(_FirewallaSwitchLiveSensor):
    """Expose CPU usage percentage for one Firewalla switch."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, entry: FirewallaConfigEntry, asset_id: str) -> None:
        """Initialize the switch CPU usage sensor."""
        super().__init__(
            entry,
            asset_id,
            object_id_suffix="cpu_usage",
            translation_key=TRANS_KEY_ENTITY_SENSOR_SWITCH_CPU_USAGE,
            purpose_key=TRANS_KEY_PURPOSE_SWITCH_CPU_USAGE,
        )

    @property
    def native_value(self) -> float | None:
        """Return the switch CPU usage percentage."""
        live = self._switch_live
        return live.cpu_percent if live is not None else None


class FirewallaSwitchFreeMemorySensor(_FirewallaSwitchLiveSensor):
    """Expose free memory percentage for one Firewalla switch."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, entry: FirewallaConfigEntry, asset_id: str) -> None:
        """Initialize the switch free memory sensor."""
        super().__init__(
            entry,
            asset_id,
            object_id_suffix="free_memory",
            translation_key=TRANS_KEY_ENTITY_SENSOR_SWITCH_FREE_MEMORY,
            purpose_key=TRANS_KEY_PURPOSE_SWITCH_FREE_MEMORY,
        )

    @property
    def native_value(self) -> float | None:
        """Return the switch free memory percentage."""
        live = self._switch_live
        return live.free_memory_percent if live is not None else None


class _FirewallaSwitchPortSensor(_FirewallaSwitchLiveSensor):
    """Shared base for per-port Firewalla switch sensors."""

    def __init__(
        self,
        entry: FirewallaConfigEntry,
        asset_id: str,
        port: str,
        *,
        metric: str,
        translation_key: str,
        purpose_key: str,
    ) -> None:
        """Initialize one switch Ethernet port sensor."""
        self._port = port
        super().__init__(
            entry,
            asset_id,
            object_id_suffix=f"port_{port}_{metric}",
            translation_key=translation_key,
            purpose_key=purpose_key,
        )
        self._attr_translation_placeholders = {TRANS_PLACEHOLDER_PORT: port}

    @property
    def _port_live(self) -> FirewallaSwitchPortLive | None:
        """Return the current live port view for this switch port."""
        live = self._switch_live
        return live.ports.get(self._port) if live is not None else None

    @property
    def available(self) -> bool:
        """Return whether the switch, live data, and port are present."""
        return super().available and self._port_live is not None


class FirewallaSwitchPortSpeedSensor(_FirewallaSwitchPortSensor):
    """Expose negotiated link speed in Mbit/s for one Firewalla switch port."""

    _attr_device_class = SensorDeviceClass.DATA_RATE
    _attr_native_unit_of_measurement = UnitOfDataRate.MEGABITS_PER_SECOND
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, entry: FirewallaConfigEntry, asset_id: str, port: str) -> None:
        """Initialize one switch Ethernet port speed sensor."""
        super().__init__(
            entry,
            asset_id,
            port,
            metric="speed",
            translation_key=TRANS_KEY_ENTITY_SENSOR_SWITCH_PORT_SPEED,
            purpose_key=TRANS_KEY_PURPOSE_SWITCH_PORT_SPEED,
        )

    @property
    def native_value(self) -> int | None:
        """Return the port link speed in Mbit/s, or None when absent."""
        port_live = self._port_live
        return port_live.link_speed_mbps if port_live is not None else None


class FirewallaAccessPointActiveConnectionsSensor(_FirewallaAccessPointLiveSensor):
    """Expose active hardware-offloaded connection count for one AP7 access point."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, entry: FirewallaConfigEntry, asset_id: str) -> None:
        """Initialize the AP active connections sensor."""
        super().__init__(
            entry,
            asset_id,
            object_id_suffix="active_connections",
            translation_key=TRANS_KEY_ENTITY_SENSOR_AP_ACTIVE_CONNECTIONS,
            purpose_key=TRANS_KEY_PURPOSE_AP_ACTIVE_CONNECTIONS,
        )

    @property
    def native_value(self) -> int | None:
        """Return active connection count from ecmConnCount."""
        live = self._ap_live
        return live.ecm_conn_count if live is not None else None


class FirewallaAccessPointLoadAverageSensor(_FirewallaAccessPointLiveSensor):
    """Expose 1-minute load average for one AP7 access point."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, entry: FirewallaConfigEntry, asset_id: str) -> None:
        """Initialize the AP load average sensor."""
        super().__init__(
            entry,
            asset_id,
            object_id_suffix="load_average",
            translation_key=TRANS_KEY_ENTITY_SENSOR_AP_LOAD_AVERAGE,
            purpose_key=TRANS_KEY_PURPOSE_AP_LOAD_AVERAGE,
        )

    @property
    def native_value(self) -> float | None:
        """Return the 1-minute load average."""
        live = self._ap_live
        return live.load_1m if live is not None else None

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        """Return bounded metadata attributes including 5m and 15m load averages."""
        live = self._ap_live
        return {
            **self.build_state_attributes(self._purpose_key),
            ATTR_AP_LOAD_5M: live.load_5m if live is not None else None,
            ATTR_AP_LOAD_15M: live.load_15m if live is not None else None,
        }


class FirewallaAccessPointFreeStorageSensor(_FirewallaAccessPointLiveSensor):
    """Expose free overlayfs storage percentage for one AP7 access point."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, entry: FirewallaConfigEntry, asset_id: str) -> None:
        """Initialize the AP free storage sensor."""
        super().__init__(
            entry,
            asset_id,
            object_id_suffix="free_storage",
            translation_key=TRANS_KEY_ENTITY_SENSOR_AP_FREE_STORAGE,
            purpose_key=TRANS_KEY_PURPOSE_AP_FREE_STORAGE,
        )

    @property
    def native_value(self) -> float | None:
        """Return free storage percentage from freeOverlayfs."""
        live = self._ap_live
        return live.free_storage_percent if live is not None else None


class _FirewallaSsidSensor(FirewallaEntity, SensorEntity):
    """Shared base for disabled-by-default per-SSID sensors."""

    _attr_entity_registry_enabled_default = False

    def __init__(
        self,
        entry: FirewallaConfigEntry,
        profile_uuid: str,
        *,
        metric: str,
        translation_key: str,
        purpose_key: str,
    ) -> None:
        """Initialize one SSID sensor."""
        super().__init__(entry, entry.runtime_data.coordinator)
        self._profile_uuid = profile_uuid
        self._purpose_key = purpose_key
        self._attr_translation_key = translation_key
        self._update_translation_placeholders()
        self._attr_unique_id = self.integration_manager.build_entity_unique_id(
            object_id=f"ssid_{profile_uuid}_{metric}",
            suffix=ENTITY_SUFFIX_SENSOR,
        )

    @property
    def _profile(self) -> FirewallaSsidProfile | None:
        """Return the current SSID profile view for this sensor."""
        return self.wireless_manager.resolve_ssid_profile(self._profile_uuid)

    def _update_translation_placeholders(self) -> None:
        """Refresh name placeholders from the latest SSID profile view."""
        profile = self._profile
        self._attr_translation_placeholders = {
            TRANS_PLACEHOLDER_SSID_NAME: (
                profile.display_name if profile is not None else self._profile_uuid
            )
        }
        self.__dict__.pop("name", None)

    def _handle_coordinator_update(self) -> None:
        """Refresh dynamic placeholders before writing updated state."""
        self._update_translation_placeholders()
        super()._handle_coordinator_update()

    @property
    def available(self) -> bool:
        """Return whether the SSID profile is present in the runtime payload."""
        return super().available and self._profile is not None

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        """Return bounded metadata attributes."""
        return self.build_state_attributes(self._purpose_key)


class FirewallaSsidClientsSensor(_FirewallaSsidSensor):
    """Expose connected wireless clients for one SSID across all APs."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, entry: FirewallaConfigEntry, profile_uuid: str) -> None:
        """Initialize one SSID client-count sensor."""
        super().__init__(
            entry,
            profile_uuid,
            metric="clients",
            translation_key=TRANS_KEY_ENTITY_SENSOR_SSID_CLIENTS,
            purpose_key=TRANS_KEY_PURPOSE_SSID_CLIENTS,
        )

    @property
    def native_value(self) -> int | None:
        """Return the staInfo client count for this SSID, or None when unknown."""
        profile = self._profile
        if profile is None or profile.ssid is None:
            return None
        return self.wireless_manager.get_ssid_client_count(profile.ssid)


class _FirewallaSsidBandTrafficSensor(_FirewallaSsidSensor):
    """Shared base for per-SSID, per-band AP traffic sensors."""

    _attr_device_class = SensorDeviceClass.DATA_SIZE
    _attr_native_unit_of_measurement = UnitOfInformation.BYTES
    _attr_state_class = SensorStateClass.TOTAL_INCREASING

    def __init__(
        self,
        entry: FirewallaConfigEntry,
        profile_uuid: str,
        band: str,
        *,
        direction_metric: str,
        translation_key: str,
    ) -> None:
        """Initialize one per-band SSID traffic sensor."""
        self._band = band
        super().__init__(
            entry,
            profile_uuid,
            metric=f"{band}_{direction_metric}",
            translation_key=translation_key,
            purpose_key=TRANS_KEY_PURPOSE_SSID_TRAFFIC,
        )
        profile = self._profile
        self._attr_entity_registry_enabled_default = (
            profile is not None
            and profile.ssid is not None
            and self.wireless_manager.has_ssid_band_interface(profile.ssid, band)
        )

    def _update_translation_placeholders(self) -> None:
        """Refresh name placeholders from the latest SSID profile view and band."""
        profile = self._profile
        self._attr_translation_placeholders = {
            TRANS_PLACEHOLDER_SSID_NAME: (
                profile.display_name if profile is not None else self._profile_uuid
            ),
            TRANS_PLACEHOLDER_BAND: _format_band_label(self._band),
        }
        self.__dict__.pop("name", None)


class FirewallaSsidBandTransmittedSensor(_FirewallaSsidBandTrafficSensor):
    """Expose AP-side transmitted bytes for one SSID and band across AP interfaces."""

    def __init__(
        self, entry: FirewallaConfigEntry, profile_uuid: str, band: str
    ) -> None:
        """Initialize one SSID per-band transmitted-bytes sensor."""
        super().__init__(
            entry,
            profile_uuid,
            band,
            direction_metric="tx_bytes",
            translation_key=TRANS_KEY_ENTITY_SENSOR_SSID_BAND_TX_BYTES,
        )

    @property
    def native_value(self) -> int | None:
        """Return summed AP txBytes for this SSID and band, or None when unavailable."""
        profile = self._profile
        if profile is None or profile.ssid is None:
            return None
        return self.wireless_manager.get_ssid_band_tx_bytes(profile.ssid, self._band)


class FirewallaSsidBandReceivedSensor(_FirewallaSsidBandTrafficSensor):
    """Expose AP-side received bytes for one SSID and band across AP interfaces."""

    def __init__(
        self, entry: FirewallaConfigEntry, profile_uuid: str, band: str
    ) -> None:
        """Initialize one SSID per-band received-bytes sensor."""
        super().__init__(
            entry,
            profile_uuid,
            band,
            direction_metric="rx_bytes",
            translation_key=TRANS_KEY_ENTITY_SENSOR_SSID_BAND_RX_BYTES,
        )

    @property
    def native_value(self) -> int | None:
        """Return summed AP rxBytes for this SSID and band, or None when unavailable."""
        profile = self._profile
        if profile is None or profile.ssid is None:
            return None
        return self.wireless_manager.get_ssid_band_rx_bytes(profile.ssid, self._band)
