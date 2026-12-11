"""Incomplete data warning."""
from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import CheapestFuelCoordinator


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([IncompleteDataWarning(hass.data[DOMAIN][entry.entry_id], entry)])


class IncompleteDataWarning(CoordinatorEntity[CheapestFuelCoordinator], BinarySensorEntity):
    """On when any watched station lacks an E10 price, or the result is an error."""

    _attr_has_entity_name = True
    _attr_name = "Incomplete data warning"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, coordinator: CheapestFuelCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_incomplete_data"

    @property
    def is_on(self) -> bool:
        res = self.coordinator.data
        return True if res is None else res.incomplete

    @property
    def extra_state_attributes(self):
        res = self.coordinator.data
        return {"missing_stations": list(res.missing) if res else []}
