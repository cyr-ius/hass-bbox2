"""The tests for the bbox component."""

from collections.abc import Callable, Generator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.config_entries import SOURCE_USER, ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.bbox.const import DOMAIN

from .const import (
    CPU,
    DEVICES,
    INFO,
    LAN_STATS,
    LEDS,
    MEM,
    MOCK_USER_INPUT,
    PARENTALCONTROL,
    SERIAL_NUMBER,
    SERVICES,
    SPEEDTEST_INFOS,
    VOIP,
    WAN_DIAGS,
    WAN_IP,
    WAN_IP_STATS,
    WIFI,
    WPS,
)


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Enable custom integrations for hass."""
    yield


@pytest.fixture(autouse=True)
def no_delay_after_toggle() -> Generator[None]:
    """Do not wait for the Bbox to apply the change after toggling a switch."""
    with patch(
        "custom_components.bbox.switch.BboxSwitch.waiting_delay_after_toggle", 0
    ):
        yield


@pytest.fixture(name="entity_id")
def get_entity_id(entity_registry: er.EntityRegistry) -> Callable[[str, str], str]:
    """Return a function finding an entity by key, whatever its translated name."""

    def _entity_id(platform: str, key: str) -> str:
        unique_id = f"{SERIAL_NUMBER}-{key}"
        entity_id = entity_registry.async_get_entity_id(platform, DOMAIN, unique_id)
        assert entity_id is not None, f"{platform} {unique_id} is not registered"
        return entity_id

    return _entity_id


@pytest.fixture(name="router")
def mock_router() -> Generator[MagicMock | AsyncMock]:
    """Mock a successful connection."""
    with patch("custom_components.bbox.coordinator.Bbox") as mock:
        instance = mock.return_value
        instance.open = AsyncMock()
        instance.async_login = AsyncMock(return_value=True)
        instance.device.async_get_bbox_info = AsyncMock(return_value=INFO)
        instance.device.async_get_bbox_mem = AsyncMock(return_value=MEM)
        instance.device.async_get_bbox_led = AsyncMock(return_value=LEDS)
        instance.device.async_get_bbox_cpu = AsyncMock(return_value=CPU)
        instance.device.async_reboot = AsyncMock()
        instance.lan.async_get_connected_devices = AsyncMock(return_value=DEVICES)
        instance.lan.async_get_lan_stats = AsyncMock(return_value=LAN_STATS)
        instance.services.async_get_bbox_services = AsyncMock(return_value=SERVICES)
        instance.wan.async_get_wan_diags = AsyncMock(return_value=WAN_DIAGS)
        instance.async_request = AsyncMock(return_value=VOIP)
        instance.wan.async_get_wan_ip_stats = AsyncMock(return_value=WAN_IP_STATS)
        instance.parentalcontrol.async_get_parental_control_service_state = AsyncMock(
            return_value=PARENTALCONTROL,
        )
        instance.parentalcontrol.async_set_parental_control_service_state = AsyncMock()
        instance.parentalcontrol.async_set_device_parental_control_state = AsyncMock()
        instance.wifi.async_get_wps = AsyncMock(return_value=WPS)
        instance.wifi.async_get_wireless = AsyncMock(return_value=WIFI)
        instance.wan.async_get_wan_ip = AsyncMock(return_value=WAN_IP)
        instance.wifi.async_set_wps = AsyncMock()
        instance.wifi.async_set_wireless = AsyncMock()
        instance.wifi.async_set_wireless_24 = AsyncMock()
        instance.wifi.async_set_wireless_5 = AsyncMock()
        instance.wifi.async_set_wireless_guest = AsyncMock()
        instance.speedtest.async_get_speedtest_infos = AsyncMock(
            return_value=SPEEDTEST_INFOS
        )
        instance.close = AsyncMock()
        yield mock


@pytest.fixture(name="config_entry")
def get_config_entry(hass: HomeAssistant) -> ConfigEntry:
    """Create and register mock config entry."""
    config_entry = MockConfigEntry(
        domain=DOMAIN,
        source=SOURCE_USER,
        data=MOCK_USER_INPUT,
        unique_id="1",
        options={},
        entry_id="123456",
    )
    config_entry.add_to_hass(hass)
    return config_entry
