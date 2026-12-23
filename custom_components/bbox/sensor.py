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


SENSOR_TYPES: tuple[BboxSensorDescription, ...] = (
    BboxSensorDescription(
        key="info.device.temperature.current",
        translation_key="system_temperature",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        icon="mdi:thermometer",
        # Some models (ex: F@st5688b) only report the temperature (in m°C) in the cpu data
        get_value=lambda self: _get_temperature(self.coordinator.data),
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
)


async def async_setup_entry(
    hass: HomeAssistant, entry: BBoxConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up sensor."""
    coordinator = entry.runtime_data
    entities = [BboxSensor(coordinator, description) for description in SENSOR_TYPES]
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
