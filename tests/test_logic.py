"""Pure-logic tests (no Home Assistant needed): parsing and presence."""
import importlib.util
import pathlib
import sys
import types
from datetime import datetime, timedelta, timezone

import pytest

_DIR = pathlib.Path(__file__).resolve().parents[1] / "custom_components" / "openwrt_presence"
_PKG = "_owp"


def _load():
    pkg = types.ModuleType(_PKG)
    pkg.__path__ = [str(_DIR)]
    sys.modules[_PKG] = pkg
    for name in ("parsing", "presence"):
        spec = importlib.util.spec_from_file_location(f"{_PKG}.{name}", _DIR / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[f"{_PKG}.{name}"] = mod
        spec.loader.exec_module(mod)
    return sys.modules[f"{_PKG}.parsing"], sys.modules[f"{_PKG}.presence"]


parsing, presence = _load()
NOW = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
AWAY = timedelta(minutes=5)
MAC = "92:5e:f6:a3:db:00"


def test_normalize_mac():
    assert parsing.normalize_mac("92:5E:F6:A3:DB:00") == MAC
    assert parsing.normalize_mac("92-5E-F6-A3-DB-00") == MAC
    assert parsing.normalize_mac(" 92:5e:f6:a3:db:00 ") == MAC
    assert parsing.normalize_mac("nonsense") == ""
    assert parsing.normalize_mac("92:5e:f6:a3:db") == ""


def test_parse_mac_list():
    assert parsing.parse_mac_list("92:5E:F6:A3:DB:00, aa:bb:cc:dd:ee:ff\n92:5e:f6:a3:db:00") == [
        MAC, "aa:bb:cc:dd:ee:ff"]
    with pytest.raises(ValueError):
        parsing.parse_mac_list("92:5e:f6:a3:db:00 xx")


def test_parse_hostapd():
    out = ('{"freq":2412,"clients":{"92:5E:F6:A3:DB:00":{"auth":true,"assoc":true}}}\n'
           '{"freq":5180,"clients":{"aa:bb:cc:dd:ee:ff":{"assoc":false},"11:22:33:44:55:66":{"assoc":true}}}\n'
           '{"clients":{}}')
    assert parsing.parse_hostapd_clients(out) == {MAC, "11:22:33:44:55:66"}
    assert parsing.parse_hostapd_clients("") == set()


def test_parse_iwinfo():
    out = "92:5E:F6:A3:DB:00  -50 dBm / -95 dBm (SNR 45)  100 ms ago\n\tRX: 1 Pkts.\n"
    assert parsing.parse_iwinfo_assoclist(out) == {MAC}


def test_parse_neigh():
    out = (
        "192.168.8.50 dev br-lan.1 lladdr 92:5e:f6:a3:db:00 REACHABLE\n"
        "192.168.8.51 dev br-lan.9 lladdr aa:bb:cc:dd:ee:ff DELAY\n"
        "192.168.8.52 dev br-lan.1 lladdr 11:22:33:44:55:66 STALE\n"
        "192.168.8.53 dev eth0 lladdr 22:22:33:44:55:66 REACHABLE\n"
        "192.168.8.54 dev br-lan.1 FAILED\n"
    )
    assert parsing.parse_neigh(out) == {MAC, "aa:bb:cc:dd:ee:ff"}


def test_consider_away():
    seen = {MAC: NOW - timedelta(minutes=4)}
    assert presence.is_home([MAC], seen, NOW, AWAY)
    seen = {MAC: NOW - timedelta(minutes=5)}
    assert not presence.is_home([MAC], seen, NOW, AWAY)
    assert not presence.is_home([MAC], {}, NOW, AWAY)


def test_compute_home_records_and_holds():
    last = {}
    assert presence.compute_home({"t": [MAC.upper()]}, [MAC], last, NOW, AWAY) == {"t": True}
    later = NOW + timedelta(minutes=3)
    assert presence.compute_home({"t": [MAC]}, [], last, later, AWAY) == {"t": True}
    later = NOW + timedelta(minutes=6)
    assert presence.compute_home({"t": [MAC]}, [], last, later, AWAY) == {"t": False}


def test_multiple_macs_any_counts():
    last = {}
    res = presence.compute_home({"t": [MAC, "aa:bb:cc:dd:ee:ff"]}, ["aa:bb:cc:dd:ee:ff"], last, NOW, AWAY)
    assert res == {"t": True}


def test_no_entity_without_config_and_unknown_ignored():
    last = {}
    assert presence.compute_home({}, [MAC, "aa:bb:cc:dd:ee:ff"], last, NOW, AWAY) == {}
    assert last == {}
    presence.compute_home({"t": [MAC]}, ["aa:bb:cc:dd:ee:ff"], last, NOW, AWAY)
    assert last == {}
