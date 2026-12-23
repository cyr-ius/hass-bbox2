"""Tests for the Bbox sensor platform."""

from collections.abc import Generator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from bboxpy import BboxException, ServiceNotFoundError
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from .const import SERIAL_NUMBER


@pytest.mark.asyncio
async def test_sensors_state(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    router: Generator[AsyncMock | MagicMock],
    entity_id,
):
    """Test the state of various sensors."""
    # Setup the integration
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    # --- Test IP Address Sensor (simple value from API) ---
    # This sensor directly reflects the value from the API
    state = hass.states.get(entity_id("sensor", "wan_ip.wan.ip.address"))
    assert state is not None
    assert state.state == "176.0.0.0"

    # --- Test Downloaded Sensor (value processed by a function) ---
    # This sensor's value is calculated from the API data
    state = hass.states.get(entity_id("sensor", "wan_ip_stats.wan.ip.stats.rx.bytes"))
    assert state is not None
    # From wan_ip_stats.json, rx.bytes is "602044620".
    # The value_fn is lambda x: round(float(x) / 1000, 2) -> 602044.62
    assert float(state.state) == 602044.62

    # --- Test Memory Free Sensor (value calculated from multiple API data points) ---
    # This sensor's value is computed using a custom get_value function
    state = hass.states.get(entity_id("sensor", "memory.device.mem.free"))
    assert state is not None
    # From memory.json, free is 114310 and total is 214000.
    # The get_value function calculates (free * 100) / total
    assert float(state.state) == 53.4245373658048


@pytest.mark.asyncio
async def test_temperature_from_cpu(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    router: Generator[AsyncMock | MagicMock],
    entity_id,
):
    """Test the temperature falls back on the cpu data (F@st5688b)."""
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get(entity_id("sensor", "info.device.temperature.current"))
    assert state is not None
    # cpu.json reports 46407 m°C
    assert float(state.state) == 46.4


@pytest.mark.asyncio
async def test_sensors_missing_values(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    router: MagicMock,
    entity_id,
):
    """Test the sensors do not fail when the Bbox does not report a value."""
    router.return_value.speedtest.async_get_speedtest_infos.return_value = [
        {"speedtest": {"latestmeasurements": {"download": [{"speed": None}]}}}
    ]
    router.return_value.device.async_get_bbox_cpu.side_effect = BboxException("404")

    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert (
        hass.states.get(entity_id("sensor", "wan_ip.wan.ip.address")).state
        == "176.0.0.0"
    )
    assert (
        hass.states.get(entity_id("sensor", "info.device.temperature.current")).state
        == "unknown"
    )


@pytest.mark.asyncio
async def test_speedtest_not_supported_requested_once(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    router: MagicMock,
):
    """Test an unsupported speedtest module is not requested at each refresh."""
    speedtest = router.return_value.speedtest.async_get_speedtest_infos
    speedtest.side_effect = ServiceNotFoundError(404, {})

    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    await config_entry.runtime_data.async_refresh()

    assert speedtest.await_count == 1


async def test_optional_services_sensors(
    hass: HomeAssistant, config_entry: ConfigEntry, router: MagicMock, entity_id
) -> None:
    """Test the sensors created only when the Bbox provides the service."""
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    def state(key: str) -> str:
        return hass.states.get(entity_id("sensor", key)).state

    # The values in error are ignored
    assert float(state("wan_diags.diags.ping")) == 5
    assert state("wan_diags.diags.dns") == "unknown"
    assert state("voip.voip.0.callstate") == "Idle"
    assert state("voip.voip.0.notanswered") == "1"
    assert state("voip.voip.0.message_count") == "2"
    assert state("services.services.nat.nbrules") == "3"

    connected = hass.states.get(entity_id("sensor", "devices.hosts.active_count"))
    assert connected.state == "2"
    assert connected.attributes["total_known"] == 3
    assert connected.attributes["Ethernet"] == 1


async def test_optional_services_not_supported(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    router: MagicMock,
    entity_registry: er.EntityRegistry,
) -> None:
    """Test the integration loads without the services missing on older models."""
    error = ServiceNotFoundError(404, {})
    bbox = router.return_value
    bbox.async_request.side_effect = error
    bbox.lan.async_get_lan_stats.side_effect = error
    bbox.services.async_get_bbox_services.side_effect = error
    bbox.wan.async_get_wan_diags.side_effect = error

    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert config_entry.state is ConfigEntryState.LOADED
    keys = {
        entry.unique_id.removeprefix(f"{SERIAL_NUMBER}-")
        for entry in er.async_entries_for_config_entry(
            entity_registry, config_entry.entry_id
        )
    }
    assert "wan_ip.wan.ip.address" in keys
    assert not {
        key
        for key in keys
        if key.startswith(("voip", "services", "wan_diags", "lan_stats", "cpu_usage"))
    }


async def test_lan_bandwidth(
    hass: HomeAssistant, config_entry: ConfigEntry, router: MagicMock, entity_id
) -> None:
    """Test the LAN speed is the sum of the ports, ignoring the missing values."""
    # These sensors are disabled by default
    with patch(
        "homeassistant.helpers.entity.Entity.entity_registry_enabled_default", True
    ):
        await hass.config_entries.async_setup(config_entry.entry_id)
        await hass.async_block_till_done()

    for direction, expected in (("rx", 150.5), ("tx", 10)):
        key = f"lan_stats.lan.stats.{direction}.bandwidth"
        assert float(hass.states.get(entity_id("sensor", key)).state) == expected


async def test_cpu_usage(
    hass: HomeAssistant, config_entry: ConfigEntry, router: MagicMock, entity_id
) -> None:
    """Test the CPU usage is computed between two refreshes."""

    def cpu(total: int | str, idle: int) -> list:
        return [{"device": {"cpu": {"time": {"total": total, "idle": idle}}}}]

    get_cpu = router.return_value.device.async_get_bbox_cpu
    # First refresh: average since the boot
    get_cpu.return_value = cpu(100, 300)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    sensor = entity_id("sensor", "cpu_usage")
    assert float(hass.states.get(sensor).state) == 25

    for value, expected in (
        (cpu(150, 350), "50.0"),
        # The counters restart from zero after a reboot
        (cpu(10, 90), "10.0"),
        (cpu("invalid", 90), "unknown"),
    ):
        get_cpu.return_value = value
        await config_entry.runtime_data.async_refresh()
        await hass.async_block_till_done()
        assert hass.states.get(sensor).state == expected
