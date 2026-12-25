"""Tests for FirewallaWirelessManager switchInfo live parsing (2.13.0, #22)."""

from __future__ import annotations

from typing import Any, cast
from unittest.mock import Mock

from custom_components.firewalla_local.api import FirewallaApiClient
from custom_components.firewalla_local.coordinator import (
    FirewallaConfigEntry,
    FirewallaDataUpdateCoordinator,
)
from custom_components.firewalla_local.managers.wireless_manager import (
    FirewallaWirelessManager,
)

_SWITCH_MAC = "02:00:00:00:03:01"
_AP_MAC = "02:00:00:00:03:02"
_UNKNOWN_MAC = "02:00:00:00:09:09"


def _make_manager() -> FirewallaWirelessManager:
    """Build a standalone FirewallaWirelessManager with stubbed dependencies."""
    coordinator = Mock(spec=FirewallaDataUpdateCoordinator)
    entry = Mock(spec=FirewallaConfigEntry)
    client = Mock(spec=FirewallaApiClient)
    return FirewallaWirelessManager(
        coordinator=cast(FirewallaDataUpdateCoordinator, coordinator),
        entry=cast(FirewallaConfigEntry, entry),
        client=cast(FirewallaApiClient, client),
    )


def _cpu_util(
    usr: int = 100,
    nice: int = 10,
    sys: int = 50,
    iowait: int = 20,
    irq: int = 5,
    soft: int = 5,
    steal: int = 0,
    guest: int = 0,
    idle: int = 810,
) -> dict[str, int]:
    """Build a cpuUtil counter mapping."""
    return {
        "usr": usr,
        "nice": nice,
        "sys": sys,
        "iowait": iowait,
        "irq": irq,
        "soft": soft,
        "steal": steal,
        "guest": guest,
        "idle": idle,
    }


def _switch_record(**overrides: Any) -> dict[str, Any]:
    """Build a well-formed switchInfo record for the test switch."""
    record: dict[str, Any] = {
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
            "fanStatus": "none",
            "temperature": 0,
            "cpuUtil": _cpu_util(),
            "memUtil": {"total": 512, "used": 384, "free": 128},
        },
        "ports": [
            {"port": "1", "linkUp": True, "linkSpeed": 2500},
            {"port": "2", "linkUp": True, "linkSpeed": 1000},
            {"port": "3", "linkUp": False},
        ],
    }
    record.update(overrides)
    return record


def _payload(
    switch_record: dict[str, Any] | None = _switch_record(),  # noqa: B008
    *,
    include_switch_info: bool = True,
    extra_info: dict[str, Any] | None = None,
    include_ap_asset: bool = False,
) -> dict[str, Any]:
    """Build a runtime payload with one switch asset and optional switchInfo."""
    assets: dict[str, Any] = {
        _SWITCH_MAC: {"model": "fwsw-B", "sysConfig": {"name": "Test Switch"}}
    }
    if include_ap_asset:
        assets[_AP_MAC] = {
            "model": "fwap-C",
            "sysConfig": {"name": "Test AP"},
        }
    payload: dict[str, Any] = {
        "networkConfig": {"apc": {"assets": assets}},
        "assets": {},
    }
    if include_switch_info:
        info: dict[str, Any] = {}
        if switch_record is not None:
            info[_SWITCH_MAC] = switch_record
        if extra_info:
            info.update(extra_info)
        payload["switchInfo"] = {"info": info, "errors": []}
    if include_ap_asset:
        payload["assets"] = {
            _AP_MAC: {
                "mac": _AP_MAC,
                "healthy": "Healthy",
                "cpu": 12.5,
                "freeMem": 0.5,
            }
        }
    return payload


def test_parse_good_switch_record() -> None:
    """Test a well-formed record parses into all live fields."""
    manager = _make_manager()
    manager.handle_refresh(_payload())

    live = manager.get_switch_live(_SWITCH_MAC)
    assert live is not None
    assert live.asset_id == _SWITCH_MAC
    assert live.mac == _SWITCH_MAC
    assert live.healthy == "Healthy"
    # First poll falls back to the since-boot ratio: (1000-810)/1000.
    assert live.cpu_percent == 19.0
    assert live.free_memory_percent == 25.0
    assert live.uptime_seconds == 86400
    assert live.firmware_version == "1.12.0"
    assert live.agent_version == "1.12.0"
    assert live.poe_budget_raw == 114
    assert set(live.ports) == {"1", "2", "3"}
    assert live.ports["1"].link_up is True
    assert live.ports["1"].link_speed_mbps == 2500
    assert live.ports["3"].link_up is False
    assert live.ports["3"].link_speed_mbps is None


def test_parse_missing_system_status_gives_none_fields() -> None:
    """Test a record without systemStatus yields None fields, not an error."""
    record = _switch_record()
    del record["systemStatus"]
    manager = _make_manager()
    manager.handle_refresh(_payload(switch_record=record))

    live = manager.get_switch_live(_SWITCH_MAC)
    assert live is not None
    assert live.cpu_percent is None
    assert live.free_memory_percent is None
    assert live.firmware_version is None
    assert live.poe_budget_raw is None
    assert live.healthy == "Healthy"
    assert live.agent_version == "1.12.0"


def test_parse_missing_link_speed_on_down_port() -> None:
    """Test a down port without linkSpeed parses with speed None."""
    manager = _make_manager()
    manager.handle_refresh(_payload())

    live = manager.get_switch_live(_SWITCH_MAC)
    assert live is not None
    assert live.ports["3"].link_up is False
    assert live.ports["3"].link_speed_mbps is None


def test_parse_non_dict_values_ignored() -> None:
    """Test non-dict switchInfo shapes are ignored without exceptions."""
    manager = _make_manager()
    manager.handle_refresh(_payload())
    assert manager.get_switch_live(_SWITCH_MAC) is not None

    manager.handle_refresh({"networkConfig": {"apc": {"assets": {}}}})
    # No switchInfo at all: last good data retained (bounded, see below).
    assert manager.get_switch_live(_SWITCH_MAC) is not None

    bad_payload: dict[str, Any] = {
        "networkConfig": {
            "apc": {
                "assets": {
                    _SWITCH_MAC: {
                        "model": "fwsw-B",
                        "sysConfig": {"name": "Test Switch"},
                    }
                }
            }
        },
        "switchInfo": {"info": {_SWITCH_MAC: "not-a-dict", 1: {"mac": 2}}},
    }
    manager.handle_refresh(bad_payload)
    # Malformed info parses to nothing, so the retained data stays for now.
    assert manager.get_switch_live(_SWITCH_MAC) is not None


def test_parse_unknown_mac_ignored() -> None:
    """Test a switchInfo entry for an unconfigured MAC is ignored."""
    manager = _make_manager()
    manager.handle_refresh(_payload(extra_info={_UNKNOWN_MAC: _switch_record()}))

    assert manager.get_switch_live(_UNKNOWN_MAC) is None
    assert manager.get_switch_live(_SWITCH_MAC) is not None


def test_parse_ap_asset_gets_no_switch_live() -> None:
    """Test an AP asset never produces switch live data."""
    record = _switch_record()
    record["mac"] = _AP_MAC
    manager = _make_manager()
    manager.handle_refresh(
        _payload(
            switch_record=None,
            extra_info={_AP_MAC: record},
            include_ap_asset=True,
        )
    )

    assert manager.get_switch_live(_AP_MAC) is None
    assert manager.get_switch_live(_SWITCH_MAC) is None
    # The AP7 live surface still works independently.
    assert manager.get_access_point_live(_AP_MAC) is not None


def test_cpu_delta_second_poll_and_reboot_fallback() -> None:
    """Test CPU % uses the counter delta, with reboot fallback."""
    manager = _make_manager()
    manager.handle_refresh(_payload())
    assert manager.get_switch_live(_SWITCH_MAC) is not None
    first = manager.get_switch_live(_SWITCH_MAC)
    assert first is not None and first.cpu_percent == 19.0

    # Second poll: every counter up by 10 except idle up by 90.
    grown = _switch_record()
    assert isinstance(grown["systemStatus"], dict)
    grown["systemStatus"]["cpuUtil"] = _cpu_util(
        usr=110,
        nice=20,
        sys=60,
        iowait=30,
        irq=15,
        soft=15,
        steal=10,
        guest=10,
        idle=900,
    )
    manager.handle_refresh(_payload(switch_record=grown))
    second = manager.get_switch_live(_SWITCH_MAC)
    assert second is not None
    # Busy counters up by 80 total, idle up by 90: 100 * 80 / 170.
    assert second.cpu_percent == 47.1

    # Reboot: counters went down, so the since-boot ratio is used instead.
    rebooted = _switch_record()
    assert isinstance(rebooted["systemStatus"], dict)
    rebooted["systemStatus"]["cpuUtil"] = _cpu_util(
        usr=10,
        nice=0,
        sys=5,
        iowait=5,
        irq=0,
        soft=0,
        steal=0,
        guest=0,
        idle=80,
    )
    manager.handle_refresh(_payload(switch_record=rebooted))
    third = manager.get_switch_live(_SWITCH_MAC)
    assert third is not None
    assert third.cpu_percent == 20.0


def test_cpu_zero_sum_is_none() -> None:
    """Test all-zero cpuUtil counters yield None instead of dividing by zero."""
    record = _switch_record()
    assert isinstance(record["systemStatus"], dict)
    record["systemStatus"]["cpuUtil"] = _cpu_util(
        usr=0, nice=0, sys=0, iowait=0, irq=0, soft=0, steal=0, guest=0, idle=0
    )
    manager = _make_manager()
    manager.handle_refresh(_payload(switch_record=record))

    live = manager.get_switch_live(_SWITCH_MAC)
    assert live is not None
    assert live.cpu_percent is None


def test_memory_percent_and_zero_total() -> None:
    """Test free memory % and the zero-total guard."""
    manager = _make_manager()
    manager.handle_refresh(_payload())
    live = manager.get_switch_live(_SWITCH_MAC)
    assert live is not None
    assert live.free_memory_percent == 25.0

    record = _switch_record()
    assert isinstance(record["systemStatus"], dict)
    assert isinstance(record["systemStatus"]["memUtil"], dict)
    record["systemStatus"]["memUtil"]["total"] = 0
    manager.handle_refresh(_payload(switch_record=record))
    live = manager.get_switch_live(_SWITCH_MAC)
    assert live is not None
    assert live.free_memory_percent is None


def test_late_appearing_switch_gets_live_data() -> None:
    """Test a switch absent from the first poll appears on a later poll."""
    manager = _make_manager()
    manager.handle_refresh(_payload(switch_record=None))
    assert manager.get_switch_live(_SWITCH_MAC) is None

    manager.handle_refresh(_payload())
    live = manager.get_switch_live(_SWITCH_MAC)
    assert live is not None
    assert live.healthy == "Healthy"


def test_cpu_identical_counters_hold_last_percent() -> None:
    """Test unchanged cpuUtil counters hold the last % instead of None (D3)."""
    manager = _make_manager()
    manager.handle_refresh(_payload())
    first = manager.get_switch_live(_SWITCH_MAC)
    assert first is not None and first.cpu_percent == 19.0

    grown = _switch_record()
    assert isinstance(grown["systemStatus"], dict)
    grown["systemStatus"]["cpuUtil"] = _cpu_util(
        usr=110,
        nice=20,
        sys=60,
        iowait=30,
        irq=15,
        soft=15,
        steal=10,
        guest=10,
        idle=900,
    )
    manager.handle_refresh(_payload(switch_record=grown))
    second = manager.get_switch_live(_SWITCH_MAC)
    assert second is not None
    assert second.cpu_percent == 47.1

    # Same counters again: the switch has not refreshed them, so hold.
    manager.handle_refresh(_payload(switch_record=grown))
    third = manager.get_switch_live(_SWITCH_MAC)
    assert third is not None
    assert third.cpu_percent == 47.1


def test_cpu_identical_counters_after_drop_use_since_boot() -> None:
    """Test a dropped switch clears the held % and starts fresh (D3)."""
    manager = _make_manager()
    manager.handle_refresh(_payload())

    grown = _switch_record()
    assert isinstance(grown["systemStatus"], dict)
    grown["systemStatus"]["cpuUtil"] = _cpu_util(
        usr=110,
        nice=20,
        sys=60,
        iowait=30,
        irq=15,
        soft=15,
        steal=10,
        guest=10,
        idle=900,
    )
    manager.handle_refresh(_payload(switch_record=grown))
    assert manager.get_switch_live(_SWITCH_MAC) is not None

    payload_no_switch: dict[str, Any] = {
        "networkConfig": {
            "apc": {
                "assets": {
                    _SWITCH_MAC: {
                        "model": "fwsw-B",
                        "sysConfig": {"name": "Test Switch"},
                    }
                }
            }
        }
    }
    manager.handle_refresh(payload_no_switch)
    manager.handle_refresh(payload_no_switch)
    manager.handle_refresh(payload_no_switch)
    assert manager.get_switch_live(_SWITCH_MAC) is None

    # Returning with the same counters as before the drop: no held value
    # survives, so the since-boot ratio is used (23.1), not the held 47.1.
    manager.handle_refresh(_payload(switch_record=grown))
    live = manager.get_switch_live(_SWITCH_MAC)
    assert live is not None
    assert live.cpu_percent == 23.1


def test_cpu_advanced_counters_after_drop_use_since_boot() -> None:
    """Test a returning switch with advanced counters starts fresh (D3/T2a)."""
    manager = _make_manager()
    manager.handle_refresh(_payload())

    grown = _switch_record()
    assert isinstance(grown["systemStatus"], dict)
    grown["systemStatus"]["cpuUtil"] = _cpu_util(
        usr=110,
        nice=20,
        sys=60,
        iowait=30,
        irq=15,
        soft=15,
        steal=10,
        guest=10,
        idle=900,
    )
    manager.handle_refresh(_payload(switch_record=grown))
    assert manager.get_switch_live(_SWITCH_MAC) is not None

    payload_no_switch: dict[str, Any] = {
        "networkConfig": {
            "apc": {
                "assets": {
                    _SWITCH_MAC: {
                        "model": "fwsw-B",
                        "sysConfig": {"name": "Test Switch"},
                    }
                }
            }
        }
    }
    manager.handle_refresh(payload_no_switch)
    manager.handle_refresh(payload_no_switch)
    manager.handle_refresh(payload_no_switch)
    assert manager.get_switch_live(_SWITCH_MAC) is None

    # Returning with advanced counters: the stale baseline was pruned, so
    # the since-boot ratio is used (26.7), not a delta against the old
    # counters (which would give 50.0).
    advanced = _switch_record()
    assert isinstance(advanced["systemStatus"], dict)
    advanced["systemStatus"]["cpuUtil"] = _cpu_util(
        usr=130,
        nice=30,
        sys=70,
        iowait=40,
        irq=25,
        soft=25,
        steal=20,
        guest=20,
        idle=990,
    )
    manager.handle_refresh(_payload(switch_record=advanced))
    live = manager.get_switch_live(_SWITCH_MAC)
    assert live is not None
    assert live.cpu_percent == 26.7


def test_missing_switch_info_retained_then_dropped() -> None:
    """Test missing switchInfo keeps data for 2 polls, then drops it."""
    manager = _make_manager()
    manager.handle_refresh(_payload())
    assert manager.get_switch_live(_SWITCH_MAC) is not None

    payload_no_switch: dict[str, Any] = {
        "networkConfig": {
            "apc": {
                "assets": {
                    _SWITCH_MAC: {
                        "model": "fwsw-B",
                        "sysConfig": {"name": "Test Switch"},
                    }
                }
            }
        }
    }
    manager.handle_refresh(payload_no_switch)
    assert manager.get_switch_live(_SWITCH_MAC) is not None
    manager.handle_refresh(payload_no_switch)
    assert manager.get_switch_live(_SWITCH_MAC) is not None
    manager.handle_refresh(payload_no_switch)
    assert manager.get_switch_live(_SWITCH_MAC) is None
