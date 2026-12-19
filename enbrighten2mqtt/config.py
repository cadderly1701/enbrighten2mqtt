"""Configuration loading for the bridge.

Values come from a YAML file and/or environment variables (env overrides file),
so the same image works as a standalone container (env) and as a Home Assistant
add-on (its run.sh maps add-on options to env). Device keys are normally fetched
automatically at startup by logging into the Enbrighten account (see
bootstrap_devices); an explicit `devices:` list or a pre-written devices.json
also works and skips the cloud entirely.
"""

from __future__ import annotations

import ipaddress
import json
import logging
import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml

log = logging.getLogger("enbrighten2mqtt.config")

MIN_ID_PREFIX = 8       # as much of a device id as the logs show


@dataclass
class MqttConfig:
    host: str = "localhost"
    port: int = 1883
    username: str | None = None
    password: str | None = None
    base_topic: str = "enbrighten2mqtt"
    discovery_prefix: str = "homeassistant"


@dataclass
class EnbrightenConfig:
    """Enbrighten account + where to find the (app-level) OEM credentials."""
    email: str | None = None
    password: str | None = None
    oem_creds: str = "secrets/oem.json"   # app constants (client_id, secrets...)
    devices_file: str = "devices.json"    # cache of fetched device keys
    refresh: str = "if_missing"           # if_missing | always | never


@dataclass
class DeviceConfig:
    dev_id: str
    ip: str
    local_key: str
    name: str = ""
    product_id: str = ""
    version: float | None = None


@dataclass
class Config:
    mqtt: MqttConfig = field(default_factory=MqttConfig)
    enbrighten: EnbrightenConfig = field(default_factory=EnbrightenConfig)
    devices: list[DeviceConfig] = field(default_factory=list)
    log_level: str = "INFO"
    # Seconds between LAN rescans for moved or new devices; 0 turns them off.
    discovery_interval: int = 300
    # Device id (or its first 8+ characters) -> the IP to reach it at.
    device_ips: dict[str, str] = field(default_factory=dict)
    # Device id (or its first 8+ characters) -> bulbs actually plugged in, for
    # controllers whose mask is longer than the strand (the eave lights report 144).
    device_bulbs: dict[str, int] = field(default_factory=dict)

    @classmethod
    def load(cls, path: str = "config.yaml") -> "Config":
        raw = {}
        if path and Path(path).exists():
            raw = yaml.safe_load(Path(path).read_text()) or {}
        mqtt = MqttConfig(**{**(raw.get("mqtt") or {}), **_env_mqtt()})
        enb = EnbrightenConfig(**{**(raw.get("enbrighten") or {}), **_env_enbrighten()})
        cfg = cls(
            mqtt=mqtt,
            enbrighten=enb,
            log_level=os.environ.get("LOG_LEVEL", raw.get("log_level", "INFO")),
            discovery_interval=int(os.environ.get(
                "DISCOVERY_INTERVAL", raw.get("discovery_interval", 300))),
            device_ips=parse_device_ips(
                os.environ.get("DEVICE_IPS") or raw.get("device_ips")),
            device_bulbs=parse_device_bulbs(
                os.environ.get("DEVICE_BULBS") or raw.get("device_bulbs")),
        )
        # Only devices listed explicitly in config are loaded here; a cached
        # devices.json (and, failing that, an automatic login) is resolved at
        # serve time by bootstrap_devices so the cloud step can run on startup.
        for d in (raw.get("devices") or []):
            cfg.devices.append(DeviceConfig(**d))
        return cfg


def parse_device_ips(spec) -> dict[str, str]:
    """Read pinned IPs: a mapping, or `id=ip` pairs in a list or comma-separated.

    A bad entry is logged and skipped, so a typo doesn't stop the other lights.
    """
    if isinstance(spec, dict):
        pairs = [(str(k), str(v)) for k, v in spec.items()]
    else:
        entries = spec if isinstance(spec, list) else str(spec or "").split(",")
        pairs = [(i, ip) for i, _, ip in
                 (str(e).partition("=") for e in entries if e and str(e).strip())]
    out: dict[str, str] = {}
    for dev_id, ip in pairs:
        dev_id, ip = dev_id.strip(), ip.strip()
        if len(dev_id) < MIN_ID_PREFIX:
            log.warning("ignoring device IP entry %r: give at least the first %d "
                        "characters of the device id, as id=ip",
                        f"{dev_id}={ip}", MIN_ID_PREFIX)
            continue
        try:
            out[dev_id] = str(ipaddress.IPv4Address(ip))
        except ValueError:
            log.warning("ignoring device IP entry %r: expected id=ip with an IPv4 "
                        "address", f"{dev_id}={ip}")
    return out


def parse_device_bulbs(spec) -> dict[str, int]:
    """Read bulb counts: a mapping, or `id=count` pairs in a list or comma-separated.

    A bad entry is logged and skipped, so a typo doesn't stop the other lights.
    """
    if isinstance(spec, dict):
        pairs = [(str(k), str(v)) for k, v in spec.items()]
    else:
        entries = spec if isinstance(spec, list) else str(spec or "").split(",")
        pairs = [(i, n) for i, _, n in
                 (str(e).partition("=") for e in entries if e and str(e).strip())]
    out: dict[str, int] = {}
    for dev_id, count in pairs:
        dev_id, count = dev_id.strip(), count.strip()
        if len(dev_id) < MIN_ID_PREFIX:
            log.warning("ignoring bulb count entry %r: give at least the first %d "
                        "characters of the device id, as id=count",
                        f"{dev_id}={count}", MIN_ID_PREFIX)
            continue
        if not count.isdigit() or int(count) < 1:
            log.warning("ignoring bulb count entry %r: expected id=count with a "
                        "whole number of bulbs", f"{dev_id}={count}")
            continue
        out[dev_id] = int(count)
    return out


def bulb_count_for(dev_id: str, counts: dict[str, int]) -> int | None:
    """The configured bulb count for a device, by full id or an 8+ character prefix."""
    for prefix, count in counts.items():
        if prefix == dev_id or (len(prefix) >= MIN_ID_PREFIX and dev_id.startswith(prefix)):
            return count
    return None


def pin_device_ip(device: DeviceConfig, pins: dict[str, str], all_ids) -> bool:
    """Set the device's IP if one is pinned for it. True if it was."""
    for prefix, ip in pins.items():
        if not device.dev_id.startswith(prefix):
            continue
        if prefix != device.dev_id and sum(i.startswith(prefix) for i in all_ids) > 1:
            log.warning("ignoring the IP pinned for %s: several devices match; use "
                        "the full id, such as %s", prefix, device.dev_id)
            continue
        device.ip = ip
        return True
    return False


def devices_from_json(path: str) -> list[DeviceConfig]:
    """Load DeviceConfig entries from a devices.json written by `login`."""
    if not Path(path).exists():
        return []
    # Ignore any ip in devices.json: it comes from the cloud (the device's WAN
    # address) and is never a usable LAN target, so always leave it blank and
    # let the bridge discover the LAN IP. Pin an IP with `device_ips` instead.
    return [
        DeviceConfig(
            dev_id=d["dev_id"], ip="", local_key=d["local_key"],
            name=d.get("name", ""), product_id=d.get("product_id", ""),
            version=_ver(d.get("version")))
        for d in json.loads(Path(path).read_text())
    ]


def _ver(v):
    try:
        return float(v) if v else None
    except (TypeError, ValueError):
        return None


def _env_mqtt() -> dict:
    out = {}
    for key, env in (("host", "MQTT_HOST"), ("username", "MQTT_USER"),
                     ("password", "MQTT_PASS"), ("base_topic", "MQTT_BASE_TOPIC"),
                     ("discovery_prefix", "MQTT_DISCOVERY_PREFIX")):
        if os.environ.get(env):
            out[key] = os.environ[env]
    if os.environ.get("MQTT_PORT"):
        out["port"] = int(os.environ["MQTT_PORT"])
    return out


def _env_enbrighten() -> dict:
    out = {}
    for key, env in (("email", "ENBRIGHTEN_EMAIL"), ("password", "ENBRIGHTEN_PASSWORD"),
                     ("oem_creds", "OEM_CREDS"), ("devices_file", "DEVICES_FILE"),
                     ("refresh", "DEVICES_REFRESH")):
        if os.environ.get(env):
            out[key] = os.environ[env]
    return out
