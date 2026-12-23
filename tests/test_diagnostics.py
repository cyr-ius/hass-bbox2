"""Tests for the Bbox diagnostics."""

import inspect
import json
from unittest.mock import AsyncMock, MagicMock

import bboxpy
from bboxpy import BboxException
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from custom_components.bbox.diagnostics import async_get_config_entry_diagnostics

from .const import DEVICES, VOIP


async def test_diagnostics(
    hass: HomeAssistant, config_entry: ConfigEntry, router: MagicMock
) -> None:
    """Test the diagnostics contain the data without the private information."""
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    # The diagnostics are indexed by the name of the API functions
    bbox = router.return_value
    for name, api in inspect.getmembers(bboxpy.api, inspect.isclass):
        for method, _ in inspect.getmembers(api, inspect.iscoroutinefunction):
            module = getattr(bbox, name.lower())
            if not isinstance(getattr(module, method), AsyncMock):
                setattr(module, method, AsyncMock(return_value=[]))
            getattr(module, method).__name__ = method
    bbox.lan.async_get_device_infos.side_effect = BboxException("404")

    result = await async_get_config_entry_diagnostics(hass, config_entry)

    assert result["raw"]["async_get_connected_devices"]
    # A request in error does not prevent the diagnostics
    assert result["raw"]["async_get_device_infos"] == {}
    assert result["data"]["voip"]["voip"][0]["callstate"] == "Idle"

    dump = json.dumps(result, default=str)
    for private in (
        config_entry.data["password"],
        VOIP[0]["voip"][0]["uri"],
        DEVICES[0]["hosts"]["list"][0]["macaddress"],
    ):
        assert private not in dump
