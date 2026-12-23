"""The tests for the bbox component."""

from unittest.mock import MagicMock

import pytest
from bboxpy import BboxException
from homeassistant.components.button import DOMAIN as BUTTON_DOMAIN
from homeassistant.components.button import SERVICE_PRESS
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import HomeAssistant


async def _press(hass: HomeAssistant, entity_id: str) -> None:
    await hass.services.async_call(
        BUTTON_DOMAIN, SERVICE_PRESS, {ATTR_ENTITY_ID: entity_id}, blocking=True
    )
    await hass.async_block_till_done()


async def test_reboot(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    router: MagicMock,
    entity_id,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Test reboot button."""
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    reboot = router.return_value.device.async_reboot
    await _press(hass, entity_id("button", "restart"))
    reboot.assert_awaited_once_with()

    reboot.side_effect = BboxException("reboot failure")
    await _press(hass, entity_id("button", "restart"))
    assert "reboot failure" in caplog.text


async def test_refresh(
    hass: HomeAssistant, config_entry: ConfigEntry, router: MagicMock, entity_id
) -> None:
    """Test refresh button."""
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    get_info = router.return_value.device.async_get_bbox_info
    get_info.reset_mock()
    await _press(hass, entity_id("button", "refresh"))
    get_info.assert_awaited_once_with()
