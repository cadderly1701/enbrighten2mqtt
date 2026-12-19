"""Config loading / device bootstrap (offline, no cloud or LAN)."""

import json
import os
from pathlib import Path

from enbrighten2mqtt.config import (Config, DeviceConfig, devices_from_json,
                                    parse_device_ips, pin_device_ip)
from enbrighten2mqtt.mqtt.bridge import bootstrap_devices


def test_env_overrides_file(monkeypatch, tmp_path):
    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text("mqtt:\n  host: fromfile\n")
    monkeypatch.setenv("MQTT_HOST", "fromenv")
    monkeypatch.setenv("MQTT_PORT", "8883")
    monkeypatch.setenv("ENBRIGHTEN_EMAIL", "a@b.com")
    monkeypatch.setenv("ENBRIGHTEN_PASSWORD", "pw")
    monkeypatch.setenv("DEVICES_REFRESH", "always")
    cfg = Config.load(str(cfg_file))
    assert cfg.mqtt.host == "fromenv"          # env beats file
    assert cfg.mqtt.port == 8883
    assert cfg.enbrighten.email == "a@b.com"
    assert cfg.enbrighten.password == "pw"
    assert cfg.enbrighten.refresh == "always"


def test_devices_from_json_ignores_cloud_ip(tmp_path):
    p = tmp_path / "devices.json"
    p.write_text(json.dumps([{
        "dev_id": "eb123", "local_key": "0123456789abcdef",
        "name": "Light", "product_id": "pid", "ip": "203.0.113.5",  # WAN ip
        "version": "3.5"}]))
    devs = devices_from_json(str(p))
    assert len(devs) == 1
    assert devs[0].ip == ""                     # cloud WAN ip is dropped
    assert devs[0].dev_id == "eb123"
    assert devs[0].version == 3.5


def test_bootstrap_no_login_when_cache_present(tmp_path, monkeypatch):
    p = tmp_path / "devices.json"
    p.write_text(json.dumps([{"dev_id": "eb1", "local_key": "k", "name": "L"}]))
    monkeypatch.delenv("ENBRIGHTEN_EMAIL", raising=False)
    cfg = Config.load(str(tmp_path / "none.yaml"))
    cfg.enbrighten.devices_file = str(p)
    cfg.enbrighten.refresh = "if_missing"
    # No credentials + cache present -> returns cache, never touches the network.
    devs = bootstrap_devices(cfg)
    assert [d.dev_id for d in devs] == ["eb1"]


def test_bootstrap_refresh_never_skips_login(tmp_path):
    cfg = Config.load(str(tmp_path / "none.yaml"))
    cfg.enbrighten.email = "a@b.com"
    cfg.enbrighten.password = "pw"
    cfg.enbrighten.refresh = "never"
    cfg.enbrighten.devices_file = str(tmp_path / "missing.json")
    # refresh=never + missing cache -> no login attempted, empty list.
    assert bootstrap_devices(cfg) == []


def test_discovery_interval(monkeypatch, tmp_path):
    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text("discovery_interval: 120\n")
    assert Config.load(str(cfg_file)).discovery_interval == 120
    monkeypatch.setenv("DISCOVERY_INTERVAL", "0")
    assert Config.load(str(cfg_file)).discovery_interval == 0


def test_device_ips_from_env_or_file(monkeypatch, tmp_path):
    monkeypatch.delenv("DEVICE_IPS", raising=False)
    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text("mqtt: {}\n")
    assert Config.load(str(cfg_file)).device_ips == {}
    cfg_file.write_text("device_ips:\n  ebaaaaaa: 10.0.0.1\n")
    assert Config.load(str(cfg_file)).device_ips == {"ebaaaaaa": "10.0.0.1"}
    cfg_file.write_text("device_ips:\n  - ebaaaaaa=10.0.0.1\n")
    assert Config.load(str(cfg_file)).device_ips == {"ebaaaaaa": "10.0.0.1"}
    monkeypatch.setenv("DEVICE_IPS", " ebbbbbbb = 10.0.0.2 ,, ebcccccc=10.0.0.3")
    assert Config.load(str(cfg_file)).device_ips == {
        "ebbbbbbb": "10.0.0.2", "ebcccccc": "10.0.0.3"}


def test_bad_device_ips_are_skipped_not_fatal(caplog):
    spec = "ebaaaaaa 10.0.0.1,eb1=10.0.0.1,ebbbbbbb=nope,ebcccccc=,ebdddddd=10.0.0.4"
    assert parse_device_ips(spec) == {"ebdddddd": "10.0.0.4"}
    assert len(caplog.records) == 4


def test_pin_device_ip_by_prefix():
    d = DeviceConfig("ebaaaaaa11", "", "k")
    assert not pin_device_ip(d, {"ebbbbbbb": "10.0.0.2"}, ["ebaaaaaa11"])
    assert d.ip == ""
    assert pin_device_ip(d, {"ebaaaaaa": "10.0.0.1"}, ["ebaaaaaa11", "ebbbbbbb22"])
    assert d.ip == "10.0.0.1"


def test_ambiguous_prefix_is_skipped_but_full_id_works(caplog):
    ids = ["ebaaaaaa11", "ebaaaaaa22"]
    d = DeviceConfig(ids[0], "", "k")
    assert not pin_device_ip(d, {"ebaaaaaa": "10.0.0.1"}, ids)
    assert "several devices match" in caplog.text
    assert pin_device_ip(d, {"ebaaaaaa": "10.0.0.1", ids[0]: "10.0.0.2"}, ids)
    assert d.ip == "10.0.0.2"


def test_device_bulbs_from_env_or_file(monkeypatch, tmp_path):
    monkeypatch.delenv("DEVICE_BULBS", raising=False)
    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text("mqtt: {}\n")
    assert Config.load(str(cfg_file)).device_bulbs == {}
    cfg_file.write_text("device_bulbs:\n  ebaaaaaa: 72\n")
    assert Config.load(str(cfg_file)).device_bulbs == {"ebaaaaaa": 72}
    monkeypatch.setenv("DEVICE_BULBS", "ebbbbbbb=36, ebcccccc = 24")
    assert Config.load(str(cfg_file)).device_bulbs == {"ebbbbbbb": 36, "ebcccccc": 24}


def test_bad_device_bulbs_are_skipped_not_fatal(caplog):
    from enbrighten2mqtt.config import parse_device_bulbs
    spec = "eb1=72,ebaaaaaa=lots,ebbbbbbb=0,ebcccccc=72"
    assert parse_device_bulbs(spec) == {"ebcccccc": 72}
    assert len(caplog.records) == 3
