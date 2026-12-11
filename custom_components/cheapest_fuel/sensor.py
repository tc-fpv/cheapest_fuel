"""Cheapest price sensor."""
from __future__ import annotations

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, FUEL_TYPE, PRICE_UNIT, STATE_ERROR
from .coordinator import CheapestFuelCoordinator


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([CheapestPriceSensor(hass.data[DOMAIN][entry.entry_id], entry)])


class CheapestPriceSensor(CoordinatorEntity[CheapestFuelCoordinator], SensorEntity):
    """State is pence per litre as a number, or the word "Error".

    No unit of measurement is declared: Home Assistant rejects text states on
    sensors that have one.
    """

    _attr_has_entity_name = True
    _attr_name = "Cheapest E10 price"
    _attr_icon = "mdi:gas-station"

    def __init__(self, coordinator: CheapestFuelCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_cheapest_price"

    @property
    def native_value(self):
        res = self.coordinator.data
        return res.price if res and res.ok else STATE_ERROR

    @property
    def extra_state_attributes(self):
        res = self.coordinator.data
        attrs = {"unit": PRICE_UNIT, "fuel_type": FUEL_TYPE}
        if res and res.ok:
            attrs["station"] = res.station
            attrs["price_last_updated"] = res.last_updated
            attrs["latitude"] = res.latitude
            attrs["longitude"] = res.longitude
        else:
            attrs["error_reason"] = res.reason if res else "no_data"
        return attrs
