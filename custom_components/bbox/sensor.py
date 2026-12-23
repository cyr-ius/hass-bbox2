"""Support for Bbox sensors."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    UnitOfDataRate,
    UnitOfInformation,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.typing import StateType

from . import BBoxConfigEntry
from .entity import BboxEntity
from .helpers import finditem


@dataclass(frozen=True)
class BboxSensorDescription(SensorEntityDescription):
    """Describes a sensor."""

    get_value: Callable[..., Any] | None = None
    value_fn: Callable[..., StateType] | None = None
    extra_state_attributes_fn: Callable[[dict[str, Any]], dict[str, Any]] | None = None
    required_key: str | None = None


def _to_float(value: Any) -> float | None:
    """Convert a value to float, None if the value is missing or not numeric."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _get_temperature(data: dict[str, Any]) -> float | None:
    """Return the temperature in °C."""
    if (
        temperature := _to_float(finditem(data, "info.device.temperature.current"))
    ) is not None:
        return temperature
    if (
        temperature := _to_float(finditem(data, "cpu.device.cpu.temperature.main"))
    ) is not None:
        return round(temperature / 1000, 1)
    return None


def _get_connected_devices_count(data: dict[str, Any]) -> int | None:
    """Return number of currently active hosts."""
    hosts = finditem(data, "devices.hosts.list")
    if not isinstance(hosts, list):
        return None
    return sum(1 for host in hosts if host.get("active") == 1)


def _get_connected_devices_attrs(data: dict[str, Any]) -> dict[str, Any]:
    """Return breakdown of active hosts by link type."""
    hosts = finditem(data, "devices.hosts.list")
    if not isinstance(hosts, list):
        return {}
    active = [host for host in hosts if host.get("active") == 1]
    breakdown: dict[str, int] = {}
    for host in active:
        link = host.get("link") or "Unknown"
        breakdown[link] = breakdown.get(link, 0) + 1
    return {
        "total_known": len(hosts),
        **breakdown,
    }


def _get_diag_latency_ms(data: dict[str, Any], diag_type: str) -> float | None:
    """Return average WAN diagnostic latency in milliseconds."""
    entries = finditem(data, f"wan_diags.diags.{diag_type}")
    if not isinstance(entries, list):
        return None
    values = [
        _to_float(item.get("average"))
        for item in entries
        if isinstance(item, dict)
        and item.get("status") == "OK"
        and _to_float(item.get("average"))
    ]
    valid = [v for v in values if v is not None and v > 0]
    if not valid:
        return None
    return round(sum(valid) / len(valid) / 1000, 2)


def _get_lan_bandwidth(data: dict[str, Any], direction: str) -> float | None:
    """Return aggregated LAN bandwidth across all Ethernet ports in kbit/s."""
    ports = finditem(data, "lan_stats.lan.stats.port")
    if not isinstance(ports, list):
        return None
    total = 0.0
    for port in ports:
        bw = _to_float(port.get(direction, {}).get("bandwidth"))
        if bw is not None:
            total += bw
    return round(total, 1)


SENSOR_TYPES: tuple[BboxSensorDescription, ...] = (
    BboxSensorDescription(
        key="info.device.temperature.current",
        translation_key="system_temperature",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        icon="mdi:thermometer",
        # Some models (ex: F@st5688b) only report the temperature in the cpu data,
        # in m°C
        get_value=lambda self: _get_temperature(self.coordinator.data),
        state_class=SensorStateClass.MEASUREMENT,
    ),
    BboxSensorDescription(
        key="cpu_usage",
        translation_key="cpu_usage",
        native_unit_of_measurement=PERCENTAGE,
        icon="mdi:cpu-64-bit",
        get_value=lambda self: self.coordinator.data.get("cpu_usage"),
        state_class=SensorStateClass.MEASUREMENT,
        required_key="cpu.device.cpu.time",
    ),
    BboxSensorDescription(
        key="devices.hosts.active_count",
        translation_key="connected_devices",
        icon="mdi:devices",
        get_value=lambda self: _get_connected_devices_count(self.coordinator.data),
        extra_state_attributes_fn=_get_connected_devices_attrs,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    BboxSensorDescription(
        key="wan_ip_stats.wan.ip.stats.rx.bytes",
        translation_key="downloaded",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.KILOBYTES,
        icon="mdi:download-network",
        value_fn=lambda x: round(float(x) / 1000, 2),
        state_class=SensorStateClass.TOTAL_INCREASING,
    ),
    BboxSensorDescription(
        key="wan_ip_stats.wan.ip.stats.rx.packetsdiscards",
        translation_key="download_discard_packet",
        icon="mdi:upload-network",
    ),
    BboxSensorDescription(
        key="wan_ip_stats.wan.ip.stats.rx.packetserrors",
        translation_key="download_error_packet",
        icon="mdi:upload-network",
    ),
    BboxSensorDescription(
        key="wan_ip_stats.wan.ip.stats.rx.bandwidth",
        translation_key="download_speed",
        device_class=SensorDeviceClass.DATA_RATE,
        icon="mdi:upload-network",
        value_fn=lambda x: float(x),
        native_unit_of_measurement=UnitOfDataRate.KILOBITS_PER_SECOND,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    BboxSensorDescription(
        key="wan_ip_stats.wan.ip.stats.rx.occupation",
        translation_key="download_bandwidth_occupation",
        device_class=SensorDeviceClass.POWER_FACTOR,
        icon="mdi:upload-network",
        get_value=lambda self: (
            float(
                finditem(
                    self.coordinator.data, "wan_ip_stats.wan.ip.stats.rx.bandwidth"
                )
            )
            * 100
            / float(
                finditem(
                    self.coordinator.data, "wan_ip_stats.wan.ip.stats.rx.maxBandwidth"
                )
            )
        ),
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    BboxSensorDescription(
        key="wan_ip_stats.wan.ip.stats.tx.bytes",
        translation_key="uploaded",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.KILOBYTES,
        icon="mdi:upload-network",
        value_fn=lambda x: round(float(x) / 1000, 2),
        state_class=SensorStateClass.TOTAL_INCREASING,
    ),
    BboxSensorDescription(
        key="wan_ip_stats.wan.ip.stats.tx.packetsdiscards",
        translation_key="upload_discard_packet",
        icon="mdi:upload-network",
    ),
    BboxSensorDescription(
        key="wan_ip_stats.wan.ip.stats.tx.packetserrors",
        translation_key="upload_error_packet",
        icon="mdi:upload-network",
    ),
    BboxSensorDescription(
        key="wan_ip_stats.wan.ip.stats.tx.bandwidth",
        translation_key="upload_speed",
        device_class=SensorDeviceClass.DATA_RATE,
        icon="mdi:upload-network",
        value_fn=lambda x: float(x),
        native_unit_of_measurement=UnitOfDataRate.KILOBITS_PER_SECOND,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    BboxSensorDescription(
        key="wan_ip_stats.wan.ip.stats.tx.occupation",
        translation_key="upload_bandwidth_occupation",
        device_class=SensorDeviceClass.POWER_FACTOR,
        icon="mdi:upload-network",
        get_value=lambda self: (
            float(
                finditem(
                    self.coordinator.data, "wan_ip_stats.wan.ip.stats.tx.bandwidth"
                )
            )
            * 100
            / float(
                finditem(
                    self.coordinator.data, "wan_ip_stats.wan.ip.stats.tx.maxBandwidth"
                )
            )
        ),
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    BboxSensorDescription(
        key="wan_ip.wan.ip.address",
        translation_key="ip_address",
        icon="mdi:wan",
    ),
    BboxSensorDescription(
        key="wan_ip.wan.ip.ip6address.0.ipaddress",
        translation_key="ipv6_address",
        icon="mdi:wan",
    ),
    BboxSensorDescription(
        key="info.device.numberofboots",
        translation_key="boot_counter",
        icon="mdi:counter",
    ),
    BboxSensorDescription(
        key="info.device.uptime",
        translation_key="uptime",
        icon="mdi:clock",
        state_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.SECONDS,
    ),
    BboxSensorDescription(
        key="memory.device.mem.free",
        translation_key="memory_free",
        device_class=SensorDeviceClass.POWER_FACTOR,
        icon="mdi:gauge",
        get_value=lambda self: (
            int(finditem(self.coordinator.data, "memory.device.mem.free") * 100)
            / int(finditem(self.coordinator.data, "memory.device.mem.total"))
        ),
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    BboxSensorDescription(
        key="speedtest_infos.speedtest.latestmeasurements.download.0.speed",
        translation_key="speedtest_download",
        icon="mdi:speedometer",
        device_class=SensorDeviceClass.DATA_RATE,
        value_fn=lambda x: _to_float(x),
        native_unit_of_measurement=UnitOfDataRate.KILOBITS_PER_SECOND,
        state_class=SensorStateClass.MEASUREMENT,
        entity_registry_enabled_default=False,
    ),
    BboxSensorDescription(
        key="wan_diags.diags.ping",
        translation_key="wan_ping_latency",
        icon="mdi:lan-pending",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MILLISECONDS,
        get_value=lambda self: _get_diag_latency_ms(self.coordinator.data, "ping"),
        state_class=SensorStateClass.MEASUREMENT,
        required_key="wan_diags.diags.ping",
    ),
    BboxSensorDescription(
        key="wan_diags.diags.dns",
        translation_key="wan_dns_latency",
        icon="mdi:dns",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MILLISECONDS,
        get_value=lambda self: _get_diag_latency_ms(self.coordinator.data, "dns"),
        state_class=SensorStateClass.MEASUREMENT,
        required_key="wan_diags.diags.dns",
    ),
    BboxSensorDescription(
        key="voip.voip.0.callstate",
        translation_key="voip_call_state",
        icon="mdi:phone",
        required_key="voip.voip.0",
    ),
    BboxSensorDescription(
        key="voip.voip.0.notanswered",
        translation_key="voip_missed_calls",
        icon="mdi:phone-missed",
        state_class=SensorStateClass.MEASUREMENT,
        required_key="voip.voip.0",
    ),
    BboxSensorDescription(
        key="voip.voip.0.message_count",
        translation_key="voip_voicemail_count",
        icon="mdi:voicemail",
        state_class=SensorStateClass.MEASUREMENT,
        required_key="voip.voip.0",
    ),
    BboxSensorDescription(
        key="services.services.nat.nbrules",
        translation_key="nat_rules_count",
        icon="mdi:router-network",
        state_class=SensorStateClass.MEASUREMENT,
        required_key="services.services.nat",
    ),
    BboxSensorDescription(
        key="lan_stats.lan.stats.rx.bandwidth",
        translation_key="lan_rx_bandwidth",
        icon="mdi:ethernet",
        device_class=SensorDeviceClass.DATA_RATE,
        native_unit_of_measurement=UnitOfDataRate.KILOBITS_PER_SECOND,
        get_value=lambda self: _get_lan_bandwidth(self.coordinator.data, "rx"),
        state_class=SensorStateClass.MEASUREMENT,
        required_key="lan_stats.lan.stats.port",
        entity_registry_enabled_default=False,
    ),
    BboxSensorDescription(
        key="lan_stats.lan.stats.tx.bandwidth",
        translation_key="lan_tx_bandwidth",
        icon="mdi:ethernet",
        device_class=SensorDeviceClass.DATA_RATE,
        native_unit_of_measurement=UnitOfDataRate.KILOBITS_PER_SECOND,
        get_value=lambda self: _get_lan_bandwidth(self.coordinator.data, "tx"),
        state_class=SensorStateClass.MEASUREMENT,
        required_key="lan_stats.lan.stats.port",
        entity_registry_enabled_default=False,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: BBoxConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up sensor."""
    coordinator = entry.runtime_data
    entities = [
        BboxSensor(coordinator, description)
        for description in SENSOR_TYPES
        if description.required_key is None
        or finditem(coordinator.data, description.required_key) is not None
    ]
    async_add_entities(entities)


class BboxSensor(BboxEntity, SensorEntity):
    """Representation of a sensor."""

    @property
    def native_value(self):
        """Return sensor state."""
        try:
            raw_value = (
                self.entity_description.get_value(self)
                if self.entity_description.get_value is not None
                else finditem(self.coordinator.data, self.entity_description.key)
            )
            return (
                self.entity_description.value_fn(raw_value)
                if self.entity_description.value_fn is not None
                else raw_value
            )
        except (TypeError, ValueError, ZeroDivisionError):
            # Value missing or not supported by this Bbox model
            return None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return extra state attributes if defined."""
        if self.entity_description.extra_state_attributes_fn is not None:
            return self.entity_description.extra_state_attributes_fn(
                self.coordinator.data
            )
        return None
