"""Tests for FirewallaWirelessManager AP7 live, health, and staInfo parsing."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import cast
from unittest.mock import Mock

from custom_components.firewalla_local.api import FirewallaApiClient
from custom_components.firewalla_local.coordinator import (
    FirewallaConfigEntry,
    FirewallaDataUpdateCoordinator,
)
from custom_components.firewalla_local.managers.wireless_manager import (
    FirewallaWirelessManager,
    normalize_topology_port,
)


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


def test_parse_three_band_and_two_band_aps_with_tx_power_object_and_string() -> None:
    """Test 3-band and 2-band APs, txPower object vs string, and live AP fields."""
    manager = _make_manager()
    payload: dict[str, object] = {
        "networkConfig": {
            "apc": {
                "assets": {
                    "ap-uid-1": {
                        "model": "fwap-D",
                        "sysConfig": {
                            "name": "Lab AP",
                            "channel": {"2g": "1", "5g": "36", "6g": "5"},
                            "txPower": {"2g": 12, "5g": 16, "6g": 20},
                            "led": "on",
                            "country": "US",
                            "meshMode": "mesh",
                            "timezone": "UTC",
                            "pauseWifi": False,
                            "disableAcl": False,
                        },
                    },
                    "02:00:00:00:02:01": {
                        "model": "fwap-C",
                        "sysConfig": {
                            "name": "Office AP",
                            "channel": {"2g": "11", "5g": "149"},
                            "txPower": "auto",
                        },
                    },
                }
            }
        },
        "assets": {
            "ap-uid-1": {
                "mac": "02:00:00:00:01:01",
                "version": "1.2.3",
                "healthy": "Healthy",
                "healthySince": 1700000100,
                "cpu": 30.04,
                "freeMem": 0.4248,
                "ts": 1700003642,
                "sysUptime": 3600,
                "backhaulState": "wired",
                "activeUplink": "eth1.32",
                "eths": {
                    "eth0": {"connected": False},
                    "eth1": {"connected": True, "linkSpeed": 2500, "linkState": "up"},
                },
                "latencyToController": 1.214,
                "upstreamRSSIs": [],
                "upstreamRxRates": [],
                "upstreamTxRates": [],
                "channelUtilization": {"2g": 67, "5g": 77, "6g": 100},
                "wifis": {
                    "wifi0": {"band": "2g", "temp": 42},
                    "wifi1": {"band": "5g", "temp": 46},
                    "wifi2": {"band": "6g", "temp": 49},
                },
                "aps": {
                    "ath0": {
                        "ssid": "TestGuest",
                        "channel": 6,
                        "band": "2g",
                        "width": 20,
                        "intf": "ath0",
                        "txBytes": 0,
                        "rxBytes": 0,
                        "txPower": 10,
                    },
                    "ath01": {
                        "ssid": "TestNet",
                        "channel": 1,
                        "band": "2g",
                        "width": 40,
                        "intf": "ath01",
                        "txBytes": 1200,
                        "rxBytes": 800,
                        "txPower": 12,
                    },
                    "ath1": {
                        "ssid": "TestNet",
                        "channel": 36,
                        "band": "5g",
                        "width": 80,
                        "intf": "ath1",
                        "txBytes": 0,
                        "rxBytes": 0,
                        "txPower": 16,
                    },
                    "ath2": {
                        "ssid": "TestNet",
                        "channel": 5,
                        "band": "6g",
                        "width": 160,
                        "intf": "ath2",
                        "txBytes": 5000,
                        "rxBytes": 7000,
                        "txPower": 20,
                    },
                },
            },
            "02:00:00:00:02:01": {
                "mac": "02:00:00:00:02:01",
                "version": "1.2.2",
                "healthy": "Degraded",
                "healthySince": 1700000200,
                "cpu": 18,
                "freeMem": 0.5,
                "ts": 1700003600,
                "sysUptime": 1800,
                "backhaulState": "wireless",
                "eths": {"eth0": {"connected": False}},
                "latencyToController": 4.5,
                "upstreamRSSIs": [-58],
                "upstreamRxRates": [866],
                "upstreamTxRates": [780],
                "channelUtilization": {"2g": 25, "5g": 40},
                "wifis": {
                    "wifi0": {"band": "2g", "temp": 39},
                    "wifi1": {"band": "5g", "temp": 43},
                },
                "aps": {
                    "ath0": {
                        "ssid": "TestNet",
                        "channel": 11,
                        "band": "2g",
                        "width": 20,
                        "intf": "ath0",
                        "txBytes": 300,
                        "rxBytes": 400,
                        "txPower": 14,
                    },
                    "ath1": {
                        "ssid": "TestNet",
                        "channel": 149,
                        "band": "5g",
                        "width": 80,
                        "intf": "ath1",
                        "txBytes": 1000,
                        "rxBytes": 2000,
                        "txPower": 18,
                    },
                },
            },
        },
        "hosts": [
            {
                "mac": "02:00:00:00:AA:01",
                "staInfo": {
                    "assetUID": "ap-uid-1",
                    "band": "6g",
                    "channel": 5,
                    "ssid": "TestNet",
                    "rssi": -52,
                    "snr": 41,
                    "txRate": 1440,
                    "rxRate": 1200,
                },
            },
            {
                "mac": "02:00:00:00:AA:02",
                "staInfo": {
                    # Matches ap-uid-1 by its live MAC rather than key.
                    "assetUID": "02:00:00:00:01:01",
                    "band": "5g",
                    "ssid": "TestNet",
                    "rssi": -61,
                    # Optional keys (curTxRate, snr, txRate, etc.) absent.
                },
            },
            {
                "mac": "02:00:00:00:AA:03",
                "staInfo": {
                    # Lowercase MAC match against 02:00:00:00:02:01.
                    "assetUID": "02:00:00:00:02:01".lower(),
                    "band": "2g",
                    "channel": 11,
                    "ssid": "TestGuest",
                    "rssi": -68,
                    "snr": 24,
                    "txRate": 144,
                    "rxRate": 130,
                },
            },
        ],
    }

    manager.handle_refresh(payload)

    ap1 = manager.get_access_point("ap-uid-1")
    ap2 = manager.get_access_point("02:00:00:00:02:01")
    assert ap1 is not None
    assert ap2 is not None

    # txPower object vs string (D11)
    assert ap1.tx_power is None
    assert ap1.tx_power_by_band == {"2g": 12, "5g": 16, "6g": 20}
    assert ap1.channel_6g == "5"
    assert ap1.client_count == 2

    assert ap2.tx_power == "auto"
    assert ap2.tx_power_by_band == {}
    assert ap2.channel_6g is None
    assert ap2.client_count == 1

    # Live AP 1 (3-band, wired)
    live1 = manager.get_access_point_live("ap-uid-1")
    assert live1 is not None
    assert live1.bands == ("2g", "5g", "6g")
    # 2g picked ath01 (non-zero traffic) over ath0 (zero traffic); 5g fell back to ath1.
    assert live1.channel_by_band == {"2g": 1, "5g": 36, "6g": 5}
    assert live1.width_by_band == {"2g": 40, "5g": 80, "6g": 160}
    assert live1.tx_power_by_band == {"2g": 12, "5g": 16, "6g": 20}
    assert live1.utilization_by_band == {"2g": 67, "5g": 77, "6g": 100}
    assert live1.temperature_by_band == {"2g": 42, "5g": 46, "6g": 49}
    assert live1.healthy == "Healthy"
    assert live1.healthy_since == 1700000100.0
    assert live1.cpu_percent == 30.04
    assert live1.free_memory_percent == 42.5
    # ts(1700003642) - sysUptime(3600) = 1700000042 -> nearest minute = 1700000040
    assert live1.boot_time == datetime.fromtimestamp(1700000040, tz=UTC)
    assert live1.firmware_version == "1.2.3"
    assert live1.backhaul_state == "wired"
    assert live1.uplink_speed_mbps == 2500
    assert live1.latency_ms == 1.214
    assert live1.upstream_rssis == ()
    assert live1.upstream_rx_rates == ()
    assert live1.upstream_tx_rates == ()

    # Live AP 2 (2-band, mesh)
    live2 = manager.get_access_point_live("02:00:00:00:02:01")
    assert live2 is not None
    assert live2.bands == ("2g", "5g")
    assert isinstance(live2.cpu_percent, float)
    assert live2.cpu_percent == 18.0
    assert live2.uplink_speed_mbps is None
    assert live2.upstream_rssis == (-58,)
    assert live2.upstream_rx_rates == (866,)
    assert live2.upstream_tx_rates == (780,)

    # Status projection
    status1 = manager.build_ap_status("ap-uid-1")
    assert status1 is not None
    assert status1.channel_6g == "5"
    assert status1.tx_power_by_band == {"2g": 12, "5g": 16, "6g": 20}
    assert status1.channel_width_by_band == {"2g": 40, "5g": 80, "6g": 160}
    assert status1.firmware_version == "1.2.3"
    assert status1.backhaul_state == "wired"
    assert status1.healthy_since == 1700000100.0
    assert status1.upstream_rssi == ()
    assert status1.upstream_rx_rate == ()
    assert status1.upstream_tx_rate == ()
    assert status1.client_count == 2

    # Per-band and per-SSID aggregations across both APs
    assert manager.get_ap_band_client_count("ap-uid-1", "6g") == 1
    assert manager.get_ap_band_client_count("ap-uid-1", "5g") == 1
    assert manager.get_ap_band_client_count("ap-uid-1", "2g") == 0
    assert manager.get_ssid_client_count("TestNet") == 2
    assert manager.get_ssid_client_count("TestGuest") == 1
    # TestNet per-band txBytes/rxBytes across both APs
    assert manager.has_ssid_band_interface("TestNet", "2g") is True
    assert manager.has_ssid_band_interface("TestNet", "5g") is True
    assert manager.has_ssid_band_interface("TestNet", "6g") is True
    assert manager.get_ssid_band_tx_bytes("TestNet", "2g") == 1500
    assert manager.get_ssid_band_rx_bytes("TestNet", "2g") == 1200
    assert manager.get_ssid_band_tx_bytes("TestNet", "5g") == 1000
    assert manager.get_ssid_band_rx_bytes("TestNet", "5g") == 2000
    assert manager.get_ssid_band_tx_bytes("TestNet", "6g") == 5000
    assert manager.get_ssid_band_rx_bytes("TestNet", "6g") == 7000
    assert manager.has_ssid_band_interface("TestGuest", "2g") is True
    assert manager.has_ssid_band_interface("TestGuest", "5g") is False
    assert manager.has_ssid_band_interface("TestGuest", "6g") is False
    assert manager.get_ssid_band_tx_bytes("TestGuest", "2g") == 0
    assert manager.get_ssid_band_rx_bytes("TestGuest", "2g") == 0
    assert manager.get_ssid_band_tx_bytes("TestGuest", "5g") is None
    assert manager.get_ssid_band_rx_bytes("TestGuest", "5g") is None
    assert manager.get_ssid_band_tx_bytes("TestGuest", "6g") is None
    assert manager.get_ssid_band_rx_bytes("TestGuest", "6g") is None

    # staInfo lookup with missing optional keys
    sta_partial = manager.get_sta_connection("02:00:00:00:AA:02")
    assert sta_partial is not None
    assert sta_partial.ap_asset_id == "ap-uid-1"
    assert sta_partial.ap_name == "Lab AP"
    assert sta_partial.band == "5g"
    assert sta_partial.channel is None
    assert sta_partial.rssi == -61
    assert sta_partial.snr is None
    assert sta_partial.tx_rate is None
    assert sta_partial.rx_rate is None


def test_stainfo_wins_over_switch_topology_for_ap_client_counts() -> None:
    """Test staInfo takes precedence over switchTopology when both are present (D6)."""
    manager = _make_manager()
    payload: dict[str, object] = {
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
        "switchTopology": {
            "info": {
                "tree": [
                    {
                        "mac": "02:00:00:00:00:01",
                        "type": "box",
                        "children": [
                            {
                                "mac": "02:00:00:00:01:01",
                                "type": "ap",
                                "children": [
                                    {"mac": "02:00:00:00:AA:01", "type": "device"},
                                    {"mac": "02:00:00:00:AA:02", "type": "device"},
                                    {"mac": "02:00:00:00:AA:03", "type": "device"},
                                ],
                            }
                        ],
                    }
                ]
            }
        },
        "hosts": [
            {
                "mac": "02:00:00:00:AA:01",
                "staInfo": {"assetUID": "02:00:00:00:01:01", "ssid": "TestNet"},
            }
        ],
    }

    manager.handle_refresh(payload)

    ap = manager.get_access_point("02:00:00:00:01:01")
    assert ap is not None
    assert ap.client_count == 1


def test_tree_only_ap_client_counts_when_no_stainfo() -> None:
    """Test switchTopology still supplies AP client counts when staInfo is absent."""
    manager = _make_manager()
    payload: dict[str, object] = {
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
        "switchTopology": {
            "info": {
                "tree": [
                    {
                        "mac": "02:00:00:00:00:01",
                        "type": "box",
                        "children": [
                            {
                                "mac": "02:00:00:00:01:01",
                                "type": "ap",
                                "children": [
                                    {"mac": "02:00:00:00:AA:01", "type": "device"},
                                    {"mac": "02:00:00:00:AA:02", "type": "device"},
                                ],
                            }
                        ],
                    }
                ]
            }
        },
        "hosts": [{"mac": "02:00:00:00:AA:01"}],
    }

    manager.handle_refresh(payload)

    ap = manager.get_access_point("02:00:00:00:01:01")
    assert ap is not None
    assert ap.client_count == 2


def test_live_ap_matching_by_mac_when_key_differs_and_never_by_position() -> None:
    """Test live assets match by MAC and unmatched assets are ignored."""
    manager = _make_manager()
    payload: dict[str, object] = {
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
            "unmatched-first": {
                "mac": "02:00:00:00:99:99",
                "healthy": "Unmatched",
            },
            "opaque-live-key": {
                "mac": "02-00-00-00-01-01",
                "healthy": "Healthy",
                "eths": {
                    "eth0": {"connected": True, "linkSpeed": 1000},
                },
            },
        },
    }

    manager.handle_refresh(payload)

    live = manager.get_access_point_live("02:00:00:00:01:01")
    assert live is not None
    assert live.healthy == "Healthy"
    assert live.uplink_speed_mbps == 1000
    assert len(manager.get_access_points_live()) == 1


def test_malformed_and_bool_values_return_none_without_raising() -> None:
    """Test bools, non-finite floats, and wrong types yield None safely."""
    manager = _make_manager()
    payload: dict[str, object] = {
        "networkConfig": {
            "apc": {
                "assets": {
                    "02:00:00:00:01:01": {
                        "model": "fwap-D",
                        "sysConfig": {
                            "name": "Lab AP",
                            "channel": {"6g": 5},
                            "txPower": {"2g": True, "5g": "high", "6g": 18},
                        },
                    }
                }
            }
        },
        "assets": {
            "02:00:00:00:01:01": {
                "healthy": 123,
                "healthySince": True,
                "cpu": float("nan"),
                "freeMem": 2.5,
                "ts": "bad",
                "sysUptime": True,
                "version": "",
                "backhaulState": None,
                "activeUplink": "eth1.32",
                "eths": {
                    "eth1": {"connected": True, "linkSpeed": True},
                },
                "latencyToController": float("inf"),
                "upstreamRSSIs": ["bad"],
                "upstreamRxRates": "bad",
                "upstreamTxRates": [True],
                "channelUtilization": {"2g": True, "5g": 150, "6g": "bad"},
                "wifis": {
                    "wifi0": {"band": "2g", "temp": True},
                    "wifi1": "bad",
                },
                "aps": {
                    "ath0": {
                        "ssid": "TestNet",
                        "band": "2g",
                        "channel": True,
                        "width": "80",
                        "txPower": False,
                        "txBytes": True,
                        "rxBytes": -5,
                    }
                },
            }
        },
        "hosts": [
            "bad-host",
            {"mac": "02:00:00:00:AA:01", "staInfo": "bad"},
            {
                "mac": "02:00:00:00:AA:02",
                "staInfo": {
                    "assetUID": "02:00:00:00:01:01",
                    "band": 5,
                    "channel": True,
                    "rssi": "bad",
                    "snr": False,
                    "txRate": -1,
                    "rxRate": True,
                },
            },
        ],
    }

    manager.handle_refresh(payload)

    ap = manager.get_access_point("02:00:00:00:01:01")
    assert ap is not None
    assert ap.channel_6g is None
    assert ap.tx_power is None
    assert ap.tx_power_by_band == {"6g": 18}
    assert ap.client_count == 1

    live = manager.get_access_point_live("02:00:00:00:01:01")
    assert live is not None
    assert live.healthy is None
    assert live.healthy_since is None
    assert live.cpu_percent is None
    assert live.free_memory_percent is None
    assert live.boot_time is None
    assert live.firmware_version is None
    assert live.backhaul_state is None
    assert live.uplink_speed_mbps is None
    assert live.latency_ms is None
    assert live.upstream_rssis is None
    assert live.upstream_rx_rates is None
    assert live.upstream_tx_rates is None
    assert live.channel_by_band == {}
    assert live.width_by_band == {}
    assert live.tx_power_by_band == {}
    assert live.utilization_by_band == {}
    assert live.temperature_by_band == {}

    assert manager.has_ssid_band_interface("TestNet", "2g") is True
    assert manager.get_ssid_band_tx_bytes("TestNet", "2g") is None
    assert manager.get_ssid_band_rx_bytes("TestNet", "2g") is None

    sta = manager.get_sta_connection("02:00:00:00:AA:02")
    assert sta is not None
    assert sta.band is None
    assert sta.channel is None
    assert sta.rssi is None
    assert sta.snr is None
    assert sta.tx_rate is None
    assert sta.rx_rate is None


def test_no_aps_returns_empty_views() -> None:
    """Test empty apc.assets leaves AP and live views empty."""
    manager = _make_manager()
    manager.handle_refresh({"networkConfig": {}, "assets": {"x": {}}, "hosts": []})

    assert manager.get_access_points() == ()
    assert manager.get_access_points_live() == ()
    assert manager.get_sta_connections() == ()
    assert manager.get_ssid_client_count("TestNet") is None
    assert manager.get_ssid_band_tx_bytes("TestNet", "2g") is None
    assert manager.has_ssid_band_interface("TestNet", "2g") is False


def test_unmatched_stainfo_asset_uid_returns_none_not_zero() -> None:
    """Test staInfo with no matching AP assetUID yields None, not false 0."""
    manager = _make_manager()
    payload: dict[str, object] = {
        "networkConfig": {
            "apc": {
                "assets": {
                    "ap-1": {"model": "fwap-D", "sysConfig": {"name": "AP 1"}},
                    "ap-2": {"model": "fwap-D", "sysConfig": {"name": "AP 2"}},
                }
            }
        },
        "assets": {
            "ap-1": {"wifis": {"wifi0": {"band": "5g", "temp": 42}}},
            "ap-2": {"wifis": {"wifi0": {"band": "5g", "temp": 43}}},
        },
        "hosts": [
            {
                "mac": "02:00:00:00:AA:01",
                "staInfo": {
                    "assetUID": "unknown-ap-uid",
                    "band": "5g",
                    "ssid": "TestNet",
                },
            }
        ],
    }

    manager.handle_refresh(payload)
    ap1 = manager.get_access_point("ap-1")
    ap2 = manager.get_access_point("ap-2")
    assert ap1 is not None
    assert ap2 is not None
    assert ap1.client_count is None
    assert ap2.client_count is None
    assert manager.get_ap_band_client_count("ap-1", "5g") is None
    assert manager.get_ap_band_client_count("ap-2", "5g") is None

    # Once at least one staInfo matches an AP, another live AP gets 0.
    payload["hosts"].append(  # type: ignore[attr-defined]
        {
            "mac": "02:00:00:00:AA:02",
            "staInfo": {"assetUID": "ap-1", "band": "5g", "ssid": "TestNet"},
        }
    )
    manager.handle_refresh(payload)
    ap1 = manager.get_access_point("ap-1")
    ap2 = manager.get_access_point("ap-2")
    assert ap1 is not None
    assert ap2 is not None
    assert ap1.client_count == 1
    assert ap2.client_count == 0
    assert manager.get_ap_band_client_count("ap-1", "5g") == 1
    assert manager.get_ap_band_client_count("ap-2", "5g") == 0


def test_is_access_point_rules() -> None:
    """Test D2 access-point classification by model and live data, never name."""
    manager = _make_manager()
    payload: dict[str, object] = {
        "networkConfig": {
            "apc": {
                "assets": {
                    # AP model, even if named "Core Switch" and without live data.
                    "02:00:00:00:01:01": {
                        "model": "fwap-F",
                        "sysConfig": {"name": "Core Switch"},
                    },
                    # Switch model, even if named "Hall AP" and even if live existed.
                    "02:00:00:00:02:01": {
                        "model": "fwsw-B",
                        "sysConfig": {"name": "Hall AP"},
                    },
                    # Model-less with live data -> AP.
                    "02:00:00:00:03:01": {
                        "sysConfig": {"name": "Unknown With Live"},
                    },
                    # Model-less without live data -> not AP.
                    "02:00:00:00:04:01": {
                        "sysConfig": {"name": "Unknown Offline"},
                    },
                    # Unrecognized model without live data -> not AP.
                    "02:00:00:00:05:01": {
                        "model": "custom-other",
                        "sysConfig": {"name": "Other Offline"},
                    },
                }
            }
        },
        "assets": {
            "02:00:00:00:02:01": {"cpu": 12.0},
            "02:00:00:00:03:01": {"healthy": "Healthy"},
        },
    }

    manager.handle_refresh(payload)

    assert manager.is_access_point("02:00:00:00:01:01") is True
    assert manager.is_access_point("02:00:00:00:02:01") is False
    assert manager.is_access_point("02:00:00:00:03:01") is True
    assert manager.is_access_point("02:00:00:00:04:01") is False
    assert manager.is_access_point("02:00:00:00:05:01") is False
    assert manager.is_access_point("02:00:00:00:99:99") is False

    ap_fwap = manager.get_access_point("02:00:00:00:01:01")
    ap_fwsw = manager.get_access_point("02:00:00:00:02:01")
    ap_none = manager.get_access_point("02:00:00:00:04:01")
    assert ap_fwap is not None and ap_fwap.is_access_point(has_live=False) is True
    assert ap_fwap.is_switch() is False
    assert ap_fwsw is not None and ap_fwsw.is_access_point(has_live=True) is False
    assert ap_fwsw.is_switch() is True
    assert manager.is_switch("02:00:00:00:02:01") is True
    assert manager.is_switch("02:00:00:00:01:01") is False
    assert manager.is_switch("02:00:00:00:99:99") is False
    assert ap_none is not None and ap_none.is_access_point(has_live=True) is True
    assert ap_none.is_switch() is False
    assert ap_none is not None and ap_none.is_access_point(has_live=False) is False


def test_switch_fields_and_port_settings_parsing() -> None:
    """Test switch fields (ver, ip, ports) and malformed portSettings handling."""
    manager = _make_manager()
    payload: dict[str, object] = {
        "networkConfig": {
            "apc": {
                "assets": {
                    "02:00:00:00:02:01": {
                        "model": " FWSW-B ",
                        "ver": "0.6.35",
                        "iVer": "1.11.2",
                        "ip": "192.0.2.20",
                        "sysConfig": {"name": "Core Switch"},
                        "switchSysConfig": {
                            "portSettings": {
                                "10": {
                                    "pvid": 10,
                                    "untagged": [10],
                                    "tagged": [20, 30],
                                    "app": {"lanUid": "net-10"},
                                },
                                "2": {
                                    "pvid": 1,
                                    "untagged": [1, True, "bad", 2.5],
                                    "tagged": [False, 10, 20],
                                    "app": {"lanUid": "net-lan"},
                                },
                                "bad-port": {"pvid": 1},
                                "-1": {"pvid": 1},
                                "3": "not-a-dict",
                                "4": {
                                    "pvid": True,
                                    "untagged": "not-a-list",
                                    "tagged": None,
                                    "app": "bad",
                                },
                            }
                        },
                    }
                }
            }
        }
    }

    manager.handle_refresh(payload)

    sw = manager.get_access_point("02:00:00:00:02:01")
    assert sw is not None
    assert sw.is_switch() is True
    assert sw.is_access_point(has_live=False) is False
    assert sw.name == "Core Switch"
    assert sw.model == " FWSW-B "
    assert sw.firmware_version == "0.6.35"
    assert sw.ip_address == "192.0.2.20"
    assert [p.port for p in sw.port_settings] == [2, 4, 10]
    assert sw.port_settings[0].pvid == 1
    assert sw.port_settings[0].untagged == (1,)
    assert sw.port_settings[0].tagged == (10, 20)
    assert sw.port_settings[0].lan_uid == "net-lan"
    assert sw.port_settings[1].pvid is None
    assert sw.port_settings[1].untagged == ()
    assert sw.port_settings[1].tagged == ()
    assert sw.port_settings[1].lan_uid is None
    assert sw.port_settings[2].pvid == 10
    assert sw.port_settings[2].lan_uid == "net-10"


def test_global_sys_config_parsing() -> None:
    """Test parsing of controller-wide globalSysConfig flags and missing/bad values."""
    manager = _make_manager()

    # Missing globalSysConfig -> None
    manager.handle_refresh({"networkConfig": {"apc": {}}})
    assert manager.get_global_sys_config() is None

    # Valid globalSysConfig
    manager.handle_refresh(
        {
            "networkConfig": {
                "apc": {
                    "globalSysConfig": {
                        "stp": {"enable": True, "protocol": "rstp"},
                        "stormControl": False,
                        "flowControl": True,
                        "lldpd": {"enabled": True},
                        "autoSteer": False,
                        "autoOptimizeWifi": {
                            "enabled": True,
                            "cron": "0 3 * * *",
                            "radios": ["2g", "5g"],
                        },
                        "useDfsChannels": True,
                        "maxComp": True,
                        "disLegacyConfig": {"foo": "bar"},
                    }
                }
            }
        }
    )
    cfg = manager.get_global_sys_config()
    assert cfg is not None
    assert cfg.stp_enabled is True
    assert cfg.stp_protocol == "rstp"
    assert cfg.storm_control is False
    assert cfg.flow_control is True
    assert cfg.lldp_enabled is True
    assert cfg.wifi_auto_steer is False
    assert cfg.wifi_auto_optimize is True
    assert cfg.wifi_dfs_channels is True

    # Malformed values -> None without raising
    manager.handle_refresh(
        {
            "networkConfig": {
                "apc": {
                    "globalSysConfig": {
                        "stp": {"enable": 1, "protocol": 123},
                        "stormControl": "yes",
                        "flowControl": 0,
                        "lldpd": "bad",
                        "autoSteer": None,
                        "autoOptimizeWifi": {"enabled": "true"},
                        "useDfsChannels": 1,
                    }
                }
            }
        }
    )
    bad_cfg = manager.get_global_sys_config()
    assert bad_cfg is not None
    assert bad_cfg.stp_enabled is None
    assert bad_cfg.stp_protocol is None
    assert bad_cfg.storm_control is None
    assert bad_cfg.flow_control is None
    assert bad_cfg.lldp_enabled is None
    assert bad_cfg.wifi_auto_steer is None
    assert bad_cfg.wifi_auto_optimize is None
    assert bad_cfg.wifi_dfs_channels is None


def test_ssid_band_traffic_ignores_nameless_interfaces_and_isolates_band_drop() -> None:
    """Test per-band SSID sums ignore nameless interfaces and isolate band resets."""
    manager = _make_manager()
    payload: dict[str, object] = {
        "networkConfig": {
            "apc": {
                "assets": {
                    "ap-1": {"model": "fwap-D", "sysConfig": {"name": "AP 1"}},
                    "ap-2": {"model": "fwap-D", "sysConfig": {"name": "AP 2"}},
                }
            }
        },
        "assets": {
            "ap-1": {
                "aps": {
                    "ath0": {
                        "ssid": "TestNet",
                        "band": "2g",
                        "txBytes": 1000,
                        "rxBytes": 2000,
                    },
                    "ath01": {
                        "ssid": "TestNet",
                        "band": "2g",
                        "txBytes": 500,
                        "rxBytes": 250,
                    },
                    "ath1": {
                        "ssid": "TestNet",
                        "band": "5g",
                        "txBytes": 4000,
                        "rxBytes": 8000,
                    },
                    "ath9": {
                        "band": "5g",
                        "txBytes": 99999,
                        "rxBytes": 99999,
                    },
                }
            },
            "ap-2": {
                "aps": {
                    "ath0": {
                        "ssid": "TestNet",
                        "band": "2g",
                        "txBytes": 300,
                        "rxBytes": 400,
                    }
                }
            },
        },
    }

    manager.handle_refresh(payload)
    assert manager.get_ssid_band_tx_bytes("TestNet", "2g") == 1800
    assert manager.get_ssid_band_rx_bytes("TestNet", "2g") == 2650
    assert manager.get_ssid_band_tx_bytes("TestNet", "5g") == 4000
    assert manager.get_ssid_band_rx_bytes("TestNet", "5g") == 8000
    assert manager.get_ssid_band_tx_bytes("TestNet", "6g") is None
    assert manager.get_ssid_band_rx_bytes("TestNet", "6g") is None

    # A 2g radio reset only changes 2g; 5g remains unaffected.
    payload["assets"]["ap-1"]["aps"]["ath0"]["txBytes"] = 10  # type: ignore[index]
    payload["assets"]["ap-1"]["aps"]["ath0"]["rxBytes"] = 20  # type: ignore[index]
    manager.handle_refresh(payload)
    assert manager.get_ssid_band_tx_bytes("TestNet", "2g") == 810
    assert manager.get_ssid_band_rx_bytes("TestNet", "2g") == 670
    assert manager.get_ssid_band_tx_bytes("TestNet", "5g") == 4000
    assert manager.get_ssid_band_rx_bytes("TestNet", "5g") == 8000


def test_client_counts_return_none_without_stainfo_even_when_ap_is_live() -> None:
    """Test band and SSID client counts return None when _has_sta_data is False."""
    manager = _make_manager()
    payload: dict[str, object] = {
        "networkConfig": {
            "apc": {
                "assets": {
                    "ap-1": {"model": "fwap-D", "sysConfig": {"name": "AP 1"}},
                },
                "profile": {
                    "ssid-uuid-1": {"ssid": "TestNet", "band": "2.4g+5g"},
                },
            }
        },
        "assets": {
            "ap-1": {
                "wifis": {"wifi0": {"band": "5g", "temp": 42}},
                "aps": {
                    "ath0": {
                        "ssid": "TestNet",
                        "band": "5g",
                        "txBytes": 100,
                        "rxBytes": 200,
                    }
                },
            }
        },
        "hosts": [
            {"mac": "02:00:00:00:AA:01"},
            {"mac": "02:00:00:00:AA:02", "staInfo": {}},
        ],
    }

    manager.handle_refresh(payload)
    assert manager.get_ap_band_client_count("ap-1", "5g") is None
    assert manager.get_ap_band_client_count("ap-1", "2g") is None
    assert manager.get_ssid_client_count("TestNet") is None
    # AP total client_count rules (D14) remain unchanged.
    ap1 = manager.get_access_point("ap-1")
    assert ap1 is not None
    assert ap1.client_count == 0

    # Once any host carries staInfo, unused bands/SSIDs report 0.
    payload["hosts"] = [
        {
            "mac": "02:00:00:00:AA:01",
            "staInfo": {"assetUID": "ap-1", "band": "5g", "ssid": "TestNet"},
        }
    ]
    manager.handle_refresh(payload)
    assert manager.get_ap_band_client_count("ap-1", "5g") == 1
    assert manager.get_ap_band_client_count("ap-1", "2g") == 0
    assert manager.get_ssid_client_count("TestNet") == 1
    assert manager.get_ssid_client_count("OtherNet") == 0


def test_switch_port_settings_deduplicates_keys_for_same_port() -> None:
    """Test duplicate port keys keep str(port) when present, else first sorted key."""
    manager = _make_manager()
    payload: dict[str, object] = {
        "networkConfig": {
            "apc": {
                "assets": {
                    "02:00:00:00:02:01": {
                        "model": "fwsw-B",
                        "sysConfig": {"name": "Core Switch"},
                        "switchSysConfig": {
                            "portSettings": {
                                "02": {"pvid": 99, "app": {"lanUid": "net-wrong"}},
                                "2": {"pvid": 1, "app": {"lanUid": "net-exact"}},
                                " 2": {"pvid": 88, "app": {"lanUid": "net-space"}},
                                "05": {"pvid": 55, "app": {"lanUid": "net-05"}},
                                "005": {"pvid": 5, "app": {"lanUid": "net-005"}},
                            }
                        },
                    }
                }
            }
        }
    }

    manager.handle_refresh(payload)

    sw = manager.get_access_point("02:00:00:00:02:01")
    assert sw is not None
    assert [p.port for p in sw.port_settings] == [2, 5]
    assert sw.port_settings[0].pvid == 1
    assert sw.port_settings[0].lan_uid == "net-exact"
    assert sw.port_settings[1].pvid == 5
    assert sw.port_settings[1].lan_uid == "net-005"


def test_ap_uplink_mac_lldp_match_and_no_match_cases() -> None:
    """Test D2 LLDP uplink MAC matches base port of activeUplink and handles misses."""
    manager = _make_manager()
    payload: dict[str, object] = {
        "networkConfig": {
            "apc": {
                "assets": {
                    "02:00:00:00:01:01": {
                        "model": "fwap-D",
                        "sysConfig": {"name": "AP1"},
                    },
                    "02:00:00:00:01:02": {
                        "model": "fwap-D",
                        "sysConfig": {"name": "AP2"},
                    },
                    "02:00:00:00:01:03": {
                        "model": "fwap-D",
                        "sysConfig": {"name": "AP3"},
                    },
                    "02:00:00:00:01:04": {
                        "model": "fwap-D",
                        "sysConfig": {"name": "AP4"},
                    },
                }
            }
        },
        "assets": {
            # Match eth1.48 -> port eth1, normalizes MAC formatting.
            "02:00:00:00:01:01": {
                "activeUplink": "eth1.48",
                "lldp": {
                    "entries": [
                        {"port": "eth0", "chassis_id": "02:00:00:00:99:01"},
                        {"port": "eth1", "chassis_id": "02-00-00-00-00-AA"},
                    ]
                },
            },
            # activeUplink without VLAN suffix also matches.
            "02:00:00:00:01:02": {
                "activeUplink": "eth0",
                "lldp": {
                    "entries": [
                        {"port": "eth0", "chassis_id": "02:00:00:00:00:BB"},
                    ]
                },
            },
            # No matching LLDP port.
            "02:00:00:00:01:03": {
                "activeUplink": "eth1.48",
                "lldp": {
                    "entries": [
                        {"port": "eth0", "chassis_id": "02:00:00:00:00:CC"},
                    ]
                },
            },
            # Invalid chassis_id and missing activeUplink.
            "02:00:00:00:01:04": {
                "activeUplink": "eth1.48",
                "lldp": {
                    "entries": [
                        {"port": "eth1", "chassis_id": "not-a-mac"},
                    ]
                },
            },
        },
    }

    manager.handle_refresh(payload)

    live1 = manager.get_access_point_live("02:00:00:00:01:01")
    live2 = manager.get_access_point_live("02:00:00:00:01:02")
    live3 = manager.get_access_point_live("02:00:00:00:01:03")
    live4 = manager.get_access_point_live("02:00:00:00:01:04")
    assert live1 is not None and live1.uplink_mac == "02:00:00:00:00:aa"
    assert live2 is not None and live2.uplink_mac == "02:00:00:00:00:bb"
    assert live3 is not None and live3.uplink_mac is None
    assert live4 is not None and live4.uplink_mac is None


def test_ap_ports_and_extras_defensive_parsing() -> None:
    """Test D6/D7 AP eths ports, ecmConnCount, loadAvg, and freeOverlayfs parsing."""
    manager = _make_manager()
    payload: dict[str, object] = {
        "networkConfig": {
            "apc": {
                "assets": {
                    "02:00:00:00:01:01": {
                        "model": "fwap-D",
                        "sysConfig": {"name": "AP1"},
                    },
                    "02:00:00:00:01:02": {
                        "model": "fwap-D",
                        "sysConfig": {"name": "AP2"},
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
                        "txBytes": 123456,
                        "rxBytes": 654321,
                        "linkState": "forwarding",
                    },
                    "eth0": {
                        "connected": False,
                        "txBytes": 0,
                        "rxBytes": 0,
                        "linkState": "disabled",
                    },
                },
                "ecmConnCount": 42,
                "loadAvg": "2.22 2.19 2.10",
                "freeOverlayfs": 0.8057,
            },
            "02:00:00:00:01:02": {
                "eths": {
                    "eth0": {
                        "connected": "yes",
                        "linkSpeed": True,
                        "txBytes": True,
                        "rxBytes": -5,
                        "linkState": "",
                    },
                },
                "ecmConnCount": True,
                "loadAvg": "nan 1.5 -0.2",
                "freeOverlayfs": True,
            },
        },
    }

    manager.handle_refresh(payload)

    live1 = manager.get_access_point_live("02:00:00:00:01:01")
    assert live1 is not None
    assert list(live1.ports) == ["eth0", "eth1"]
    assert live1.ports["eth0"].connected is False
    assert live1.ports["eth0"].link_state == "disabled"
    assert live1.ports["eth0"].link_speed_mbps is None
    assert live1.ports["eth0"].tx_bytes == 0
    assert live1.ports["eth0"].rx_bytes == 0
    assert live1.ports["eth1"].connected is True
    assert live1.ports["eth1"].link_state == "forwarding"
    assert live1.ports["eth1"].link_speed_mbps == 2500
    assert live1.ports["eth1"].tx_bytes == 123456
    assert live1.ports["eth1"].rx_bytes == 654321
    assert live1.ecm_conn_count == 42
    assert live1.load_1m == 2.22
    assert live1.load_5m == 2.19
    assert live1.load_15m == 2.10
    assert live1.free_storage_percent == 80.6

    live2 = manager.get_access_point_live("02:00:00:00:01:02")
    assert live2 is not None
    assert live2.ports["eth0"].connected is None
    assert live2.ports["eth0"].link_state is None
    assert live2.ports["eth0"].link_speed_mbps is None
    assert live2.ports["eth0"].tx_bytes is None
    assert live2.ports["eth0"].rx_bytes is None
    assert live2.ecm_conn_count is None
    assert live2.load_1m is None
    assert live2.load_5m == 1.5
    assert live2.load_15m is None
    assert live2.free_storage_percent is None


def test_topology_tree_retained_for_two_missing_or_malformed_polls_then_dropped() -> (
    None
):
    """Test D2 keeps the last good topology tree for 2 bad polls, then drops on 3rd."""
    manager = _make_manager()
    base_apc: dict[str, object] = {
        "apc": {
            "assets": {
                "02:00:00:00:01:01": {
                    "model": "fwap-D",
                    "sysConfig": {"name": "Lab AP"},
                }
            }
        }
    }
    valid_payload: dict[str, object] = {
        "networkConfig": base_apc,
        "switchTopology": {
            "info": {
                "tree": [
                    {
                        "mac": "02:00:00:00:00:01",
                        "type": "box",
                        "children": [
                            {
                                "mac": "02:00:00:00:01:01",
                                "name": "Lab AP",
                                "type": "ap",
                                "children": [
                                    {
                                        "mac": "02:00:00:00:AA:01",
                                        "type": "device",
                                        "connectionType": "wireless",
                                        "ssid": "TestNet",
                                    }
                                ],
                            }
                        ],
                    }
                ]
            }
        },
    }

    # Poll 0: valid tree stored.
    manager.handle_refresh(valid_payload)
    assert len(manager.get_topology_tree()) == 1
    assert len(manager.get_wireless_connections()) == 1

    # Poll 1: missing switchTopology -> retained; raw _last_payload stays real poll.
    missing_payload: dict[str, object] = {"networkConfig": base_apc}
    manager.handle_refresh(missing_payload)
    assert "switchTopology" not in manager._last_payload
    assert len(manager.get_topology_tree()) == 1
    assert len(manager.get_wireless_connections()) == 1

    # Poll 2: malformed tree -> still retained (2nd consecutive bad poll).
    manager.handle_refresh(
        {"networkConfig": base_apc, "switchTopology": {"info": {"tree": "bad"}}}
    )
    assert len(manager.get_topology_tree()) == 1
    assert len(manager.get_wireless_connections()) == 1

    # Poll 3: missing again -> dropped on 3rd consecutive poll.
    manager.handle_refresh(missing_payload)
    assert manager.get_topology_tree() == ()
    assert manager.get_wireless_connections() == ()

    # Recovery poll resets the missing counter; other malformed shapes drop on 3rd.
    manager.handle_refresh(valid_payload)
    assert len(manager.get_topology_tree()) == 1

    for malformed in (
        {"networkConfig": base_apc, "switchTopology": "bad"},
        {"networkConfig": base_apc, "switchTopology": {"info": []}},
    ):
        manager.handle_refresh(malformed)
        assert len(manager.get_topology_tree()) == 1

    manager.handle_refresh(
        {"networkConfig": base_apc, "switchTopology": {"info": {"tree": []}}}
    )
    assert manager.get_topology_tree() == ()


def test_normalize_topology_port_d14() -> None:
    """Test D14 port normalization converts whole numbers and drops empty/null."""
    assert normalize_topology_port("2") == 2
    assert normalize_topology_port(" 3 ") == 3
    assert normalize_topology_port("0") == 0
    assert normalize_topology_port("eth3") == "eth3"
    assert normalize_topology_port("eth1.48") == "eth1.48"
    assert normalize_topology_port("ath01") == "ath01"
    assert normalize_topology_port("") is None
    assert normalize_topology_port("   ") is None
    assert normalize_topology_port(None) is None
    assert normalize_topology_port(True) is None
    assert normalize_topology_port("²") == "²"


def test_wired_topology_attachments_and_switch_uplinks() -> None:
    """Test D3/D4/D8/D10 wired attachments, uplink guards, and switch uplinks."""
    manager = _make_manager()
    payload: dict[str, object] = {
        "networkConfig": {
            "apc": {
                "assets": {
                    # Uppercase / dash-separated key tests normalized MAC matching.
                    "02-00-00-00-02-01": {
                        "model": "fwsw-B",
                        "sysConfig": {"name": "Core Switch (Asset)"},
                    },
                    "02:00:00:00:01:01": {
                        "model": "fwap-D",
                        "sysConfig": {"name": "Lab AP"},
                    },
                }
            }
        },
        "switchTopology": {
            "info": {
                "tree": [
                    {
                        "type": "box",
                        "name": "Router Box",
                        "mac": "02:00:00:00:00:01",
                        "parent_port": None,
                        "child_port": "",
                        "children": [
                            {
                                "type": "switch",
                                "name": "Core Switch (Tree)",
                                "mac": "02:00:00:00:02:01",
                                "connectionType": "wired",
                                "parent_port": "eth3",
                                "child_port": "1",
                                "children": [
                                    {
                                        "type": "device",
                                        "name": "NAS",
                                        "mac": "02:00:00:00:AA:01",
                                        "connectionType": "wired",
                                        "parent_port": " 3 ",
                                        "child_port": "",
                                    },
                                    {
                                        "type": "device",
                                        "name": "Uplink Host",
                                        "mac": "02:00:00:00:AA:02",
                                        "connectionType": "wired",
                                        "parent_port": "1",
                                        "child_port": "",
                                    },
                                    {
                                        "type": "switch",
                                        "name": "Desk Switch (Tree)",
                                        "mac": "02:00:00:00:03:01",
                                        "connectionType": "wired",
                                        "parent_port": "4",
                                        "child_port": "1",
                                        "children": [
                                            {
                                                "type": "device",
                                                "name": "Desk PC",
                                                "mac": "02:00:00:00:AA:03",
                                                "connectionType": "wired",
                                                "parent_port": "2",
                                            }
                                        ],
                                    },
                                    "malformed-child",
                                ],
                            },
                            {
                                "type": "ap",
                                "name": "Lab AP",
                                "mac": "02:00:00:00:01:01",
                                "parent_port": "eth2",
                                "child_port": "eth1.48",
                                "children": [
                                    {
                                        "type": "device",
                                        "name": "AP Wired Client",
                                        "mac": "02:00:00:00:AA:04",
                                        "connectionType": "wired",
                                        "parent_port": "eth0",
                                    }
                                ],
                            },
                            {
                                "type": "device",
                                "name": "Direct Box Client",
                                "mac": "02:00:00:00:AA:05",
                                "connectionType": "wired",
                                "parent_port": "eth3",
                            },
                        ],
                    }
                ]
            }
        },
    }

    manager.handle_refresh(payload)

    # Host under Core Switch (name prefers apc.assets).
    nas = manager.get_wired_attachment("02:00:00:00:aa:01")
    assert nas is not None
    assert nas.host_mac == "02:00:00:00:aa:01"
    assert nas.switch_mac == "02:00:00:00:02:01"
    assert nas.switch_asset_id == "02-00-00-00-02-01"
    assert nas.switch_name == "Core Switch (Asset)"
    assert nas.switch_port == 3

    # Host under Desk Switch (not in apc.assets -> falls back to tree node name).
    desk_pc = manager.get_wired_attachment("02:00:00:00:AA:03")
    assert desk_pc is not None
    assert desk_pc.switch_mac == "02:00:00:00:03:01"
    assert desk_pc.switch_asset_id is None
    assert desk_pc.switch_name == "Desk Switch (Tree)"
    assert desk_pc.switch_port == 2

    # Uplink port host, AP wired host, direct box host, missing host -> None.
    assert manager.get_wired_attachment("02:00:00:00:AA:02") is None
    assert manager.get_wired_attachment("02:00:00:00:AA:04") is None
    assert manager.get_wired_attachment("02:00:00:00:AA:05") is None
    assert manager.get_wired_attachment("02:00:00:00:AA:99") is None

    # Switch uplink for Core Switch (matched by normalized MAC).
    uplink = manager.get_switch_uplink("02-00-00-00-02-01")
    assert uplink is not None
    assert uplink.uplink_port == 1
    assert uplink.upstream_type == "box"
    assert uplink.upstream_mac == "02:00:00:00:00:01"
    assert uplink.upstream_name == "Router Box"
    assert uplink.upstream_port == "eth3"

    # D2 retention: 2 bad polls keep parsed attachments & uplinks; 3rd drops.
    missing: dict[str, object] = {"networkConfig": payload["networkConfig"]}
    manager.handle_refresh(missing)
    assert manager.get_wired_attachment("02:00:00:00:AA:01") is not None
    assert manager.get_switch_uplink("02-00-00-00-02-01") is not None

    manager.handle_refresh(
        {"networkConfig": payload["networkConfig"], "switchTopology": "bad"}
    )
    assert manager.get_wired_attachment("02:00:00:00:AA:01") is not None
    assert manager.get_switch_uplink("02-00-00-00-02-01") is not None

    manager.handle_refresh(missing)
    assert manager.get_wired_attachment("02:00:00:00:AA:01") is None
    assert manager.get_switch_uplink("02-00-00-00-02-01") is None
