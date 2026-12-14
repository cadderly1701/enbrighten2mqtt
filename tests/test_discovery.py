"""LAN discovery: no scanner, no network."""

import socket
import threading
from types import SimpleNamespace

import pytest

from enbrighten2mqtt.local import discovery as D


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    D.forget()
    clock = {"t": 1000.0}
    monkeypatch.setattr(D.time, "time", lambda: clock["t"])
    yield clock
    D.forget()


def fake_scan(monkeypatch, results):
    scans = []

    def scan(want_ids, scantime):
        scans.append(want_ids)
        return results.pop(0) if results else {}
    monkeypatch.setattr(D, "_scan", scan)
    return scans


def test_recent_sighting_is_shared(monkeypatch):
    scans = fake_scan(monkeypatch, [{"a": {"ip": "10.0.0.1", "version": 3.5},
                                     "b": {"ip": "10.0.0.2", "version": 3.5}}])
    assert D.find_device_ip("a") == ("10.0.0.1", 3.5)
    assert D.find_device_ip("b") == ("10.0.0.2", 3.5)
    assert len(scans) == 1


def test_stale_ip_is_never_returned(monkeypatch, fresh):
    fake_scan(monkeypatch, [{"a": {"ip": "10.0.0.1", "version": 3.5}}, {}])
    assert D.find_device_ip("a")[0] == "10.0.0.1"
    fresh["t"] += 60
    assert D.find_device_ip("a") == (None, None)     # offline, not the old IP


def test_moved_device_gets_new_ip(monkeypatch, fresh):
    fake_scan(monkeypatch, [{"a": {"ip": "10.0.0.1", "version": 3.5}},
                            {"a": {"ip": "10.0.0.9", "version": 3.5}}])
    D.find_device_ip("a")
    fresh["t"] += 60
    assert D.find_device_ip("a")[0] == "10.0.0.9"


def test_other_devices_scan_does_not_hide_a_missing_one(monkeypatch):
    scans = fake_scan(monkeypatch, [{"a": {"ip": "10.0.0.1", "version": 3.5}},
                                    {"b": {"ip": "10.0.0.2", "version": 3.5}}])
    D.find_device_ip("a")
    assert D.find_device_ip("b")[0] == "10.0.0.2"    # a fresh scan, not a's cache
    assert scans == [["a"], ["b"]]


def test_full_scan_always_scans(monkeypatch):
    scans = fake_scan(monkeypatch, [{"a": {"ip": "10.0.0.1", "version": 3.5}},
                                    {"a": {"ip": "10.0.0.1", "version": 3.5}}])
    D.discover()
    D.discover()
    assert scans == [None, None]


# -- probing every interface --------------------------------------------------

def _addr(ip, netmask, family=socket.AF_INET):
    return SimpleNamespace(family=family, address=ip, netmask=netmask)


@pytest.fixture
def interfaces(monkeypatch):
    monkeypatch.setattr(D.psutil, "net_if_addrs", lambda: {
        "lo": [_addr("127.0.0.1", "255.0.0.0")],
        "eth0": [_addr("192.168.1.150", "255.255.252.0"),
                 _addr("fe80::1", None, socket.AF_INET6)],
        "eth0.30": [_addr("192.168.30.2", "255.255.255.0")],
        "tailscale0": [_addr("100.113.0.1", "255.255.255.255")]})


def test_interface_ips_skips_loopback_ipv6_and_vpn(interfaces):
    assert D._interface_ips() == ["192.168.1.150", "192.168.30.2"]


def test_scanner_can_list_interfaces():
    # Without psutil, tinytuya probes only from the default route's interface.
    assert D._scanner.PSULIBS


def test_scan_probes_limited_broadcast_from_every_interface(interfaces, monkeypatch):
    sent, closed, probed = {}, [], threading.Event()

    def send(ifaces):
        for ip, iface in ifaces.items():
            sent[ip] = iface["broadcast"]
            iface["socket"] = SimpleNamespace(close=lambda ip=ip: closed.append(ip))
        probed.set()

    def devices(**_kw):
        assert probed.wait(2)       # sent while the scanner is listening
        return {"a": {"ip": "192.168.30.9", "version": "3.5"}}
    monkeypatch.setattr(D, "_PROBE_DELAY", 0)
    monkeypatch.setattr(D._scanner, "send_discovery_request", send)
    monkeypatch.setattr(D._scanner, "devices", devices)
    assert D._scan(None, 1) == {"a": {"ip": "192.168.30.9", "version": 3.5}}
    assert sent == {"192.168.1.150": "255.255.255.255",
                    "192.168.30.2": "255.255.255.255"}
    assert sorted(closed) == ["192.168.1.150", "192.168.30.2"]


def test_failed_probe_does_not_fail_the_scan(monkeypatch):
    def broken():
        raise OSError("no interfaces")
    monkeypatch.setattr(D.psutil, "net_if_addrs", broken)
    monkeypatch.setattr(D._scanner, "devices",
                        lambda **_kw: {"a": {"ip": "10.0.0.1", "version": "3.5"}})
    assert D._scan(None, 1) == {"a": {"ip": "10.0.0.1", "version": 3.5}}
