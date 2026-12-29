"""Button for Bbox router."""

import asyncio
import logging
from dataclasses import dataclass
from typing import Any, Final

from bboxpy.exceptions import BboxException
from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import BBoxConfigEntry, BboxDataUpdateCoordinator
from .const import CONF_DEVICE_SWITCHES, DEFAULT_DEVICE_SWITCHES
from .entity import BboxDeviceEntity, BboxEntity
from .helpers import finditem


@dataclass(frozen=True)
class BboxSwitchEntityDescription(SwitchEntityDescription):
    """Represents an Flow Sensor."""

    state: str | None = None
    api: str | None = None
    turn_on: str | None = None
    turn_off: str | None = None
    required_key: str | None = None
    # Wireless settings: API path and name of the value to write
    path: str | None = None
    param: str = "radio.enable"


SWITCH_TYPES: Final[tuple[BboxSwitchEntityDescription, ...]] = (
    BboxSwitchEntityDescription(
        key="parental_control",
        translation_key="parental_control",
        icon="mdi:security",
        state="parentalcontrol.parentalcontrol.scheduler.enable",
        api="parentalcontrol",
        turn_on="async_set_parental_control_service_state",
        turn_off="async_set_parental_control_service_state",
    ),
    BboxSwitchEntityDescription(
        key="wps",
        translation_key="wps",
        state="wps.wps.enable",
        path="wireless",
        param="wps.enable",
    ),
    BboxSwitchEntityDescription(
        key="wifi",
        translation_key="wifi",
        state="wifi.wireless.radio.24.enable",
        path="wireless",
    ),
    BboxSwitchEntityDescription(
        key="wifi_24",
        translation_key="wifi_24",
        state="wifi.wireless.radio.24.enable",
        path="wireless/24",
    ),
    BboxSwitchEntityDescription(
        key="wifi_5",
        translation_key="wifi_5",
        state="wifi.wireless.radio.5.enable",
        path="wireless/5",
    ),
    BboxSwitchEntityDescription(
        key="wifi_6",
        translation_key="wifi_6",
        icon="mdi:wifi",
        state="wifi.wireless.radio.6.enable",
        path="wireless/6",
        required_key="wifi.wireless.radio.6",
    ),
    BboxSwitchEntityDescription(
        key="wifi_guest",
        translation_key="wifi_guest",
        state="wifi.wireless.radio.guest.enable",
        path="wireless/guestenable",
    ),
)

SWITCHE_DEVICES = BboxSwitchEntityDescription(
    key="parental_control",
    translation_key="parental_control",
    name="Parental control",
    state="parentalcontrol.enable",
    icon="mdi:security",
    api="parentalcontrol",
    turn_on="async_set_device_parental_control_state",
    turn_off="async_set_device_parental_control_state",
)

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant, entry: BBoxConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up sensor."""
    coordinator = entry.runtime_data

    devices = []
    if entry.options.get(CONF_DEVICE_SWITCHES, DEFAULT_DEVICE_SWITCHES):
        devices = coordinator.data.get("devices", {}).get("hosts", {}).get("list", [])
    else:
        # Remove the per device switches, but not the parental control of the Bbox
        box_id = finditem(coordinator.data, "info.device").get(
            "serialnumber", "ABC12345"
        )
        registry = er.async_get(hass)
        for reg_entry in er.async_entries_for_config_entry(registry, entry.entry_id):
            if reg_entry.unique_id.startswith(
                f"{box_id}_"
            ) and reg_entry.unique_id.endswith("_parental_control"):
                registry.async_remove(reg_entry.entity_id)
    entities = [
        DeviceParentalControlSwitch(coordinator, SWITCHE_DEVICES, device)
        for device in devices
        if device.get("macaddress")
    ]
    entities += [
        BboxSwitch(coordinator, description)
        for description in SWITCH_TYPES
        if description.required_key is None
        or finditem(coordinator.data, description.required_key) is not None
    ]
    async_add_entities(entities)


class BboxSwitch(BboxEntity, SwitchEntity):
    """Representation of a switch for Bbox."""

    # The Bbox needs a little more than 5 seconds to restart its radios
    waiting_delay_after_toggle = 10

    def __init__(
        self,
        coordinator: BboxDataUpdateCoordinator,
        description: BboxSwitchEntityDescription,
    ) -> None:
        """Initialize."""
        super().__init__(coordinator, description)

    @property
    def is_on(self) -> bool:
        """Return state."""
        return bool(finditem(self.coordinator.data, self.entity_description.state))

    async def _async_set_state(self, method: str | None, **kwargs: Any) -> None:
        """Send the new state to the Bbox, then refresh the data."""
        description = self.entity_description
        try:
            if description.path:
                # Recent firmwares answer 200 but ignore a value sent in the URL, as
                # bboxpy does: send it in the body, like the web interface of the Bbox
                await self.coordinator.bbox.async_request(
                    description.path,
                    method="put",
                    data={description.param: int(kwargs["enable"])},
                )
            else:
                api = getattr(self.coordinator.bbox, description.api)
                await getattr(api, method)(**kwargs)
        except BboxException as error:
            _LOGGER.error(error)
        else:
            await asyncio.sleep(self.waiting_delay_after_toggle)
            await self.coordinator.async_request_refresh()

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the switch on."""
        await self._async_set_state(
            self.entity_description.turn_on, **(kwargs or {"enable": True})
        )

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the switch off."""
        await self._async_set_state(
            self.entity_description.turn_off, **(kwargs or {"enable": False})
        )


class DeviceParentalControlSwitch(BboxDeviceEntity, BboxSwitch):
    """Representation of a switch for device parental control state."""

    def __init__(
        self,
        coordinator: BboxDataUpdateCoordinator,
        description: BboxSwitchEntityDescription,
        device: dict[str, Any],
    ) -> None:
        """Initialize."""
        super().__init__(coordinator, description, device)

        self._attr_unique_id = f"{self._device_key}_parental_control"

    @property
    def is_on(self) -> bool:
        """Return true if device parental control is currently enabled."""
        return bool(finditem(self._device, self.entity_description.state))

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the switch on."""
        await super().async_turn_on(macaddress=self._device["macaddress"], enable=True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the switch off."""
        await super().async_turn_off(
            macaddress=self._device["macaddress"], enable=False
        )
