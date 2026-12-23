import copy
from unittest.mock import AsyncMock, MagicMock

import pytest
from bboxpy import BboxException
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_OFF, STATE_ON, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from custom_components.bbox.const import DOMAIN

from .const import DEVICES, SERIAL_NUMBER, WIFI


@pytest.mark.asyncio
async def test_switch_wifi(
    hass: HomeAssistant, config_entry: ConfigEntry, router: AsyncMock, entity_id
):
    """Test that the Wi-Fi switch toggles correctly."""
    # --- Test Setup ---
    # Make a deep copy of the fixture data to allow modification in this test
    wifi_data = copy.deepcopy(WIFI)

    # Set initial state to OFF for the guest wifi
    wifi_data[0]["wireless"]["radio"]["guest"]["enable"] = 0
    router.return_value.wifi.async_get_wireless.return_value = wifi_data

    # Side effect of our mock to simulate the state change on the Bbox
    async def mock_set_wireless_guest(enable):
        wifi_data[0]["wireless"]["radio"]["guest"]["enable"] = 1 if enable else 0

    # Configure the mock to use the side effect
    router.return_value.wifi.async_set_wireless_guest.side_effect = (
        mock_set_wireless_guest
    )

    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    # --- Initial State Check ---
    state = hass.states.get(entity_id("switch", "wifi_guest"))
    assert state is not None
    assert state.state == STATE_OFF

    # --- Test Turn On ---
    # Simulate a service call to turn the switch on
    await hass.services.async_call(
        Platform.SWITCH,
        "turn_on",
        {"entity_id": entity_id("switch", "wifi_guest")},
        blocking=True,
    )
    state = hass.states.get(entity_id("switch", "wifi_guest"))

    # --- Assertions ---
    # The state should now be ON because the side_effect updated the data
    # and the turn_on method in the switch entity triggered a coordinator refresh.
    assert state.state == STATE_ON

    # Verify the mock was called correctly
    router.return_value.wifi.async_set_wireless_guest.assert_awaited_once_with(
        enable=True
    )


@pytest.mark.asyncio
async def test_switch_wps(
    hass: HomeAssistant, config_entry: ConfigEntry, router: AsyncMock, entity_id
):
    """Test that the WPS switch uses the wifi API."""
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    await hass.services.async_call(
        Platform.SWITCH,
        "turn_on",
        {"entity_id": entity_id("switch", "wps")},
        blocking=True,
    )
    router.return_value.wifi.async_set_wps.assert_awaited_once_with(enable=True)


async def test_switch_wifi_6(
    hass: HomeAssistant, config_entry: ConfigEntry, router: MagicMock, entity_id
) -> None:
    """Test the 6 GHz switch, created only when the Bbox has this radio."""
    wifi_data = copy.deepcopy(WIFI)
    wifi_data[0]["wireless"]["radio"]["6"] = {"enable": 1}
    router.return_value.wifi.async_get_wireless.return_value = wifi_data
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    target = {"entity_id": entity_id("switch", "wifi_6")}
    assert hass.states.get(target["entity_id"]).state == STATE_ON

    for service, enable in (("turn_off", 0), ("turn_on", 1)):
        await hass.services.async_call(Platform.SWITCH, service, target, blocking=True)
        router.return_value.async_request.assert_any_await(
            "wireless/6", method="put", params={"radio.enable": enable}
        )


async def test_switch_wifi_6_not_available(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    router: MagicMock,
    entity_registry: er.EntityRegistry,
) -> None:
    """Test the 6 GHz switch is not created without this radio."""
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    unique_id = f"{SERIAL_NUMBER}-wifi_6"
    assert entity_registry.async_get_entity_id("switch", DOMAIN, unique_id) is None


@pytest.mark.parametrize(
    ("service", "enable"), [("turn_on", True), ("turn_off", False)]
)
async def test_switch_device_parental_control(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    router: MagicMock,
    entity_registry: er.EntityRegistry,
    service: str,
    enable: bool,
) -> None:
    """Test the parental control of a connected device."""
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    mac = DEVICES[0]["hosts"]["list"][0]["macaddress"]
    unique_id = f"{SERIAL_NUMBER}_{mac.replace(':', '_')}_parental_control"
    entity = entity_registry.async_get_entity_id("switch", DOMAIN, unique_id)
    await hass.services.async_call(
        Platform.SWITCH, service, {"entity_id": entity}, blocking=True
    )

    api = router.return_value.parentalcontrol
    api.async_set_device_parental_control_state.assert_awaited_once_with(
        macaddress=mac, enable=enable
    )


@pytest.mark.parametrize("service", ["turn_on", "turn_off"])
async def test_switch_error(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    router: MagicMock,
    entity_id,
    caplog: pytest.LogCaptureFixture,
    service: str,
) -> None:
    """Test an error of the Bbox is logged."""
    router.return_value.wifi.async_set_wps.side_effect = BboxException("wps failure")
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    await hass.services.async_call(
        Platform.SWITCH,
        service,
        {"entity_id": entity_id("switch", "wps")},
        blocking=True,
    )
    assert "wps failure" in caplog.text
