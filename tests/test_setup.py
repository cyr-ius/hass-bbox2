"""Tests pour l'intégration Bbox2 utilisant config_entries."""

from collections.abc import Generator
from unittest.mock import AsyncMock, MagicMock

import pytest
from bboxpy import AuthorizationError, BboxException
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from custom_components.bbox.coordinator import BboxDataUpdateCoordinator


@pytest.mark.asyncio
async def test_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    router: Generator[AsyncMock | MagicMock],
) -> None:
    """Test du setup via une config entry."""

    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert config_entry.state == ConfigEntryState.LOADED


@pytest.mark.asyncio
async def test_track_devices_option(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    router: Generator[AsyncMock | MagicMock],
) -> None:
    """Test the device trackers are not created when the option is disabled."""
    hass.config_entries.async_update_entry(
        config_entry, options={"track_devices": False}
    )
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert config_entry.state == ConfigEntryState.LOADED
    assert not hass.states.async_entity_ids("device_tracker")


@pytest.mark.asyncio
async def test_connected_devices_are_linked_to_the_box(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    router: Generator[AsyncMock | MagicMock],
) -> None:
    """Test the connected devices use via_device_id to reference the Bbox."""
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    registry = dr.async_get(hass)
    devices = dr.async_entries_for_config_entry(registry, config_entry.entry_id)
    box_ids = {d.id for d in devices if d.via_device_id is None}
    children = [d for d in devices if d.via_device_id is not None]

    assert len(box_ids) == 1
    assert children
    assert all(d.via_device_id in box_ids for d in children)


@pytest.mark.parametrize(
    ("error", "state", "reauth"),
    [
        (AuthorizationError("rejected"), ConfigEntryState.SETUP_ERROR, True),
        (BboxException("unreachable"), ConfigEntryState.SETUP_RETRY, False),
    ],
)
async def test_setup_entry_error(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    router: MagicMock,
    error: Exception,
    state: ConfigEntryState,
    reauth: bool,
) -> None:
    """Test only a rejected password asks for a new one."""
    router.return_value.device.async_get_bbox_info.side_effect = error

    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert config_entry.state is state
    assert any(config_entry.async_get_active_flows(hass, {SOURCE_REAUTH})) is reauth


async def test_options_reload_and_unload(
    hass: HomeAssistant, config_entry: ConfigEntry, router: MagicMock
) -> None:
    """Test the options are applied without restarting, then the entry is unloaded."""
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    flow = await hass.config_entries.options.async_init(config_entry.entry_id)
    assert flow["type"] is FlowResultType.FORM
    result = await hass.config_entries.options.async_configure(
        flow["flow_id"], {"refresh_rate": 120, "track_devices": False}
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert config_entry.runtime_data.update_interval.total_seconds() == 120

    assert await hass.config_entries.async_unload(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.NOT_LOADED


def test_merge_objects() -> None:
    """Test the lists of devices split by the Bbox are merged."""
    merge = BboxDataUpdateCoordinator.merge_objects
    assert merge(
        [{"hosts": {"list": [1]}}, {"hosts": {"list": [2], "total": 2}}, {"other": 1}]
    ) == {"hosts": {"list": [1, 2], "total": 2}, "other": 1}

    with pytest.raises(ValueError, match="Conflict merging the key hosts.total"):
        merge([{"hosts": {"total": 1}}, {"hosts": {"total": 2}}])


@pytest.mark.parametrize("track_devices", [True, False])
@pytest.mark.parametrize("device_switches", [True, False])
async def test_per_device_options(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    router: Generator[AsyncMock | MagicMock],
    track_devices: bool,
    device_switches: bool,
) -> None:
    """Test disabling the options removes what was created for each device."""
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    device_registry = dr.async_get(hass)
    entity_registry = er.async_get(hass)

    def devices() -> list[dr.DeviceEntry]:
        return dr.async_entries_for_config_entry(device_registry, config_entry.entry_id)

    def entities() -> list[er.RegistryEntry]:
        return er.async_entries_for_config_entry(entity_registry, config_entry.entry_id)

    def trackers() -> list[str]:
        return [e.unique_id for e in entities() if e.domain == "device_tracker"]

    def box_switches() -> list[str]:
        # The entities of the Bbox itself are prefixed by "<serial number>-"
        return [
            e.unique_id
            for e in entities()
            if e.domain == "switch" and "-" in e.unique_id
        ]

    def device_switch_ids() -> list[str]:
        return [
            e.unique_id
            for e in entities()
            if e.domain == "switch" and "-" not in e.unique_id
        ]

    device_count = len(devices())
    expected_box_switches = box_switches()
    assert device_count > 1
    assert expected_box_switches
    assert trackers()
    assert device_switch_ids()

    hass.config_entries.async_update_entry(
        config_entry,
        options={
            "track_devices": track_devices,
            "device_switches": device_switches,
        },
    )
    await hass.async_block_till_done()

    assert bool(trackers()) == track_devices
    assert bool(device_switch_ids()) == device_switches
    assert box_switches() == expected_box_switches
    assert len(devices()) == (device_count if track_devices or device_switches else 1)
